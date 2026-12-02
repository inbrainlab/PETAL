#!/usr/bin/env python3
"""
Step 2 of 3 -- PET SUVR overlaid on T1-weighted MRI, publication figure (EJNMMI style).

Each row is one PET image (e.g. tau, FDG, amyloid); the columns are sagittal,
coronal and axial slices. The PET is shown in colour over the greyscale MRI,
with a colour bar in SUVR units. Panel letters (a, b, c...) are lowercase bold.

Two display modes
  voxel     : the SUVR image itself (voxel-wise uptake).
  regional  : each region of a FreeSurfer segmentation (aparc+aseg) is painted
              with its mean SUVR, like a ggseg map but in volume space.

The PET must already be an SUVR image. It is resampled automatically onto the
T1 grid using the affine of each file, so both must be co-registered (e.g. the
PET in T1/FreeSurfer space produced by the pipeline).

Examples
  # one tracer, voxel-wise
  python step2_pet_mri_overlay.py --t1 nu.nii.gz \
      --pet suvr_tau.nii.gz --label "Tau" --out fig_tau.pdf

  # three tracers, regional, with segmentation
  python step2_pet_mri_overlay.py --t1 nu.nii.gz --seg aparc+aseg.nii.gz --mode regional \
      --pet tau.nii.gz fdg.nii.gz amy.nii.gz --label Tau FDG Amyloid \
      --vmin 0.8 0.6 0.8 --vmax 2.5 1.6 2.2 --out fig_overlay.pdf

FreeSurfer .mgz files are read directly (nibabel).
"""
import argparse

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import nibabel as nib
from nibabel.processing import resample_from_to
from scipy.ndimage import gaussian_filter

MM = 1 / 25.4  # inches per mm


def load_ras(path):
    return nib.as_closest_canonical(nib.load(path))


def to_t1_grid(img, t1, order):
    return resample_from_to(img, t1, order=order).get_fdata()


def regional_map(suvr, seg, min_vox=20):
    """Paint every segmentation label (except 0 and white matter/CSF) with its mean SUVR."""
    out = np.full(suvr.shape, np.nan)
    skip = {0, 2, 41, 4, 43, 5, 44, 14, 15, 24, 31, 63, 72, 77, 85, 251, 252, 253, 254, 255}
    for lab in np.unique(seg).astype(int):
        if lab in skip:
            continue
        m = seg == lab
        if m.sum() >= min_vox:
            out[m] = np.nanmean(suvr[m])
    return out


CSF_LABELS = [4, 5, 14, 15, 24, 43, 44, 72, 31, 63, 77, 85, 251, 252, 253, 254, 255]   # ventricles, CSF, choroid plexus, WM lesions, CC


def smooth_nan(vol, mask, sigma_vox):
    """Gaussian smoothing restricted to `mask` (normalised convolution: no bleeding from outside the brain)."""
    if not np.any(sigma_vox):
        return np.where(mask, vol, np.nan)
    m = mask.astype(float)
    num = gaussian_filter(np.where(mask, vol, 0.0), sigma_vox)
    den = gaussian_filter(m, sigma_vox)
    return np.where(mask & (den > 1e-3), num / np.maximum(den, 1e-3), np.nan)


# orientation letters (display orientation of views(): sagittal A on the right, others radiological-neurological = L on the left)
LETTERS = [("P", "A", "I", "S"), ("L", "R", "I", "S"), ("L", "R", "P", "A")]   # (left, right, bottom, top) per view


def pick_slices(brain, zoom_z, coords):
    """Slice indices (x, y, z) in voxels. coords in voxels, or None for the centre of mass of the
    BRAIN mask (not of the whole head: a T1 with neck and skull would put the axial cut too low),
    with the axial cut moved 10 mm up so it shows the basal ganglia and the lateral ventricles."""
    if coords is not None:
        return tuple(coords)
    idx = np.argwhere(brain).mean(axis=0).round().astype(int)
    idx[2] = min(idx[2] + int(round(10.0 / zoom_z)), brain.shape[2] - 1)
    return tuple(idx)


