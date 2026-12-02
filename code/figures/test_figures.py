#!/usr/bin/env python3
"""
Self-test of the figure tools, one run per tracer (tau, fdg, amyloid).

It builds a synthetic brain with FreeSurfer labels (aparc+aseg style), a T1 and a PET whose SUVR
per region is KNOWN, writes the mri_segstats tables the pipeline would write, runs
make_report.py (steps 1-3) and checks that

  * the SUVR recovered by step 1 equals the SUVR that was planted, region by region;
  * the SUVR image has mean 1.0 in the reference region;
  * the overlay PNG / PDF and the one-page report are written.

No FreeSurfer, no real data and no network needed (numpy, nibabel, matplotlib, ggseg, shapely).

Usage
  python code/figures/test_figures.py                 # all three tracers, temporary folder
  python code/figures/test_figures.py --tracer tau    # one tracer
  python code/figures/test_figures.py --keep figures_test   # keep the images to look at them
"""
import argparse
import json
import math
import os
import subprocess
import sys
import tempfile

import nibabel as nib
import numpy as np
from nibabel.processing import resample_from_to

HERE = os.path.dirname(os.path.abspath(__file__))

DK_IDS = {n: i for n, i in zip(
    "bankssts caudalanteriorcingulate caudalmiddlefrontal cuneus entorhinal fusiform inferiorparietal "
    "inferiortemporal isthmuscingulate lateraloccipital lateralorbitofrontal lingual medialorbitofrontal "
    "middletemporal parahippocampal paracentral parsopercularis parsorbitalis parstriangularis pericalcarine "
    "postcentral posteriorcingulate precentral precuneus rostralanteriorcingulate rostralmiddlefrontal "
    "superiorfrontal superiorparietal superiortemporal supramarginal transversetemporal insula".split(),
    [1001, 1002, 1003, 1005, 1006, 1007, 1008, 1009, 1010, 1011, 1012, 1013, 1014, 1015, 1016, 1017, 1018,
     1019, 1020, 1021, 1022, 1023, 1024, 1025, 1026, 1027, 1028, 1029, 1030, 1031, 1034, 1035])}
# subcortical: name -> (left id, right id, centre (x, y, z) mm for the left side, radius mm)
SUB = {"Thalamus": (10, 49, (-10, -15, 8), 7), "Caudate": (11, 50, (-14, 12, 14), 6),
       "Putamen": (12, 51, (-26, 2, 2), 7), "Pallidum": (13, 52, (-18, -4, -4), 4),
       "Hippocampus": (17, 53, (-26, -22, -12), 7), "Amygdala": (18, 54, (-23, -3, -20), 5),
       "Lateral-Ventricle": (4, 43, (-8, 5, 20), 5), "VentralDC": (28, 60, (-12, -22, -14), 5)}
TEMPORAL = {"entorhinal", "fusiform", "inferiortemporal", "middletemporal", "parahippocampal"}
BRAINSTEM, CBL_WM, CBL_CTX, WM_ID = 16, (7, 46), (8, 47), (2, 41)


# ---------------------------------------------------------------- planted SUVR per tracer
def planted(tracer, name):
    """SUVR of a region name ('ctx-lh-precuneus', 'Left-Thalamus', ...) for each tracer."""
    base = name.split("-", 2)[-1] if name.startswith("ctx-") else name.replace("Left-", "").replace("Right-", "")
    cortex = name.startswith("ctx-")
    if tracer == "tau":
        if cortex:
            return 1.9 if base in TEMPORAL else (1.35 if base in ("inferiorparietal", "precuneus") else 1.05)
        return {"Amygdala": 1.3, "Hippocampus": 1.15, "Lateral-Ventricle": 0.4, "Brain-Stem": 1.1,
                "White-Matter": 0.9}.get(base, 1.0)
    if tracer == "fdg":
        if cortex:
            return 1.9 if base in ("posteriorcingulate", "precuneus") else (1.2 if base in TEMPORAL else 1.5)
        return {"Thalamus": 1.7, "Putamen": 1.6, "Caudate": 1.4, "Lateral-Ventricle": 0.3,
                "Cerebellum-Cortex": 1.25, "White-Matter": 0.8}.get(base, 1.3)
    if cortex:                                    # amyloid, cerebellum reference
        return 2.3 if base in ("precuneus", "posteriorcingulate", "isthmuscingulate") else (
            1.6 if "occipital" in base or base in ("lingual", "cuneus", "pericalcarine") else 2.0)
    return {"Lateral-Ventricle": 0.3, "White-Matter": 1.5, "Brain-Stem": 1.4, "Cerebellum-White-Matter": 1.0,
            "Cerebellum-Cortex": 1.0}.get(base, 1.3)


