# Installation Guide (from a blank machine)

This walks through everything a fresh Linux/macOS machine needs before
`code/replication_tool/run_public_pipeline.sh` can run.

Every step below is CPU-only (classic FreeSurfer `recon-all`, the
default method, `RECON_METHOD=freesurfer`). The GPU/FastSurfer path
(`RECON_METHOD=fastsurfer`) is optional — skip it if you only plan to
use classic FreeSurfer.

The working directory used throughout this guide is the `pet_pipeline/` folder that comes inside this
repository. It is the default of `PETPIPELINE_BASE`, so the scripts find it without any setting, and there is
nothing to define or export.

**Every command of this guide is relative to the folder where you unzipped the repository** (the one that
contains `code/` and `docs/`). Go there first, and check that you are really there before anything else:

```bash
cd /path/where/you/unzipped/the/repository
ls code/replication_tool/run_public_pipeline.sh    # must print the path; if it errors, you are in the wrong folder
```

Do not skip that check. If you run the steps below from somewhere else, most of them will **not** fail: the
`mkdir -p` commands simply create a second, parallel `pet_pipeline/` folder where you are standing, the license
and the 4 GB runtime land in it, and every verification in this guide passes. Nothing would tell you anything
is wrong until the pipeline itself cannot find them, at the very end. Each new terminal starts in your home
folder, so run the `cd` again every time you come back to this guide.

**If you install anything below at a different path than shown here,
this is where to change it in the code:**

| What | Default in this guide | Edit this variable, in this file |
|---|---|---|
| Working directory | `<repository>/pet_pipeline/` (this is the default -- no edit needed) | `PETPIPELINE_BASE` — `code/replication_tool/run_public_pipeline.sh` line 32 |
| FreeSurfer license | `$PETPIPELINE_BASE/fs_license/.license` | `FS_LICENSE_DIR` — `code/replication_tool/run_public_pipeline.sh` line 35 (derives from `PETPIPELINE_BASE` by default) |
| Matlab Compiled Runtime (MCR v97) | `$PETPIPELINE_BASE/MCRv97` | `MCR_DIR` in `code/replication_tool/run_public_pipeline.sh` (configuration block, next to `PETPIPELINE_BASE`/`FS_LICENSE_DIR`), defaults to `$PETPIPELINE_BASE/MCRv97` and can be overridden by exporting `MCR_DIR` |
| Python virtualenv | `~/.venv_pet_pipeline` | `PYTHON` — `code/replication_tool/run_public_pipeline.sh` line 38 |
| Subject data folder | `$PETPIPELINE_BASE/mri_data` | `MRI_DATA_DIR` — `code/replication_tool/run_public_pipeline.sh` line 33 (or export the `MRI_DATA_DIR` environment variable instead of editing the script) |
| SPM standalone (Centiloid only, alternative to MATLAB) | launcher `$PETPIPELINE_BASE/spm12_standalone/run_spm*.sh`, runtime `$PETPIPELINE_BASE/spm12_standalone/MATLAB_Runtime/R*/` | export `CENTILOID_SPM_STANDALONE_RUN` and `CENTILOID_SPM_MCR_DIR` (section 8A) |
| MATLAB (Centiloid only) | `/opt/MATLAB/R2022b/bin/matlab` | `MATLAB_BIN` in `code/centiloid/centiloid_pipeline_tracers.py` (configuration block), or export `CENTILOID_MATLAB_BIN` |
| SPM12 (Centiloid only) | `/opt/MATLAB/R2022b/toolbox/spm12` | `SPM12_PATH` in `code/centiloid/centiloid_pipeline_tracers.py`, or export `CENTILOID_SPM12_PATH` |
| MNI template (Centiloid only) | found automatically inside the SPM standalone (`spm12_mcr/.../canonical/avg152T1.nii`); otherwise `/opt/MATLAB/R2022b/toolbox/spm12/canonical/avg152T1.nii` | `MNI_TEMPLATE` in `code/centiloid/centiloid_pipeline_tracers.py`, or export `CENTILOID_MNI_TEMPLATE` |

