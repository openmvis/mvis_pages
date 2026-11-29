"""Figure for /why/image-edge/: where each solve puts a fisheye lens along its own axis, by board coverage.

  python site/scripts/export_why_image_edge.py      # writes site/public/media/why/image-edge.svg

One dot per recording of one 360° camera, each lens solved alone with the IMU (kb4, intrinsics free). "Centre + edge"
are the 12 published recordings, re-solved from the public bags; "near the axis" are 10 earlier recordings of the same
unit that are not published. Values: mm from the IMU along the lens's own axis.
"""
from pathlib import Path

import _lib

OUT = _lib.REPO / "site/public/media/why/image-edge.svg"
GROUPS = [("Front lens", "near the axis only", "#2a78d6", [10.37, 10.37, 9.76, 9.55, 9.54]),
          ("Front lens", "centre + edge", "#2a78d6", [11.48, 11.58, 11.46, 11.50, 11.75, 11.92]),
          ("Back lens", "near the axis only", "#eb6834", [16.42, 16.36, 16.06, 15.41, 16.92]),
          ("Back lens", "centre + edge", "#eb6834", [18.90, 19.05, 18.85, 18.89, 19.12, 18.69])]


def svg(groups=GROUPS) -> str:
    W, H, L, R, T, B = 760, 340, 62, 14, 16, 64
    lo, hi = 9.0, 20.0
    x = lambda i: L + (i + 0.5) * (W - L - R) / len(groups)
    y = lambda v: T + (hi - v) / (hi - lo) * (H - T - B)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="system-ui,sans-serif" font-size="13">',
           '<title>Lens position along its own axis, by board coverage</title>']
    for t in range(10, 21, 2):
        out.append(f'<line x1="{L}" x2="{W - R}" y1="{y(t):.1f}" y2="{y(t):.1f}" stroke="#888" stroke-opacity="0.3"/>'
                   f'<text x="{L - 8}" y="{y(t) + 4:.1f}" text-anchor="end" fill="#888">{t}</text>')
    mid = (T + H - B) / 2
    out.append(f'<text x="16" y="{mid:.0f}" transform="rotate(-90 16 {mid:.0f})" text-anchor="middle" fill="#888">'
               'mm from the IMU along the lens axis</text>')
    for i, (lens, cover, color, vals) in enumerate(groups):
        cx, mean = x(i), sum(vals) / len(vals)
        for j, v in enumerate(vals):
            out.append(f'<circle cx="{cx + (j - (len(vals) - 1) / 2) * 9:.1f}" cy="{y(v):.1f}" r="5" fill="{color}" '
                       f'fill-opacity="{0.45 if cover.startswith("near") else 1}"><title>{lens}, {cover}: {v:.2f} mm</title></circle>')
        out.append(f'<line x1="{cx - 34:.1f}" x2="{cx + 34:.1f}" y1="{y(mean):.1f}" y2="{y(mean):.1f}" stroke="#888" stroke-width="2"/>'
                   f'<text x="{cx + 40:.1f}" y="{y(mean) + 4:.1f}" fill="#888">{mean:.1f}</text>'
                   f'<text x="{cx:.1f}" y="{H - B + 22}" text-anchor="middle" fill="#888" font-weight="600">{lens}</text>'
                   f'<text x="{cx:.1f}" y="{H - B + 40}" text-anchor="middle" fill="#888">{cover}</text>')
    return "".join(out) + "</svg>\n"


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(svg())
    print("wrote", OUT)