# ---------------------------------------------------------------- synthetic subject
def build_labels(shape=(91, 109, 91), vox=2.0):
    affine = np.diag([vox, vox, vox, 1.0])
    affine[:3, 3] = [-(shape[0] - 1) * vox / 2, -(shape[1] - 1) * vox / 2 - 10, -(shape[2] - 1) * vox / 2]
    ijk = np.stack(np.meshgrid(*[np.arange(s) for s in shape], indexing="ij"), -1)
    xyz = ijk @ affine[:3, :3].T + affine[:3, 3]
    x, y, z = xyz[..., 0], xyz[..., 1], xyz[..., 2]
    lab = np.zeros(shape, dtype=np.int32)

    r = np.sqrt((x / 62) ** 2 + ((y - 5) / 85) ** 2 + ((z - 8) / 58) ** 2)    # cerebrum
    d = np.stack([x / 62, (y - 5) / 85, (z - 8) / 58], -1)
    d = d / np.maximum(np.linalg.norm(d, axis=-1, keepdims=True), 1e-9)
    shell, core = (r <= 1) & (r > 0.82), (r <= 0.82)
    lab[core] = WM_ID[0]
    lab[core & (x > 0)] = WM_ID[1]

    n = len(DK_IDS)                                                           # cortical Voronoi sectors
    k = np.arange(n) + 0.5
    t, ang = k / n * 2 - 1, k * 2.399963
    seeds = np.stack([-np.sqrt(1 - t ** 2) * np.abs(np.cos(ang)), t, np.sqrt(1 - t ** 2) * np.sin(ang)], -1)
    for sign, hemi_off in ((-1, 1000), (1, 2000)):
        m = shell & (x < 0) if sign < 0 else shell & (x >= 0)
        s = seeds * np.array([sign * -1, 1, 1])
        near = np.argmax(d[m] @ s.T, axis=1)
        ids = np.array(list(DK_IDS.values()))[near] - 1000 + hemi_off
        lab[m] = ids

    for name, (li, ri, c, rad) in SUB.items():
        for side, i in ((-1, li), (1, ri)):
            cx = np.array([side * abs(c[0]), c[1], c[2]])
            lab[np.linalg.norm(xyz - cx, axis=-1) <= rad] = i

    rc = np.sqrt((x / 36) ** 2 + ((y + 68) / 30) ** 2 + ((z + 34) / 20) ** 2)  # cerebellum
    cb = rc <= 1
    lab[cb] = np.where(x[cb] < 0, CBL_CTX[0], CBL_CTX[1])
    core_cb = rc <= 0.55
    lab[core_cb] = np.where(x[core_cb] < 0, CBL_WM[0], CBL_WM[1])
    bs = (np.hypot(x, y + 28) <= 9) & (z < -22) & (z > -62)                     # brain stem
    lab[bs] = BRAINSTEM
    return lab, affine


def lut_name(i):
    names = {v: f"ctx-lh-{k}" for k, v in DK_IDS.items()}
    names.update({v + 1000: f"ctx-rh-{k}" for k, v in DK_IDS.items()})
    for n, (li, ri, *_) in SUB.items():
        names[li], names[ri] = f"Left-{n}", f"Right-{n}"
    names.update({WM_ID[0]: "Left-Cerebral-White-Matter", WM_ID[1]: "Right-Cerebral-White-Matter",
                  CBL_WM[0]: "Left-Cerebellum-White-Matter", CBL_WM[1]: "Right-Cerebellum-White-Matter",
                  CBL_CTX[0]: "Left-Cerebellum-Cortex", CBL_CTX[1]: "Right-Cerebellum-Cortex",
                  BRAINSTEM: "Brain-Stem"})
    return names[i]


def write_segstats(path, lab, pet, vox_mm3, ids=None):
    with open(path, "w") as f:
        f.write("# Title Segmentation Statistics (synthetic test data)\n# ColHeaders  Index SegId NVoxels "
                "Volume_mm3 StructName Mean StdDev Min Max Range\n")
        for k, i in enumerate(sorted(ids or set(np.unique(lab)) - {0}), 1):
            m = lab == i
            v = pet[m]
            f.write(f"{k:3d} {i:4d} {m.sum():8d} {m.sum() * vox_mm3:10.1f}  {lut_name(i)}  {v.mean():.4f}  "
                    f"{v.std():.4f}  {v.min():.4f}  {v.max():.4f}  {v.max() - v.min():.4f}\n")


