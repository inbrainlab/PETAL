"""PETAL logo on the report header.

The logo lives in docs/assets/ and is stamped by the report scripts themselves, so every report
comes out branded without anyone retouching the PDF afterwards. When the file is not there the
header keeps its original height and nothing is drawn, so the scripts still run in a checkout
without docs/.

The header band has to be tall enough to hold the logo at a size where its wordmark is legible,
so head_mm() returns a taller header when a logo will be drawn. Everything is in millimetres,
the unit the report scripts lay themselves out in.
"""
import os.path as op

# docs/assets/PETAL_logo.jpeg, reached from code/figures/
LOGO_DEFAULT = op.normpath(op.join(op.dirname(op.abspath(__file__)),
                                   "..", "..", "docs", "assets", "PETAL_logo.jpeg"))

HEAD_PLAIN = 15.0    # header height without a logo: the original layout
LOGO_MM    = 18.0    # logo side
MARGIN     = 1.5     # gap between the logo and the band edges


def resolve(logo):
    """Path of the logo to draw, or None. `logo` is the --logo value; "" disables it."""
    if logo == "":
        return None
    path = logo or LOGO_DEFAULT
    return path if op.isfile(path) else None


def head_mm(logo_path):
    """Header height: tall enough for the logo when there is one, unchanged otherwise."""
    return LOGO_MM + 2 * MARGIN + 3 if logo_path else HEAD_PLAIN


def reserved_mm(logo_path):
    """Width the logo takes on the right of the band, for callers that also write text there."""
    return LOGO_MM + 2 * MARGIN if logo_path else 0.0


def draw(axes, W, head, logo_path):
    """Draw the logo at the right of the band. `axes` is the report's own mm-based helper."""
    if not logo_path:
        return
    import matplotlib.image as mpimg
    ax = axes(W - MARGIN - LOGO_MM, (head - 3 - LOGO_MM) / 2, LOGO_MM, LOGO_MM)
    ax.imshow(mpimg.imread(logo_path))
    ax.axis("off")


def add_argument(ap):
    """Register --logo on a report script's parser."""
    ap.add_argument("--logo", default=None,
                    help="PNG/JPEG logo for the header (default: docs/assets/PETAL_logo.jpeg; "
                         "pass --logo '' to leave the header without one)")
