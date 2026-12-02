#!/usr/bin/env python3
"""
Run the three figure steps for one subject and one tracer.

  step 1  step1_regional_json.py   segstats table -> <id>_dk.json, <id>_aseg.json, <id>_suvr.nii.gz
  step 2  step2_pet_mri_overlay.py SUVR image on the T1 -> <id>_overlay.png (and a stand-alone .pdf)
  step 3  step3_report.py          one-page report -> <id>_report.pdf

Tracer presets (reference region, colour range, label):
  tau      [18F]flortaucipir   cerebellar cortex   SUVR 0.8 - 2.0
  fdg      [18F]FDG            pons                SUVR 0.6 - 2.0
  amyloid  [18F]florbetapir    whole cerebellum    SUVR 0.8 - 2.2

Example (tau, files written by run_public_pipeline.sh)
  S=pet_pipeline/output/<ID>
  python code/figures/make_report.py --id <ID> --tracer tau \
      --t1 $S/mri/nu.mgz --seg $S/mri/aparc+aseg.mgz --segstats $S/output.csv \
      --pet $S/rtau_pet_summed.nii --outdir figures/<ID>
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PRESETS = {
    "tau":     dict(label="Tau",     tracer="[18F]flortaucipir", reference="cerebellar cortex", vmin=0.8, vmax=2.0, thr=None),
    "fdg":     dict(label="FDG",     tracer="[18F]FDG",          reference="pons",              vmin=0.6, vmax=2.0, thr=None),
    "amyloid": dict(label="Amyloid", tracer="[18F]florbetapir",  reference="whole cerebellum",  vmin=0.8, vmax=2.2, thr=None),
}


VERBOSE = False


def run(cmd):
    cmd = [str(c) for c in cmd]
    if VERBOSE:
        print("$", " ".join(cmd))
        subprocess.run(cmd, check=True)
        return
    res = subprocess.run(cmd, capture_output=True, text=True)      # default: show the output only if it fails
    if res.returncode:
        sys.stderr.write(res.stdout + res.stderr)
        raise SystemExit(res.returncode)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--id", required=True)
    ap.add_argument("--tracer", required=True, choices=sorted(PRESETS))
    ap.add_argument("--t1", required=True, help="T1 (e.g. mri/nu.mgz)")
    ap.add_argument("--seg", required=True, help="aparc+aseg.mgz")
    ap.add_argument("--segstats", required=True, help="output.csv (or output_fdg.csv)")
    ap.add_argument("--pet", required=True, help="PET in T1 space (e.g. rtau_pet_summed.nii)")
    ap.add_argument("--pons-stats", help="FDG: output_brainstem_fdg.csv")
    ap.add_argument("--dataset", default="")
    ap.add_argument("--tracer-name", help="Override the tracer name in the header")
    ap.add_argument("--ctx-suvr", type=float, help="Cortical SUVR shown in the header")
    ap.add_argument("--centiloid", type=float, help="Centiloid shown in the header (amyloid)")
    ap.add_argument("--vmin", type=float)
    ap.add_argument("--vmax", type=float)
    ap.add_argument("--slices", type=int, nargs=3, metavar=("X", "Y", "Z"))
    ap.add_argument("--outdir", default=".")
    ap.add_argument("--quiet", action="store_true", help="Print nothing unless something fails")
    ap.add_argument("--verbose", action="store_true", help="Show every step and its output")
    a = ap.parse_args()
    global VERBOSE
    VERBOSE = a.verbose and not a.quiet

    p = PRESETS[a.tracer]
    vmin = a.vmin if a.vmin is not None else p["vmin"]
    vmax = a.vmax if a.vmax is not None else p["vmax"]
    os.makedirs(a.outdir, exist_ok=True)
    out = lambda n: os.path.join(a.outdir, f"{a.id}_{n}")
    py = sys.executable

    c1 = [py, f"{HERE}/step1_regional_json.py", "--id", a.id, "--tracer", a.tracer,
          "--segstats", a.segstats, "--pet", a.pet, "--outdir", a.outdir]
    if a.pons_stats:
        c1 += ["--pons-stats", a.pons_stats]
    run(c1)

    base2 = [py, f"{HERE}/step2_pet_mri_overlay.py", "--t1", a.t1, "--seg", a.seg,
             "--pet", out("suvr.nii.gz"), "--label", p["label"],
             "--vmin", vmin, "--vmax", vmax]
    if p["thr"] is not None:        # hide SUVR below this value so the cortex shows (None = automatic)
        base2 += ["--thr", p["thr"]]
    if a.slices:
        base2 += ["--slices", *a.slices]
    run(base2 + ["--no-letters", "--views", "axi,cor,sag", "--out", out("overlay.png")])   # for the report (panel c)
    run(base2 + ["--out", out("overlay.pdf")])                   # stand-alone figure

    c3 = [py, f"{HERE}/step3_report.py", "--id", a.id, "--dk", out("dk.json"), "--aseg", out("aseg.json"),
          "--overlay", out("overlay.png"), "--tracer", a.tracer_name or p["tracer"],
          "--dataset", a.dataset, "--reference", p["reference"], "--vmin", vmin, "--vmax", vmax,
          "--out", out("report.pdf")]
    if a.ctx_suvr is not None:
        c3 += ["--ctx-suvr", a.ctx_suvr]
    if a.centiloid is not None:
        c3 += ["--centiloid", a.centiloid]
    run(c3)
    if not a.quiet:
        print(f"Report: {out('report.pdf')}")


if __name__ == "__main__":
    main()