def make_subject(tracer, folder):
    lab, aff = build_labels()
    scale = {"tau": 4200.0, "fdg": 9100.0, "amyloid": 1.0}[tracer]
    suvr = np.zeros(lab.shape, dtype=np.float32)
    for i in np.unique(lab):
        if i:
            suvr[lab == i] = planted(tracer, lut_name(int(i)))
    pet_raw = suvr * scale
    if tracer == "fdg":      # reference is the pons: its raw value is `scale`, so scale the PET by the pons SUVR
        pet_raw = pet_raw / planted("fdg", "Brain-Stem")
    # T1: tissue-like intensities
    t1 = np.select([lab == 0, np.isin(lab, [4, 43]), np.isin(lab, (2, 41, 7, 46))], [0, 25, 105], 70).astype(np.float32)
    t1[(lab == 0)] = 0
    os.makedirs(folder, exist_ok=True)
    nib.save(nib.Nifti1Image(t1, aff), f"{folder}/nu.nii.gz")
    nib.save(nib.Nifti1Image(lab.astype(np.int16), aff), f"{folder}/aparc+aseg.nii.gz")
    pet_img = nib.Nifti1Image(pet_raw.astype(np.float32), aff)
    if tracer == "fdg":     # coarser PET grid (3 mm) to exercise the resampling in step 2
        a3 = np.diag([3.0, 3.0, 3.0, 1.0]); a3[:3, 3] = aff[:3, 3]
        pet_img = resample_from_to(pet_img, (tuple(int(s * 2 / 3) for s in lab.shape), a3), order=0)
    nib.save(pet_img, f"{folder}/pet_in_t1_space.nii.gz")
    write_segstats(f"{folder}/output.csv", lab, pet_raw, 8.0)
    pons = None
    if tracer == "fdg":
        with open(f"{folder}/output_brainstem_fdg.csv", "w") as f:
            n = int((lab == BRAINSTEM).sum()); m = scale
            f.write("# ColHeaders  Index SegId NVoxels Volume_mm3 StructName Mean StdDev Min Max Range\n"
                    f"  1 174 {n} {n * 8.0:.1f}  Pons  {m:.4f}  0.0  {m:.4f}  {m:.4f}  0.0\n")
        pons = scale
    return lab, suvr, scale, pons


# ---------------------------------------------------------------- run + checks
def run_tracer(tracer, work):
    folder = os.path.join(work, tracer)
    lab, suvr, scale, pons = make_subject(tracer, folder)
    out = os.path.join(folder, "figures")
    cmd = [sys.executable, f"{HERE}/make_report.py", "--id", f"TEST_{tracer.upper()}", "--tracer", tracer,
           "--t1", f"{folder}/nu.nii.gz", "--seg", f"{folder}/aparc+aseg.nii.gz",
           "--segstats", f"{folder}/output.csv", "--pet", f"{folder}/pet_in_t1_space.nii.gz",
           "--dataset", "synthetic test", "--outdir", out]
    if tracer == "fdg":
        cmd += ["--pons-stats", f"{folder}/output_brainstem_fdg.csv"]
    if tracer == "amyloid":
        cmd += ["--ctx-suvr", "1.98", "--centiloid", "62.0"]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    errors = []
    if proc.returncode:
        return [f"make_report.py failed:\n{proc.stdout[-800:]}\n{proc.stderr[-1500:]}"], out

    pid = f"TEST_{tracer.upper()}"
    # planted SUVR is relative to the reference mean of THAT tracer
    ref_planted = {"tau": 1.0, "amyloid": 1.0, "fdg": planted("fdg", "Brain-Stem")}[tracer]
    dk = json.load(open(f"{out}/{pid}_dk.json"))
    aseg = json.load(open(f"{out}/{pid}_aseg.json"))
    if len(dk) != 64:
        errors.append(f"dk.json has {len(dk)} cortical entries, expected 64")
    worst = 0.0
    for key, val in dk.items():
        reg, side = key.rsplit("_", 1)
        want = planted(tracer, f"ctx-{'lh' if side == 'left' else 'rh'}-{reg}") / ref_planted
        worst = max(worst, abs(val - want))
    for key in ("Left-Thalamus", "Right-Putamen", "Left-Hippocampus", "Right-Amygdala", "Brain-Stem",
                "Cerebellum-Cortex"):
        if key not in aseg:
            errors.append(f"aseg.json lacks {key}")
        else:
            want = planted(tracer, key) / ref_planted
            worst = max(worst, abs(aseg[key] - want))
    if worst > 1e-3:
        errors.append(f"planted vs recovered SUVR differ by up to {worst:.4f} (limit 0.001)")
    img = nib.load(f"{out}/{pid}_suvr.nii.gz")
    ref_mask = (lab == BRAINSTEM) if tracer == "fdg" else np.isin(lab, CBL_CTX)
    if tracer == "fdg":
        res = resample_from_to(nib.Nifti1Image(lab.astype(np.int16), nib.load(f"{folder}/nu.nii.gz").affine), img, order=0)
        ref_mask = res.get_fdata() == BRAINSTEM
        refm = img.get_fdata()[ref_mask].mean()
    else:
        refm = img.get_fdata()[ref_mask].mean()
    if not math.isclose(refm, 1.0, abs_tol=0.02):
        errors.append(f"mean SUVR in the reference region is {refm:.3f}, expected 1.0")
    for f in (f"{pid}_overlay.png", f"{pid}_overlay.pdf", f"{pid}_report.pdf"):
        p = os.path.join(out, f)
        if not os.path.isfile(p) or os.path.getsize(p) < 20_000:
            errors.append(f"{f} missing or too small")
    print(f"  recovered-vs-planted max difference: {worst:.2e}; reference-region mean SUVR: {refm:.3f}")
    return errors, out