def crop_box(mask2d, pad=4):
    r = np.where(mask2d.any(axis=1))[0]
    c = np.where(mask2d.any(axis=0))[0]
    if r.size == 0:
        return slice(None), slice(None)
    return (slice(max(r[0] - pad, 0), r[-1] + pad + 1),
            slice(max(c[0] - pad, 0), c[-1] + pad + 1))


def views(vol, x, y, z):
    """Return sagittal, coronal, axial 2-D slices in display orientation (RAS input)."""
    sag = np.rot90(vol[x, :, :])   # anterior to the right, superior up
    cor = np.rot90(vol[:, y, :])   # radiological convention is NOT used
    axi = np.rot90(vol[:, :, z])   # anterior up
    return [sag, cor, axi]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--t1", required=True, help="T1-weighted MRI (NIfTI or .mgz)")
    ap.add_argument("--pet", required=True, nargs="+", help="SUVR image(s), one per row")
    ap.add_argument("--label", nargs="+", help="Row labels, e.g. Tau FDG Amyloid")
    ap.add_argument("--seg", help="FreeSurfer aparc+aseg (needed for --mode regional; also used as brain mask)")
    ap.add_argument("--mode", choices=["voxel", "regional"], default="voxel")
    ap.add_argument("--vmin", type=float, nargs="+", help="Colour scale minimum per row (SUVR)")
    ap.add_argument("--vmax", type=float, nargs="+", help="Colour scale maximum per row (SUVR)")
    ap.add_argument("--thr", type=float, nargs="+",
                    help="Hide SUVR below this value per row (default: show the whole brain; vmin in regional mode)")
    ap.add_argument("--cmap", default="turbo", help="Matplotlib colour map (default turbo: blue-green-yellow-red)")
    ap.add_argument("--alpha", type=float, default=0.6, help="PET opacity (default 0.6, the MRI shows through)")
    ap.add_argument("--smooth-mm", type=float, default=2.0, help="Gaussian smoothing of the SUVR image in mm, voxel mode (default 2; 0 = none)")
    ap.add_argument("--slices", type=int, nargs=3, metavar=("X", "Y", "Z"),
                    help="Slice indices in voxels of the T1 (default: brain centre)")
    ap.add_argument("--width-mm", type=float, default=174, help="Figure width in mm (default 174)")
    ap.add_argument("--font-pt", type=float, default=8, help="Font size in pt (default 8)")
    ap.add_argument("--views", default="sag,cor,axi",
                    help="Views to draw, in order, from sag, cor, axi (default all three; e.g. axi,cor for two large views)")
    ap.add_argument("--no-letters", action="store_true", help="Do not draw panel letters")
    ap.add_argument("--out", default="pet_mri_overlay.pdf", help="Output file (.pdf vector, or .png/.tif at 600 dpi)")
    a = ap.parse_args()

    n = len(a.pet)
    labels = a.label or [""] * n
    if len(labels) != n:
        ap.error("--label needs one value per --pet")
    if a.mode == "regional" and not a.seg:
        ap.error("--mode regional needs --seg")

    def per_row(v, name):
        if v is None:
            return [None] * n
        if len(v) == 1:
            return v * n
        if len(v) != n:
            ap.error(f"{name} needs 1 value or one per --pet")
        return v

    vmins, vmaxs, thrs = per_row(a.vmin, "--vmin"), per_row(a.vmax, "--vmax"), per_row(a.thr, "--thr")

    t1img = load_ras(a.t1)
    t1 = t1img.get_fdata()
    seg = to_t1_grid(load_ras(a.seg), t1img, order=0) if a.seg else None
    brain = (seg > 0) if seg is not None else (t1 > np.percentile(t1[t1 > 0], 20))
    x, y, z = pick_slices(brain, t1img.header.get_zooms()[2], a.slices)

    # T1 display range
    t1lo, t1hi = np.percentile(t1[brain], [1, 99.5])

    plt.rcParams.update({"font.size": a.font_pt, "font.family": "DejaVu Sans",
                         "axes.linewidth": 0.5, "pdf.fonttype": 42})

    # layout: 3 image columns + a narrow colour-bar column; row height from aspect
    names = ["sag", "cor", "axi"]
    sel = [names.index(v.strip()) for v in a.views.split(",")]
    nv = len(sel)
    t1views = [views(t1, x, y, z)[k] for k in sel]
    boxes = [crop_box(views(brain.astype(float), x, y, z)[k] > 0.5) for k in sel]
    t1views = [v[b] for v, b in zip(t1views, boxes)]
    ratios = [v.shape[1] / v.shape[0] for v in t1views]
    W = a.width_mm * MM
    label_w = 0.06 if any(labels) else 0.0
    cbar_w = 0.07
    img_w = W * (1 - label_w - cbar_w)
    row_h = img_w / sum(ratios)
    H = row_h * n + 0.15
    fig = plt.figure(figsize=(W, H))
    gs = fig.add_gridspec(n, nv + 1, width_ratios=ratios + [sum(ratios) * cbar_w / (1 - label_w - cbar_w)],
                          left=label_w, right=0.99, top=1 - 0.05 / H, bottom=0.05 / H,
                          wspace=0.02, hspace=0.04)

    for i, path in enumerate(a.pet):
        suvr = to_t1_grid(load_ras(path), t1img, order=1)
        tissue = brain & ~np.isin(seg, CSF_LABELS) if seg is not None else brain
        if a.mode == "regional":
            suvr[~brain] = np.nan
            suvr = regional_map(suvr, seg)
        else:
            sig = a.smooth_mm / np.array(t1img.header.get_zooms()[:3], dtype=float)
            suvr = smooth_nan(suvr, tissue, sig)
        vals = suvr[np.isfinite(suvr)]
        vmin = vmins[i] if vmins[i] is not None else float(np.percentile(vals, 5))
        vmax = vmaxs[i] if vmaxs[i] is not None else float(np.percentile(vals, 99))
        thr = thrs[i] if thrs[i] is not None else (vmin if a.mode == "regional" else -np.inf)
        pet = np.where(suvr >= thr, suvr, np.nan)

        allbg, allov = views(t1, x, y, z), views(pet, x, y, z)
        for j, (k, box) in enumerate(zip(sel, boxes)):
            bg, ov = allbg[k], allov[k]
            ax = fig.add_subplot(gs[i, j])
            ax.imshow(bg[box], cmap="gray", vmin=t1lo, vmax=t1hi, interpolation="nearest")
            im = ax.imshow(ov[box], cmap=a.cmap, vmin=vmin, vmax=vmax, alpha=a.alpha,
                           interpolation="nearest" if a.mode == "regional" else "bilinear")
            ax.set_axis_off()
            l, r, b, t = LETTERS[k]
            kw = dict(transform=ax.transAxes, color="#ffe34d", fontsize=a.font_pt - 2, fontweight="bold")
            ax.text(0.015, 0.5, l, ha="left", va="center", **kw); ax.text(0.985, 0.5, r, ha="right", va="center", **kw)
            ax.text(0.5, 0.012, b, ha="center", va="bottom", **kw); ax.text(0.5, 0.988, t, ha="center", va="top", **kw)
            if j == 0:
                if not a.no_letters:
                    ax.text(-0.02, 1.0, "abcdefghijklmnopqrstuvwxyz"[i],
                            transform=ax.transAxes, fontweight="bold", va="top", ha="right",
                            fontsize=a.font_pt + 1)
                if labels[i]:
                    ax.text(-0.02, 0.5, labels[i], transform=ax.transAxes, rotation=90,
                            va="center", ha="right")
        cax = fig.add_subplot(gs[i, nv])
        pos = cax.get_position()
        cax.set_position([pos.x0 + pos.width * 0.25, pos.y0 + pos.height * 0.1,
                          pos.width * 0.2, pos.height * 0.7])
        cb = fig.colorbar(matplotlib.cm.ScalarMappable(matplotlib.colors.Normalize(vmin, vmax), cmap=a.cmap), cax=cax)   # opaque bar
        cax.set_title("SUVR", fontsize=a.font_pt, pad=6)
        cb.ax.tick_params(labelsize=a.font_pt, width=0.5, length=2)
        cb.outline.set_linewidth(0.5)

    dpi = 600
    fig.savefig(a.out, dpi=dpi)
    print(f"Saved {a.out}  ({W / MM:.0f} x {H / MM:.0f} mm; slices x={x}, y={y}, z={z})")


if __name__ == "__main__":
    main()