Line numbers are for this version of the script; if they've drifted,
search for the `# ── configuration ──` block near the top of the file
— every path used by the script is declared there.

## 1. Docker

Linux — the official convenience script installs Docker Engine on most
distributions in one line:

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER   # then log out/in for this to take effect
```

macOS — install Docker Desktop:
https://www.docker.com/products/docker-desktop/

For a manual, distribution-specific install (or troubleshooting), see
Docker's own guide: https://docs.docker.com/engine/install/

Verify either way:

```bash
docker run --rm hello-world
```

## 2. Docker images

Both images are pulled straight from Docker Hub — no local build needed:

- `freesurfer/freesurfer:7.4.1` (required, classic FreeSurfer, the
  default method): https://hub.docker.com/r/freesurfer/freesurfer
- `deepmi/fastsurfer:cu126-v2.4.2` (optional, only for
  `RECON_METHOD=fastsurfer`, GPU/secondary method):
  https://hub.docker.com/r/deepmi/fastsurfer

```bash
# required — classic FreeSurfer (default method)
docker pull freesurfer/freesurfer:7.4.1

# optional — only if you plan to use RECON_METHOD=fastsurfer (GPU, secondary method)
docker pull deepmi/fastsurfer:cu126-v2.4.2
```

The FastSurfer image also needs the NVIDIA Container Toolkit and a
compatible GPU/driver — see NVIDIA's install docs for your distribution.
Not needed for the default classic-FreeSurfer path.

## 3. FreeSurfer license

Request a free license at
https://surfer.nmr.mgh.harvard.edu/registration.html, then save it as:

```bash
# the pet_pipeline/fs_license/ folder already comes with the repository, so there is nothing to create:
# if nano says the directory does not exist, you are in the wrong folder (see the top of this guide)
nano pet_pipeline/fs_license/.license   # paste the license content you received into this file
```

The script checks for this exact path and hard-fails if it is missing.

## 4. Matlab Compiled Runtime (MCR v97)

Needed by `segmentBS.sh` (brainstem/pons segmentation) — a free runtime
only, not a full Matlab install. Download MCR v97 (R2019b) for your
platform from MathWorks:
https://www.mathworks.com/products/compiler/matlab-runtime.html.

**Installer quirk (read this before running it):** the MathWorks installer
always creates its own version-named subfolder (`v97`) inside whatever
`-destinationFolder` you give it — it never places the runtime files
directly in that folder. If you install straight into
`$PETPIPELINE_BASE/MCRv97`, you end up with the real files one level too
deep, at `$PETPIPELINE_BASE/MCRv97/v97/...`, and FreeSurfer's Docker image
will fail to find the runtime (or fail with a `libmwmclmcrrt.so.9.7`
error if a previous, partial install already left some files directly in
that path). Install into a temporary folder instead, then copy the contents of the `v97`
subfolder into `MCRv97` (the repository ships that folder, empty, inside `pet_pipeline/`).

MathWorks ships the MCR installer as a zip; once you download and extract it (into `~/Downloads`, like everything
else in this guide), the installer binary ends up somewhere like
`~/Downloads/MATLAB_Runtime_R2019b_Update_*_glnxa64/install` (the exact folder name depends on the file you
downloaded). Run it from there:

Run these from the repository folder; the installer itself is started from a subshell, so you stay there.

```bash
(cd ~/Downloads/MATLAB_Runtime_R2019b_Update_*_glnxa64 && ./install -mode silent -agreeToLicense yes -destinationFolder ~/mcr_install_tmp)   # run the installer from the folder where you extracted it (the * matches whatever update number you downloaded; must match exactly one folder), into a temporary folder, never straight into the final MCRv97 path
rsync -a ~/mcr_install_tmp/v97/ pet_pipeline/MCRv97/   # copy the contents of the installer's own v97 subfolder into the MCRv97 folder the repository already ships (the trailing slashes matter: they copy the contents, not the folder itself, and unlike "mv *" they include hidden files)
rm -rf ~/mcr_install_tmp   # remove the temporary folder
```

Confirm the runtime lands directly at `pet_pipeline/MCRv97` (FreeSurfer's
Docker image expects that exact path — it is hardcoded in the script,
see the table above, and derives from `PETPIPELINE_BASE`):

```bash
ls pet_pipeline/MCRv97/bin/glnxa64/libmwlaunchermain.so
ls pet_pipeline/MCRv97/runtime/glnxa64/libmwmclmcrrt.so.9.7
```

Both files must exist, or `segmentBS.sh` will fail (the second one only
shows up once the full runtime, not just a partial install, is in place).
`check_install.sh` (see below) verifies this for you.

## 5. Python virtualenv

```bash
python3 -m venv ~/.venv_pet_pipeline
~/.venv_pet_pipeline/bin/pip install --upgrade pip
~/.venv_pet_pipeline/bin/pip install nibabel numpy pandas scipy matplotlib openpyxl

