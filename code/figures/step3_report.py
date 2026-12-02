#!/usr/bin/env python3
"""
Step 3 of 3 -- one-page PET report of one subject (174 mm wide).

  Header   subject, tracer, SUVR reference, cortical SUVR and Centiloid
  a        cortical regions (ggseg, Desikan-Killiany) with key regions numbered
  b        subcortical structures, brain stem and cerebellum (ggseg aseg)
  c        PET on MRI (image from step 2)
  d        table with the SUVR of the numbered regions (left / right)

Inputs (from step 1 and step 2):
  --dk       <id>_dk.json
  --aseg     <id>_aseg.json
  --overlay  PNG from step 2 (run it with --no-letters)

Example
  python step3_report.py --id 250722 --dk 250722_dk.json --aseg 250722_aseg.json \
      --overlay ov_250722.png --tracer "[11C]PiB" --dataset "GAAIN Centiloid" \
      --ctx-suvr 2.48 --centiloid 138.5 --out report_250722.pdf

Requirements: pip install ggseg matplotlib shapely nibabel
"""
import argparse
import json
import os.path as op
import re
from glob import glob

import _branding

import matplotlib
matplotlib.use("Agg")
import matplotlib.image as mpimg
import matplotlib.patches as patches
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.path import Path
from shapely.geometry import Polygon

import ggseg
from ggseg import _svg_parse_

GG = op.join(op.dirname(ggseg.__file__), "data")
CMAP = matplotlib.colormaps["turbo"]
FS = 8

# (ggseg file without hemisphere, name, offset of the number label)
CORTICAL = [
    ("rostralmiddlefrontal", "Rostral middle frontal", (0, 0)),
    ("superiorfrontal", "Superior frontal", (0, 0)),
    ("medialorbitofrontal", "Medial orbitofrontal", (-5, 22)),
    ("rostralanteriorcingulate", "Rostral anterior cingulate", (-45, -28)),
    ("posteriorcingulate", "Posterior cingulate", (0, 0)),
    ("precuneus", "Precuneus", (0, 0)),
    ("inferiorparietal", "Inferior parietal", (0, 0)),
    ("middletemporal", "Middle temporal", (0, 0)),
]
# subcortical structures: (ggseg name, display name, bilateral?)
SUBCORT = [
    ("Thalamus", "Thalamus", True),
    ("Caudate", "Caudate", True),
    ("Putamen", "Putamen", True),
    ("Pallidum", "Pallidum", True),
    ("Hippocampus", "Hippocampus", True),
    ("Amygdala", "Amygdala", True),
    ("Brain-Stem", "Brain stem", False),
    ("Cerebellum-Cortex", "Cerebellum", False),
]
# hemisphere of the drawing where each number goes (so they do not overlap)
SUB_SIDE = {"Putamen": "Right", "Pallidum": "Left", "Hippocampus": "Left", "Amygdala": "Right",
            "Thalamus": "Left", "Caudate": "Left"}
# number outside the structure with a leader line (offset in drawing units)
SUB_LEADER = {"Caudate": (70, -45), "Putamen": (190, -40), "Pallidum": (-200, -40)}


MEDIAL_X = 790      # in the "dk" drawing the lateral views end at x ~ 775 and the medial ones start at x ~ 800


def _polys(path_str):
    """Closed polygons of an SVG path string (curves flattened, closing vertex dropped), as shapely polygons."""
    codes, verts = _svg_parse_(path_str)
    out = []
    for p in Path(verts, codes).to_polygons(closed_only=True):
        if len(p) >= 3:
            q = Polygon(p).buffer(0)
            if not q.is_empty:
                out.append(q)
    return out


def _dk_fix():
    """ggseg 0.1 data error: the large MEDIAL piece of the LEFT superior frontal gyrus is stored inside
    superiorparietal_left (on the right hemisphere it is in superiorfrontal_right). Without this fix region 2
    is coloured with the superior parietal value (or grey) and its number lands on the small lateral strip on
    the left but on the medial surface on the right. Move the piece back. Does nothing if the data is correct."""
    sf = open(op.join(GG, "dk", "superiorfrontal_left")).read()
    sp = open(op.join(GG, "dk", "superiorparietal_left")).read()
    if any(q.centroid.x > MEDIAL_X for q in _polys(sf)):
        return sf, sp
    keep, move = [], []
    for sub in re.findall(r"M[^M]*", sp):
        big = [q for q in _polys(sub) if q.centroid.x > MEDIAL_X and q.area > 10000]
        (move if big else keep).append(sub.strip())
    return (sf.strip() + " " + " ".join(move)).strip(), " ".join(keep)


_FIX = {}


def read(atlas, name):
    if atlas == "dk" and name in ("superiorfrontal_left", "superiorparietal_left"):
        if not _FIX:
            _FIX["superiorfrontal_left"], _FIX["superiorparietal_left"] = _dk_fix()
        return _FIX[name]
    return open(op.join(GG, atlas, name)).read()