def check_mirror():
    """The numbers of panel a must sit at mirrored places on the two hemispheres, in the same kind of view
    (lateral or medial). Also checks that every numbered region has its piece drawn on both hemispheres."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import step3_report as s3
    errors = []

    def outline_box(name):
        q = max(s3._polys(s3.read("dk", name)), key=lambda q: q.area)
        return q.bounds                                        # xmin, ymin, xmax, ymax

    box = {n: outline_box(n) for n in ("lateral_left", "medial_left", "lateral_right", "medial_right")}
    for i, (k, name, (dx, dy)) in enumerate(s3.CORTICAL, 1):
        pos = {}
        for hemi, sx in (("left", 1), ("right", -1)):
            x0, y0 = s3.label_point(s3.read("dk", f"{k}_{hemi}"))
            view = "lateral" if x0 < s3.MEDIAL_X else "medial"
            b = box[f"{view}_{hemi}"]
            x, y = x0 + sx * dx, y0 + dy
            pos[hemi] = (view, (x - b[0]) / (b[2] - b[0]), (y - b[1]) / (b[3] - b[1]))
        (vl, ul, wl), (vr, ur, wr) = pos["left"], pos["right"]
        if vl != vr:
            errors.append(f"number {i} ({name}): left hemisphere in the {vl} view, right hemisphere in the {vr} view")
        elif abs(ul - (1 - ur)) > 0.15 or abs(wl - wr) > 0.15:
            errors.append(f"number {i} ({name}): not mirrored (left u={ul:.2f} v={wl:.2f}, right u={ur:.2f} v={wr:.2f})")
    # every numbered region must have a piece in the lateral or medial views of both hemispheres
    for k, name, _ in s3.CORTICAL:
        for hemi in ("left", "right"):
            if not s3._polys(s3.read("dk", f"{k}_{hemi}")):
                errors.append(f"{name}: nothing drawn for the {hemi} hemisphere")
    return errors


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tracer", choices=["tau", "fdg", "amyloid"], help="Only this tracer (default: all)")
    ap.add_argument("--keep", metavar="DIR", help="Write everything to DIR and keep it")
    a = ap.parse_args()
    work = a.keep or tempfile.mkdtemp(prefix="figtest_")
    ok = True
    print("[mirror]")
    errors = check_mirror()
    for e in errors:
        print("  FAIL:", e)
    ok &= not errors
    print("  PASS" if not errors else "  FAILED", "(numbers of panel a are mirrored between hemispheres)")
    for tracer in ([a.tracer] if a.tracer else ["tau", "fdg", "amyloid"]):
        print(f"[{tracer}]")
        errors, out = run_tracer(tracer, work)
        for e in errors:
            print("  FAIL:", e)
        ok &= not errors
        print("  PASS" if not errors else "  FAILED", f"-> {out}")
    print("\nALL TESTS PASSED" if ok else "\nSOME TESTS FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
