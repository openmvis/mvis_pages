"""Reference values for the camera-model figures: MVIS's own projections, written to fixtures/model-figs-ref.json.

model-figs.test.mjs rebuilds each ray as [d sin(theta) cos(phi), d sin(theta) sin(phi), d cos(theta)] and checks
src/components/model-figs/geometry.ts against this file. Needs the MVIS package, so run it where mvis imports (the
mvis conda env), not in the site build:

  conda run -n mvis python site/scripts/model_figs_ref.py
"""
import json
import math
from pathlib import Path

import numpy as np

from mvis.calibration.factors.custom_projections import _kb_fold
from mvis.camera.double_sphere import DoubleSphere
from mvis.camera.eucm import EUCM
from mvis.camera.fov_model import FOVModel
from mvis.camera.kb4 import KannalaBrandt4
from mvis.camera.omni_radtan import OmniRadtan
from mvis.camera.pinhole_equidistant import PinholeEquidistant
from mvis.camera.pinhole_radtan import PinholeRadtan

OUT = Path(__file__).resolve().parent / "fixtures" / "model-figs-ref.json"

# (model name in geometry.ts, class, param names, param sets). The first set of each is the figure's set
# (geometry.ts constants); the others push into folds and domain edges.
TUMVI_KB4 = [0.005157208369243967, -0.002569042351842715, 0.00013625566186870584, -0.00024717734003479303]
CASES = [
    ("pinhole_radtan", PinholeRadtan, ["k1", "k2", "p1", "p2"],
     [[-0.28340811, 0.07395907, 0.00019359, 1.76187114e-5], [0.1, -0.02, 0.003, -0.002]]),
    ("fov", FOVModel, ["omega"], [[1.4], [0.5]]),
    ("equidistant", PinholeEquidistant, ["k1", "k2", "k3", "k4"], [TUMVI_KB4, [-0.3, 0.0, 0.0, 0.0]]),
    ("kb4", KannalaBrandt4, ["k1", "k2", "k3", "k4"],
     [TUMVI_KB4, [-0.3, 0.0, 0.0, 0.0], [0.02, -0.01, 0.002, -0.0003], [0.0, 0.0, 0.0, 0.0]]),
    ("eucm", EUCM, ["alpha", "beta"], [[0.628819726181914, 1.045555345592091], [0.8, 1.5], [0.3, 0.7]]),
    ("double_sphere", DoubleSphere, ["xi", "alpha"],
     [[-0.177549645105014, 0.5922113434926436], [0.2, 0.7], [-0.4, 0.3]]),
    ("omni_radtan", OmniRadtan, ["xi", "k1", "k2", "p1", "p2"],
     [[1.7959970729618637, -0.058955787823669566, 0.1788327392819031, 0.0002924042285515432, 0.0009541404480000795],
      [0.8, -0.2, 0.05, 0.001, -0.001]]),
]


def rays():
    """[theta_deg, phi_rad, distance] across the whole sphere; the two azimuths sit at different distances, as the
    projections are scale-free."""
    thetas = [0.0, 1e-6, 0.01] + list(range(5, 180, 5)) + [89.999, 90.001, 179.9, 180.0]
    return [[th, phi, dist] for th in thetas for phi, dist in ((0.0, 1.0), (2.3, 3.7))]


def point(ray):
    th, phi, dist = ray
    t = math.radians(th)
    return np.array([dist * math.sin(t) * math.cos(phi), dist * math.sin(t) * math.sin(phi), dist * math.cos(t)])


def main():
    cases = []
    for name, cls, keys, sets in CASES:
        for vals in sets:
            cam = cls(1.0, 1.0, 0.0, 0.0, np.array(vals, float))
            ms = []
            for ray in rays():
                m = cam.project(point(ray))
                ms.append(None if not np.all(np.isfinite(m)) else [float(m[0]), float(m[1])])
            cases.append({"model": name, "params": dict(zip(keys, vals)), "m": ms})
    folds = [{"k": dict(zip(["k1", "k2", "k3", "k4"], ks)), "fold": float(_kb_fold(tuple(ks)))}
             for ks in [TUMVI_KB4, [-0.3, 0.0, 0.0, 0.0], [0.02, -0.01, 0.002, -0.0003], [0.0, 0.0, 0.0, 0.0]]]
    OUT.write_text(json.dumps({"source": "MVIS camera classes, fx = fy = 1, cx = cy = 0", "rays": rays(),
                               "cases": cases, "folds": folds}, separators=(",", ":")) + "\n")
    print(f"wrote {OUT} ({len(cases)} cases x {len(rays())} rays)")


if __name__ == "__main__":
    main()