def label_point(path_str):
    """Point inside the largest piece of a region (the same piece on both hemispheres)."""
    pt = max(_polys(path_str), key=lambda q: q.area).representative_point()
    return pt.x, pt.y


def numbox(ax, x, y, n, **kw):
    ax.text(x, y, str(n), fontsize=FS - 1, ha="center", va="center", color="k",
            bbox=dict(boxstyle="square,pad=0.18", fc="w", ec="k", lw=0.5), **kw)


def draw_atlas(ax, atlas, outlines, data, norm, grey_missing=True):
    """Draw a ggseg atlas with our own colours (without the restrictions of plot_aseg)."""
    _, v = _svg_parse_(" ".join(read(atlas, w) for w in outlines))
    (xmin, ymin), (xmax, ymax) = v.min(0) - 1, v.max(0) + 1
    ax.set_xlim(xmin, xmax); ax.set_ylim(ymax, ymin); ax.set_aspect(1); ax.axis("off")
    regs = sorted(op.basename(f) for f in glob(op.join(GG, atlas, "*")))
    regs.sort(key=lambda r: "Pallidum" in r)        # pallidum on top of the putamen
    for r in outlines:
        c, vv = _svg_parse_(read(atlas, r))
        ax.add_patch(patches.PathPatch(Path(vv, c), facecolor="w", edgecolor="0.45", lw=0.4))
    for r in regs:
        if r in outlines or r in ("Coronal", "Sagittal"):
            continue
        c, vv = _svg_parse_(read(atlas, r))
        if "Ventricle" in r:                       # CSF: always light grey
            fc = "0.85"
        elif r in data:
            fc = CMAP(norm(data[r]))
        else:
            fc = "0.6" if grey_missing else "w"
        ax.add_patch(patches.PathPatch(Path(vv, c), facecolor=fc, edgecolor="w", lw=0.4))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--id", required=True)
    ap.add_argument("--dk", required=True)
    ap.add_argument("--aseg", required=True)
    ap.add_argument("--overlay", required=True, help="PNG from step 2")
    ap.add_argument("--tracer", default="[11C]PiB")
    ap.add_argument("--dataset", default="")
    ap.add_argument("--reference", default="whole cerebellum")
    ap.add_argument("--ctx-suvr", type=float, help="Global cortical SUVR")
    ap.add_argument("--centiloid", type=float)
    ap.add_argument("--vmin", type=float, default=1.0)
    ap.add_argument("--vmax", type=float, default=3.0)
    ap.add_argument("--out", default="informe.pdf")
    _branding.add_argument(ap)
    a = ap.parse_args()
    logo = _branding.resolve(a.logo)

    norm = matplotlib.colors.Normalize(a.vmin, a.vmax)
    dk = json.load(open(a.dk))
    aseg = json.load(open(a.aseg))
    ov = mpimg.imread(a.overlay)

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": FS, "pdf.fonttype": 42})
    W = 174
    left_w = 104                                   # column of maps (a, b)
    tab_x = left_w + 15                            # column of the table (d)
    head = _branding.head_mm(logo)
    ha = left_w * 0.62
    hb = left_w * 0.40
    hc = W * ov.shape[0] / ov.shape[1]
    gap = 5
    H = head + ha + gap + hb + gap + hc + 2
    fig = plt.figure(figsize=(W / 25.4, H / 25.4))

    def axes(x, y, w, h):
        return fig.add_axes([x / W, 1 - (y + h) / H, w / W, h / H])

    def text(x, y, s, **kw):
        fig.text(x / W, 1 - y / H, s, va="top", **kw)

    # --- header
    hd = axes(0, 0, W, head - 3)
    hd.add_patch(patches.Rectangle((0, 0), 1, 1, fc="0.93", ec="none", transform=hd.transAxes))
    hd.axis("off")
    _branding.draw(axes, W, head, logo)
    text(2, 1.5, f"PET report — {a.id}", fontsize=FS + 2, fontweight="bold")
    info = f"{a.tracer}" + (f"  ·  {a.dataset}" if a.dataset else "") + f"  ·  SUVR reference: {a.reference}"
    text(2, 7, info, fontsize=FS)
    summ = []
    if a.ctx_suvr is not None:
        summ.append(f"Cortical SUVR  {a.ctx_suvr:.2f}")
    if a.centiloid is not None:
        summ.append(f"Centiloid  {a.centiloid:.1f}")
    text(W - 2 - _branding.reserved_mm(logo), 4.2, "      ".join(summ),
         fontsize=FS + 1, fontweight="bold", ha="right")

    # --- a: cortex
    y = head
    axa = axes(0, y + 3, left_w, ha - 3)
    draw_atlas(axa, "dk", ["lateral_left", "medial_left", "lateral_right", "medial_right"], dk, norm)
    for i, (k, _, (dx, dy)) in enumerate(CORTICAL, 1):
        for hemi, sx in (("left", 1), ("right", -1)):      # on the right hemisphere the offset is mirrored
            x0, y0 = label_point(read("dk", f"{k}_{hemi}"))
            numbox(axa, x0 + sx * dx, y0 + dy, i)
    text(0, y, "a", fontsize=FS + 1, fontweight="bold")
    text(4, y + 0.2, "Cortical regions (Desikan–Killiany)")
    text(0.5, y + 3 + (ha - 3) * 0.25, "R", color="0.35")
    text(0.5, y + 3 + (ha - 3) * 0.72, "L", color="0.35")

    # --- b: subcortical, brain stem and cerebellum
    y = head + ha + gap
    axb = axes(0, y + 3, left_w * 0.92, hb - 3)
    sub = dict(aseg)
    draw_atlas(axb, "aseg", ["Coronal", "Sagittal"], sub, norm, grey_missing=False)
    n0 = len(CORTICAL)
    for j, (k, _, bil) in enumerate(SUBCORT, n0 + 1):
        x0, y0 = label_point(read("aseg", f"{SUB_SIDE.get(k, 'Left')}-{k}" if bil else k))
        if k in SUB_LEADER:
            dx, dy = SUB_LEADER[k]
            axb.annotate("", xy=(x0, y0), xytext=(x0 + dx, y0 + dy),
                         arrowprops=dict(arrowstyle="-", lw=0.5, color="k"))
            x0, y0 = x0 + dx, y0 + dy
        numbox(axb, x0, y0, j)
    text(0, y, "b", fontsize=FS + 1, fontweight="bold")
    text(4, y + 0.2, "Subcortical structures, brain stem and cerebellum")

    # common colour bar (a, b)
    cax = axes(left_w + 1.5, head + 8, 1.8, ha + gap + hb - 14)
    cb = fig.colorbar(matplotlib.cm.ScalarMappable(norm, CMAP), cax=cax)
    cb.ax.tick_params(labelsize=FS - 1, width=0.5, length=2)
    cb.outline.set_linewidth(0.5)
    cax.set_title("SUVR", fontsize=FS - 1, pad=8)

    # --- d: table
    y = head
    text(tab_x - 4, y, "d", fontsize=FS + 1, fontweight="bold")
    text(tab_x, y + 0.2, "Regional SUVR")
    row = 4.6
    yy = y + 6
    cols = (tab_x + 4.5, tab_x + 41, tab_x + 51)
    text(cols[1], yy, "L", ha="right", color="0.3"); text(cols[2], yy, "R", ha="right", color="0.3")
    yy += row
    fig.add_artist(plt.Line2D([tab_x / W, (W - 1) / W], [1 - (yy - 1) / H] * 2, lw=0.5, color="0.5"))

    def fmt(v):
        return "—" if v is None else f"{v:.2f}"

    rows = [(k, n, dk.get(f"{k}_left"), dk.get(f"{k}_right")) for k, n, _ in CORTICAL]
    rows += [(k, n, aseg.get(f"Left-{k}") if b else aseg.get(k),
              aseg.get(f"Right-{k}") if b else None) for k, n, b in SUBCORT]
    for i, (_, name, l, r) in enumerate(rows, 1):
        if i == n0 + 1:
            fig.add_artist(plt.Line2D([tab_x / W, (W - 1) / W], [1 - (yy - 1.2) / H] * 2, lw=0.4, color="0.75"))
        fig.text((tab_x + 1.5) / W, 1 - (yy + 1.4) / H, str(i), fontsize=FS - 1, ha="center", va="center",
                 bbox=dict(boxstyle="square,pad=0.18", fc="w", ec="k", lw=0.5))
        name = name if len(name) <= 22 else name[:21] + "."
        text(cols[0], yy, name, fontsize=FS - 1)
        text(cols[1], yy, fmt(l), fontsize=FS - 1, ha="right")
        text(cols[2], yy, fmt(r), fontsize=FS - 1, ha="right")
        yy += row
    text(tab_x, yy + 1, "Brain stem and cerebellum: whole structure.", fontsize=FS - 2, color="0.35")

    # --- c: PET on MRI
    y = head + ha + gap + hb + gap
    text(0, y - 4, "c", fontsize=FS + 1, fontweight="bold")
    text(4, y - 3.8, "PET on MRI (voxel-wise SUVR)")
    axc = axes(0, y, W, hc)
    axc.imshow(ov); axc.axis("off")

    fig.savefig(a.out, dpi=600 if a.out.lower().endswith((".png", ".tif", ".tiff")) else None, facecolor="w")
    print(f"Saved {a.out}  ({W} x {H:.0f} mm)")


if __name__ == "__main__":
    main()
