#!/usr/bin/env python3
"""
Step 1 of 3 -- regional SUVR tables for the PET report figure.

Reads the mri_segstats table written by the pipeline (output.csv, mean PET
intensity per FreeSurfer label), divides by the reference region and writes the
two JSON files used by step 3:

  <id>_dk.json    Desikan-Killiany cortical SUVR, keys "<region>_left" / "<region>_right"
  <id>_aseg.json  subcortical SUVR, keys "Left-Thalamus", "Brain-Stem", "Cerebellum-Cortex", ...

If --pet is given it also writes <id>_suvr.nii.gz (PET / reference), the SUVR image
that step 2 overlays on the T1.

Reference region
  tau      whole cerebellar cortex (labels 8 + 47), voxel-weighted
  amyloid  whole cerebellum (labels 7 + 8 + 46 + 47), voxel-weighted
  fdg      pons, row "Pons" of --pons-stats (output_brainstem_fdg.csv)

Example
  python step1_regional_json.py --id <ID> --tracer tau \
      --segstats output.csv --pet rtau_pet_summed.nii --outdir figures/<ID>
"""
import argparse
import json
import os

CORTICAL = ["bankssts", "caudalanteriorcingulate", "caudalmiddlefrontal", "cuneus", "entorhinal",
            "fusiform", "inferiorparietal", "inferiortemporal", "insula", "isthmuscingulate",
            "lateraloccipital", "lateralorbitofrontal", "lingual", "medialorbitofrontal",
            "middletemporal", "paracentral", "parahippocampal", "parsopercularis", "parsorbitalis",
            "parstriangularis", "pericalcarine", "postcentral", "posteriorcingulate", "precentral",
            "precuneus", "rostralanteriorcingulate", "rostralmiddlefrontal", "superiorfrontal",
            "superiorparietal", "superiortemporal", "supramarginal", "transversetemporal"]
SUBCORTICAL = ["Thalamus", "Caudate", "Putamen", "Pallidum", "Hippocampus", "Amygdala",
               "Lateral-Ventricle", "VentralDC"]
# regions of the ggseg "aseg" atlas that are not lateralised
MIDLINE = ["Brain-Stem", "3rd-Ventricle", "4th-Ventricle",
           "CC_Anterior", "CC_Mid_Anterior", "CC_Central", "CC_Mid_Posterior", "CC_Posterior"]


def load_segstats(path):
    """mri_segstats table -> {StructName: (mean, nvoxels)}."""
    d = {}
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            p = line.split()
            if len(p) < 10:
                continue
            try:
                d[p[4]] = (float(p[5]), int(p[2]))
            except ValueError:
                continue
    return d


def wmean(items):
    """Voxel-weighted mean of [(mean, nvoxels), ...]; None if any item is missing or empty."""
    if not items or any(i is None for i in items):
        return None
    n = sum(i[1] for i in items)
    return sum(i[0] * i[1] for i in items) / n if n else None


def pick(seg, *names):
    return next((seg[n] for n in names if n in seg), None)


def reference_mean(tracer, seg, pons_stats):
    if tracer == "fdg":
        if not pons_stats:
            raise SystemExit("ERROR: --tracer fdg needs --pons-stats (output_brainstem_fdg.csv)")
        pons = load_segstats(pons_stats).get("Pons")
        if not pons or pons[0] <= 0:
            raise SystemExit(f"ERROR: row 'Pons' not found (or zero) in {pons_stats}")
        return pons[0]
    parts = ["Cerebellum-Cortex"] if tracer == "tau" else ["Cerebellum-White-Matter", "Cerebellum-Cortex"]
    items = []
    for base in parts:
        for side in ("Left", "Right"):
            items.append(pick(seg, f"{side}-{base}", f"ctx-{side[0].lower()}h-{base}"))
    ref = wmean(items)
    if not ref:
        raise SystemExit("ERROR: cerebellum labels not found in the segstats table "
                         "(expected Left/Right-Cerebellum-Cortex" +
                         ("" if tracer == "tau" else " and -White-Matter") + ")")
    return ref


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--id", required=True, help="Subject label used in the output file names")
    ap.add_argument("--tracer", required=True, choices=["tau", "fdg", "amyloid"])
    ap.add_argument("--segstats", required=True, help="mri_segstats table (output.csv / output_fdg.csv)")
    ap.add_argument("--pons-stats", help="FDG only: output_brainstem_fdg.csv (pons = reference)")
    ap.add_argument("--pet", help="PET image (raw intensity) to convert into a SUVR image")
    ap.add_argument("--outdir", default=".")
    a = ap.parse_args()

    seg = load_segstats(a.segstats)
    if len(seg) < 50:
        raise SystemExit(f"ERROR: {a.segstats} has only {len(seg)} regions -- is it an mri_segstats table?")
    ref = reference_mean(a.tracer, seg, a.pons_stats)

    dk = {}
    for r in CORTICAL:
        for h, side in (("lh", "left"), ("rh", "right")):
            v = seg.get(f"ctx-{h}-{r}")
            if v:
                dk[f"{r}_{side}"] = v[0] / ref

    aseg = {}
    for r in SUBCORTICAL:
        for side in ("Left", "Right"):
            v = pick(seg, f"{side}-{r}", f"{side}-{r}-Proper")      # old LUT: Thalamus-Proper
            if v:
                aseg[f"{side}-{r}"] = v[0] / ref
    for r in MIDLINE:
        v = seg.get(r)
        if v:
            aseg[r] = v[0] / ref
    for base in ("Cerebellum-Cortex", "Cerebellum-White-Matter"):
        v = wmean([pick(seg, f"Left-{base}", f"ctx-lh-{base}"), pick(seg, f"Right-{base}", f"ctx-rh-{base}")])
        if v:
            aseg[base] = v / ref

    os.makedirs(a.outdir, exist_ok=True)
    for name, d in (("dk", dk), ("aseg", aseg)):
        with open(os.path.join(a.outdir, f"{a.id}_{name}.json"), "w") as f:
            json.dump(d, f, indent=1)
    print(f"reference mean ({a.tracer}) = {ref:.4f}; cortical regions: {len(dk)}/68; subcortical entries: {len(aseg)}")

    if a.pet:
        import nibabel as nib
        img = nib.load(a.pet)
        data = img.get_fdata(dtype="float32") / ref
        out = os.path.join(a.outdir, f"{a.id}_suvr.nii.gz")
        nib.save(nib.Nifti1Image(data, img.affine), out)
        print(f"SUVR image: {out}")


if __name__ == "__main__":
    main()
