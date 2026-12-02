#!/usr/bin/env python3
"""
One-page amyloid PET report for the Centiloid pipeline (MNI space, no FreeSurfer segmentation).

  Header   subject, tracer, VOI method, SUVR reference
  Result   cortical SUVR and Centiloid
  Image    voxel-wise SUVR overlay on the MNI template (PNG from step2_pet_mri_overlay.py --no-letters)

Example
  python amyloid_report.py --id 225403 --overlay 225403_overlay.png --suvr 1.6433 --centiloid 105.62 \
      --tracer "[18F]florbetapir" --voi-method klunk --out 225403_report.pdf
"""
import argparse

import _branding

import matplotlib
matplotlib.use("Agg")
import matplotlib.image as mpimg
import matplotlib.patches as patches
import matplotlib.pyplot as plt

FS = 8


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--id", required=True)
    ap.add_argument("--overlay", required=True, help="PNG from step2_pet_mri_overlay.py (use --no-letters)")
    ap.add_argument("--suvr", type=float, required=True, help="Cortical SUVR")
    ap.add_argument("--centiloid", type=float, required=True)
    ap.add_argument("--tracer", default="[18F]florbetapir")
    ap.add_argument("--voi-method", default="", help="e.g. klunk (Standard Centiloid VOIs) or avid")
    ap.add_argument("--reference", default="whole cerebellum")
    ap.add_argument("--out", default="amyloid_report.pdf")
    _branding.add_argument(ap)
    a = ap.parse_args()
    logo = _branding.resolve(a.logo)

    ov = mpimg.imread(a.overlay)
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": FS, "pdf.fonttype": 42})
    W, head, res, gap = 174, _branding.head_mm(logo), 20, 5
    hc = W * ov.shape[0] / ov.shape[1]
    H = head + res + gap + 5 + hc + 2
    fig = plt.figure(figsize=(W / 25.4, H / 25.4))

    def axes(x, y, w, h):
        return fig.add_axes([x / W, 1 - (y + h) / H, w / W, h / H])

    def text(x, y, s, **kw):
        fig.text(x / W, 1 - y / H, s, va="top", **kw)

    hd = axes(0, 0, W, head - 3)
    hd.add_patch(patches.Rectangle((0, 0), 1, 1, fc="0.93", ec="none", transform=hd.transAxes))
    hd.axis("off")
    _branding.draw(axes, W, head, logo)
    text(2, 1.5, f"Amyloid PET report — {a.id}", fontsize=FS + 2, fontweight="bold")
    voi = {"klunk": "Standard Centiloid VOIs", "avid": "Avid VOIs (Joshi 2015)"}.get(a.voi_method, a.voi_method)
    info = a.tracer + (f"  ·  {voi}" if voi else "") + f"  ·  SUVR reference: {a.reference}"
    text(2, 7, info, fontsize=FS)

    y = head + gap
    text(0, y - 1, "Result", fontsize=FS + 1, fontweight="bold")
    for k, (label, val) in enumerate((("Cortical SUVR", f"{a.suvr:.2f}"), ("Centiloid", f"{a.centiloid:.1f}"))):
        x0 = 4 + k * 70
        text(x0, y + 5, label, fontsize=FS, color="0.35")
        text(x0, y + 9, val, fontsize=FS + 12, fontweight="bold")

    y = head + res + gap + 2
    text(0, y, "PET on MRI (voxel-wise SUVR, MNI template)", fontsize=FS)
    axc = axes(0, y + 5, W, hc)
    axc.imshow(ov)
    axc.axis("off")

    fig.savefig(a.out, dpi=600 if a.out.lower().endswith((".png", ".tif", ".tiff")) else None, facecolor="w")
    print(f"Saved {a.out}  ({W} x {H:.0f} mm)")


if __name__ == "__main__":
    main()