# PET report figures (code/figures/) and the cohort NRMSE plot
~/.venv_pet_pipeline/bin/pip install ggseg shapely adjustText
```

Or install everything at once with `~/.venv_pet_pipeline/bin/pip install -r requirements.txt`.

The pipeline utilizes a dedicated virtual environment located at `~/.venv_pet_pipeline`. Installing all
dependencies (`nibabel`, `numpy`, `pandas`, `scipy`, `matplotlib`, and `openpyxl`) in one go ensures full
support across Tau, FDG, and Centiloid modules.

The second line is only needed for the figures: `ggseg` and `shapely` draw the regional brain maps of the
one-page PET report (see [FIGURES.md](FIGURES.md)), and `adjustText` lays out the labels of the cohort NRMSE
plot (`code/tau_fdg/nrmse_cohort.py`). Without them the pipeline still runs end to end and the report is
skipped with a notice, or you can skip it yourself with `--no-figures`.

**Automatic Environment Routing.** You never need to manually activate the virtual environment. Pipeline
wrappers (`run_public_pipeline.sh`, `check_install.sh`, `check_install_centiloid.sh`) and the standalone
Python scripts that are meant to be launched by hand (`centiloid_pipeline_tracers.py`,
`klunk_gaain_validation_plot.py`, `compare_bilateral.py`, `compare_with_published.py`) automatically detect
`~/.venv_pet_pipeline/bin/python3` and self-launch under it if invoked with plain `python3`.

The remaining Python scripts (`evaluate_subject.py`, `nrmse_cohort.py` and the other helpers under
`code/`) do not route themselves, because the wrappers above already call them with the virtualenv's
interpreter. If you run one of them directly, call it with that interpreter:
`~/.venv_pet_pipeline/bin/python3 code/replication_tool/evaluate_subject.py ...`

If you used a different virtualenv path, export `PYTHON` to point at its `python3` and the same routing uses
that instead:

```bash
export PYTHON=/path/to/your/venv/bin/python3
```

## 6. Place your subject data

Two naming conventions are recognized, each with its own subject-ID
scheme (don't mix them within the same subject folder):

```
# A4 convention (subject IDs like B99999999)
pet_pipeline/mri_data/B99999999/B99999999_T1.nii
pet_pipeline/mri_data/B99999999/A4_B99999999_MR_Flortaucipir_Br_*.nii   # FTP
pet_pipeline/mri_data/B99999999/A4_B99999999_MR_FDG_Br_*.nii            # FDG

