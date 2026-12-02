# PET report figures

Three small scripts turn the output of `run_public_pipeline.sh` (or any FreeSurfer-based PET quantification)
into a publication-style one-page report: ggseg cortical and subcortical maps, a regional SUVR table and the
PET overlaid on the T1.

| Step | Script | Does |
|---|---|---|
| 1 | `code/figures/step1_regional_json.py` | `output.csv` (mri_segstats) -> `<id>_dk.json`, `<id>_aseg.json`, `<id>_suvr.nii.gz` |
| 2 | `code/figures/step2_pet_mri_overlay.py` | SUVR image on the T1 (sagittal / coronal / axial, voxel-wise or regional) |
| 3 | `code/figures/step3_report.py` | one-page report (174 mm wide, PDF or 600 dpi PNG) |
| all | `code/figures/make_report.py` | runs the three steps for one subject and one tracer |
| test | `code/figures/test_figures.py` | synthetic-data test for tau, FDG and amyloid |

## Examples

Three reports produced by these scripts, one per pipeline. The participant identifier has been removed
from each of them and replaced by the cohort the subject comes from, so they can be shared freely.

| File | Pipeline | Shows |
| --- | --- | --- |
| [`examples/example_report_fdg_adni.pdf`](examples/example_report_fdg_adni.pdf) | FDG, ADNI subject | Regional SUVR on the Desikan-Killiany cortex and the subcortical structures, the table of left/right values, and the PET on that subject's own T1. Reference region: pons. |
| [`examples/example_report_tau_a4.pdf`](examples/example_report_tau_a4.pdf) | Flortaucipir, A4 subject | Same layout as above, referenced to the cerebellar cortex. |
| [`examples/example_report_amyloid_gaain.pdf`](examples/example_report_amyloid_gaain.pdf) | Florbetapir, GAAIN subject | Cortical SUVR and Centiloid, with the voxel-wise overlay on the MNI template. Centiloid works in MNI space with no FreeSurfer segmentation, so it has no regional maps. |

## Automatic (end of the pipelines)

* `run_public_pipeline.sh` (tau and FDG) draws the full one-page report as its last step, into
  `pet_pipeline/output/<ID>/figures_tau/<ID>_report.pdf` (or `figures_fdg/`). Add `--no-figures` to skip it. If `ggseg` / `shapely`
  are not installed it prints a notice and the run still finishes normally.
* `centiloid_pipeline_tracers.py` / `run_all_A4_florbetapir.sh` (amyloid) draw a one-page report (cortical SUVR, Centiloid and the voxel-wise SUVR overlay on the MNI
  template) for each subject, into `<out>/<ID>/figures/<ID>_report.pdf` (and `<ID>_overlay.pdf`). Add `--no_figures` to skip it. The Centiloid
  pipeline works in MNI space with no FreeSurfer segmentation, so there are no regional ggseg maps for amyloid here: the report shows the final result.

## Install

```bash
pip install ggseg shapely nibabel matplotlib numpy
```

## Check that it works (no FreeSurfer, no data)

```bash
python3 code/figures/test_figures.py --keep figures_test
```

Builds a synthetic brain with known SUVR per region for each tracer, runs the three steps and checks that the
SUVR recovered from the tables equals the planted one, that the reference region has SUVR 1.0 and that the
PDFs are written. It also checks that the numbers of panel a sit at mirrored places on the left and right
hemispheres. Expected last line: `ALL TESTS PASSED`. Use `--tracer tau|fdg|amyloid` for a single tracer.

## Run on a pipeline subject

Tau (reference: cerebellar cortex):

```bash
S=pet_pipeline/output/<ID>
python3 code/figures/make_report.py --id <ID> --tracer tau \
  --t1 $S/mri/nu.mgz --seg $S/mri/aparc+aseg.mgz --segstats $S/output.csv \
  --pet $S/rtau_pet_summed.nii --outdir figures/<ID>
```

FDG (reference: pons; adds the brainstem table):

```bash
S=pet_pipeline/output/<ID>
python3 code/figures/make_report.py --id <ID> --tracer fdg \
  --t1 $S/mri/nu.mgz --seg $S/mri/aparc+aseg.mgz --segstats $S/output_fdg.csv \
  --pons-stats $S/output_brainstem_fdg.csv --pet $S/rfdg_pet_summed.nii --outdir figures/<ID>
```

Amyloid (reference: whole cerebellum). The Centiloid pipeline works in MNI space and has no FreeSurfer
segmentation, so this needs an `mri_segstats` table of the amyloid PET on `aparc+aseg`, built like the tau one.
`--ctx-suvr` and `--centiloid` (from the Centiloid run) are printed in the report header:

```bash
python3 code/figures/make_report.py --id <ID> --tracer amyloid \
  --t1 <T1 or nu.mgz> --seg <aparc+aseg.mgz> --segstats <output.csv> --pet <PET in T1 space> \
  --ctx-suvr 1.55 --centiloid 107.1 --outdir figures/<ID>
```

Outputs in `--outdir`: `<id>_report.pdf` (the report), `<id>_overlay.pdf` / `.png`, `<id>_dk.json`, `<id>_aseg.json`,
`<id>_suvr.nii.gz`.

## Notes

* The SUVR image is the PET divided by the reference mean of the same `output.csv`, so the figure agrees with
  the values of the pipeline.
* Tracer presets (label, reference, colour range) are in `make_report.py`; override the range with `--vmin/--vmax`.
* Step 2 draws the whole brain (CSF excluded), lightly smoothed (`--smooth-mm`, default 2) and semi-transparent
  (`--alpha`, default 0.6) with the `turbo` colour map (blue = low, red = high). Hide low values with `--thr`,
  or change the colour map with `--cmap`, by running `step2_pet_mri_overlay.py` directly.
* The `ggseg` 0.1 data stores the large medial piece of the left superior frontal gyrus inside `superiorparietal_left`.
  `step3_report.py` moves it back (`_dk_fix`), so region 2 has the colour and the number of its own value, mirrored
  with respect to the right hemisphere. The fix does nothing if a newer `ggseg` has the data correct.
* The PETAL logo in the header is drawn by the report scripts themselves
  (`code/figures/_branding.py`), from `docs/assets/PETAL_logo.jpeg`, so a report comes out branded
  without anyone retouching the PDF. The header band grows from 15 mm to 24 mm to hold it. Use
  `--logo <file>` for a different image, or `--logo ''` for the original header with none; if the
  file is missing the logo is skipped and the header keeps its plain height, so the scripts still
  run in a checkout without `docs/`.
* `make_report.py` prints one line (`Report: <path>`). `--verbose` shows every step, `--quiet` prints nothing
  unless something fails (what `run_public_pipeline.sh` uses).