# ADNI convention (subject IDs like 999_S_9999, with the ADNI Image ID)
pet_pipeline/mri_data/999_S_9999/999_S_9999_I123456_T1.nii
pet_pipeline/mri_data/999_S_9999/999_S_9999_I123456_FTP.nii             # or _AV1451.nii
pet_pipeline/mri_data/999_S_9999/999_S_9999_I123456_FDG.nii
```

If your files use neither naming, set `PET_GLOB_FTP`/`PET_GLOB_FDG` to
your own glob pattern before running the script.

## 7. dcm2niix (only if you are converting DICOM to NIfTI yourself)

Only needed for `code/dicom_to_nifti/dicom_to_nifti.py` (section 6 above assumes you already have NIfTI
files). Skip this if your data is already NIfTI.

```bash
# Debian/Ubuntu
sudo apt-get update && sudo apt-get install -y dcm2niix

# macOS (Homebrew)
brew install dcm2niix
```

If your distribution's package is older than v1.0.20240202 (the version used in this work) or unavailable,
download a prebuilt binary from the project's releases page instead:
https://github.com/rordenlab/dcm2niix/releases. Extract it anywhere and either add that folder to your
`PATH`, or pass `--dcm2niix /path/to/dcm2niix` to `dicom_to_nifti.py` every time (see `code/dicom_to_nifti/`'s
own usage in its docstring, `python3 code/dicom_to_nifti/dicom_to_nifti.py --help`).

Verify either way:

```bash
dcm2niix -v
```

**Getting the NIfTI files named the way `run_public_pipeline.sh` expects.** `dicom_to_nifti.py` converts and
organizes files under its own `--outdir` folder using dcm2niix's own output names, which do not match section 6's
naming convention by themselves. There are three ways to run it:

- without `--rename`: the files stay organized under `--outdir` with dcm2niix's own names; nothing is renamed.
- with `--rename` on its own (no folder after it): the organized files are renamed in place inside
  `--outdir` itself, to `<SUBJECT>_T1.nii`, `<SUBJECT>_FTP.nii`, `<SUBJECT>_FDG.nii`, etc. -- exactly what
  `run_public_pipeline.sh` looks for.
- with `--rename <folder>`: the organized files are moved and renamed into `<folder>` instead -- typically
  the `mri_data` folder `run_public_pipeline.sh` itself defaults to (`PETPIPELINE_BASE/mri_data`).

Either way it is a move, not a copy: the original dcm2niix-named file does not stick around alongside the
renamed one.

If a subject has more than one file of the same scan type, the one with the earliest scan date is used, and
the rest are printed so you can review them by hand:

```bash
python3 code/dicom_to_nifti/dicom_to_nifti.py --indir ~/Downloads/adni_download \
    --outdir ~/Downloads/pet_pipeline_raw --rename pet_pipeline/mri_data
```

## 8. SPM (only needed for Centiloid/amyloid)

Only `code/centiloid/centiloid_pipeline_tracers.py` needs this -- Tau and FDG (`run_public_pipeline.sh`)
never call SPM, so skip this section entirely if you are not processing Centiloid/florbetapir.

SPM can run in either of two ways. The script uses whichever it finds (standalone first), so you only
need **one** of them:

- **A. SPM standalone (recommended, free, no MATLAB license).** Compiled SPM plus the free MATLAB Runtime.
- **B. MATLAB + SPM12** (you already have a licensed MATLAB). See "B. Using a licensed MATLAB" below.

### A. SPM standalone (Linux)

The MATLAB Runtime **must match the release in the SPM zip's file name** (the zip below says `R2022b`, so the
runtime must be R2022b). This is a different runtime from the MCR v97 of section 4. You need about 8 GB free
while installing (about 4 GB once the zips are deleted), and no root access.

```bash
# The whole block runs inside ( ): it stops at the first error instead of carrying on
# in the wrong folder, and your shell is left where it started, in the repository folder.
( set -e

  cd pet_pipeline                       # fails here, before anything is created, if you are in the wrong folder
  mkdir -p spm12_standalone/MATLAB_Runtime
  cd spm12_standalone

  # 1. MATLAB Runtime R2022b (3.9 GB download) -> installed into MATLAB_Runtime/R2022b
  wget -c https://ssd.mathworks.com/supportfiles/downloads/R2022b/Release/10/deployment_files/installer/complete/glnxa64/MATLAB_Runtime_R2022b_Update_10_glnxa64.zip
  unzip -q MATLAB_Runtime_R2022b_Update_10_glnxa64.zip -d mcr_installer
  (cd mcr_installer && ./install -mode silent -agreeToLicense yes -destinationFolder "$(cd ../MATLAB_Runtime && pwd)")

  # 2. SPM12 standalone r7771 for R2022b -> launcher lands directly in spm12_standalone/
  wget -c https://www.fil.ion.ucl.ac.uk/spm/download/restricted/utopia/spm12/spm12_r7771_Linux_R2022b.zip
  unzip -q spm12_r7771_Linux_R2022b.zip -d spm_tmp
  rsync -a spm_tmp/spm12/ .            # trailing slashes: the contents, hidden files included
  rm -rf spm_tmp
  chmod +x run_spm12.sh spm12

  # 3. Clean up the downloads (only the ones this block created)
  rm -rf mcr_installer MATLAB_Runtime_R2022b_Update_10_glnxa64.zip spm12_r7771_Linux_R2022b.zip
)
```

The silent installer prints nothing for 5-10 minutes; that is normal. Check it worked (the **first** run unpacks
SPM's archive and takes 1-2 minutes; later runs start in seconds):

```bash
(cd pet_pipeline/spm12_standalone && ./run_spm12.sh MATLAB_Runtime/R2022b eval "disp(spm('Ver'))")   # prints: SPM12
```

If it stops with an error about a missing `libXt`, `libXext`, `libXmu`, `libXrender`, `libnsl` or `libasound`,
install them and run it again (Debian/Ubuntu; on Ubuntu 24.04 the last one is `libasound2t64`):

```bash
sudo apt-get install -y libxt6 libxext6 libxmu6 libxrender1 libnsl2 libasound2t64
```

If it complains about a lock on the runtime's cache folder, run it once with `MCR_INHIBIT_CTF_LOCK=1` in front.

SPM's own templates (`canonical/avg152T1.nii` and the Old Segment tissue priors in `toolbox/OldSeg/`) live
inside the folder (`spm12_mcr/`) that this first run just unpacked. `centiloid_pipeline_tracers.py` finds them
there by itself, and finds the launcher (`run_spm*.sh` in `$PETPIPELINE_BASE/spm12_standalone/`) and the runtime
(`$PETPIPELINE_BASE/spm12_standalone/MATLAB_Runtime/R*/`) too, which is exactly where the commands above put
everything. **You do not need to export anything.** If SPM was never run, the pipeline stops with a message
telling you to run it once (the line above does exactly that).

Before processing anything, check the whole Centiloid setup (SPM, templates, FSL, VOIs, Python, your data) with
`bash code/centiloid/check_install_centiloid.sh` -- see "Checking everything is installed" below. It tells you,
for each problem, how to fix it.

**Different location, SPM version or OS.** Any SPM version works (SPM12, SPM25, ...), as long as you install the
Runtime release named in *that* zip's file name (see
https://www.fil.ion.ucl.ac.uk/spm/docs/installation/standalone/ for the macOS and Windows builds). If something
is somewhere else, export its path and it wins over the automatic search:

```bash
export CENTILOID_SPM_STANDALONE_RUN=/path/to/run_spmXX.sh
export CENTILOID_SPM_MCR_DIR=/path/to/MATLAB_Runtime/<release>
export CENTILOID_MNI_TEMPLATE=/path/to/<spm>/canonical/avg152T1.nii    # only if the templates are not next to the launcher
```

### B. Using a licensed MATLAB

Install MATLAB and the SPM12 toolbox yourself (https://www.fil.ion.ucl.ac.uk/spm/software/spm12/). The script
looks for them at these default paths (the newest MATLAB found under `/opt/MATLAB` or `/usr/local/MATLAB`):

```
MATLAB:        /opt/MATLAB/R2022b/bin/matlab
SPM12:         /opt/MATLAB/R2022b/toolbox/spm12
MNI template:  /opt/MATLAB/R2022b/toolbox/spm12/canonical/avg152T1.nii
```

If yours differ (other MATLAB version or install location), export these before running the script:

```bash
export CENTILOID_MATLAB_BIN=/path/to/bin/matlab
export CENTILOID_SPM12_PATH=/path/to/spm12
export CENTILOID_MNI_TEMPLATE=/path/to/spm12/canonical/avg152T1.nii
```

If both SPM standalone and MATLAB are present, the standalone is used, and the templates are taken from the
standalone too, so SPM and its templates always come from the same place.

## Checking everything is installed

Once you have gone through every step above (1-7, plus 8 if you process Centiloid), run:

```bash
bash code/replication_tool/check_install.sh [--tracer FTP|FDG]
```

It reads the same variables and defaults as `run_public_pipeline.sh` (so it checks exactly what the pipeline will
use on this machine): Docker and the FreeSurfer/FastSurfer images, the FreeSurfer license, the MCR runtime, the
Python virtualenv and its packages, the helper scripts next to the pipeline, `FS_LUT`/`FSROI_LIST` (only needed to
compare against the published values), and whether `MRI_DATA_DIR` has subject folders directly inside it. Each line
is `OK`, `WARN` (optional, the pipeline still runs without it) or `FAIL` (the pipeline will stop on this), with the
exact command to fix it. Exit code is 0 only if nothing failed.

`bash check_install.sh --help` (and the same for `run_public_pipeline.sh` and `run_cohort.sh`) prints the full
usage for that script without running anything.

### Centiloid (amyloid)

Centiloid has its own check, because it needs different tools (SPM and FSL instead of Docker/FreeSurfer):

```bash
bash code/centiloid/check_install_centiloid.sh [--mode a4|gaain] [--voi_method avid|klunk] [--subject ID] [--test-spm]
```

It checks, without processing anything: the pipeline files, Python and its packages (and the `python` command that
`run_all_A4_florbetapir.sh` calls), FSL (`flirt`, `fslstats`), SPM (standalone with its MATLAB Runtime, or MATLAB +
SPM12, in the same order the pipeline uses), SPM's templates (MNI template and Old Segment priors), the VOI files
for the method you choose, and your input data (for `--mode a4`: `<ID>_t1.nii` and `<ID>_pet.nii` in
`pet_pipeline/A4_pipeline_input/<ID>/`, opened to confirm they are readable). Each problem is a `FAIL` line followed
by the exact fix; when nothing fails it prints the command to run. `--test-spm` also launches SPM once to prove it
starts (1-2 minutes the first time). Defaults: `--mode a4`, `--voi_method avid` (or `$VOI_METHOD` if set).

## Running the whole cohort

Once `mri_data/` has more than one subject, use `code/replication_tool/run_cohort.sh` instead of calling
`run_public_pipeline.sh` once per subject by hand. It auto-discovers every subject folder under
`MRI_DATA_DIR`, runs `run_public_pipeline.sh` for each one in turn, and keeps one log file per subject under
`PETPIPELINE_BASE/logs/<SUBJECT>.log`:

```bash
(cd pet_pipeline && mkdir -p logs)   # the shell opens the redirect below before the script runs, so this must exist first
nohup bash code/replication_tool/run_cohort.sh [--tracer FTP|FDG] [--rewrite N|0b|all] > pet_pipeline/logs/cohort.out 2>&1 &
tail -f pet_pipeline/logs/cohort.out
```

Any arguments given to `run_cohort.sh` (for example `--tracer FDG`) are forwarded as-is to
`run_public_pipeline.sh` for every subject. One subject failing does not stop the cohort; a failed subject
is reported at the end together with its log file. `run_public_pipeline.sh` is resumable per subject, so if
the cohort run is interrupted, simply running the same command again continues where it left off instead of
reprocessing finished subjects.

The outputs each run produces are listed in the README, under "What you get out".

