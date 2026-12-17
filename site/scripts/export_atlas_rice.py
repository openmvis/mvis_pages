"""Data of /concepts/atlas-rice/: MVIS lenses against textbook formulas, and RICE ray frames of real cameras.

  PYTHONPATH=<openmvis checkout>/src PYTHONNOUSERSITE=1 python site/scripts/export_atlas_rice.py   # in an MVIS environment

Reads python/data/atlas_rice_cameras.yaml and atlas_rice_corners.json (per camera: which patches have a detected board
corner nearby), writes site/src/data/atlas/rice.json. After a new calibration, first rebuild the corner file from the
run folders, with one --views <slug>=<run>/cam_imu_views.json per device. All lens math is MVIS's own; the frames
and the textbook formulas are in mvis_site/rice.py. Nothing here runs Atlas: its code and weights are not released.
"""
import argparse
import base64
import json
import math

import numpy as np
import yaml

import _lib
from mvis_site import DATA, lint, rice
from mvis_site.geometry import exp_so3, rotvec

import mvis
from mvis.analysis.views.geometry import ray as newton_ray
from mvis.calibration.factors import custom_projections as cp
from mvis.camera.batch import bearings_many
from mvis.camera.camera_model import build_camera_model
from mvis.camera.kb_domain import kb_valid_domain

OUT = _lib.REPO / "site/src/data/atlas/rice.json"
CORNERS = DATA / "atlas_rice_corners.json"
KERNEL = {"eucm": cp.unproject_eucm, "ucm": cp.unproject_ucm, "double_sphere": cp.unproject_double_sphere}
PX_TOL = 1e-3   # bearings_many's own round-trip rule
NAN3 = np.full(3, np.nan)


def project(cam, d):
    out = np.full((*d.shape[:-1], 2), np.nan)
    for i in np.ndindex(d.shape[:-1]):
        if not np.isnan(d[i][0]):
            out[i] = cam.project(d[i])
    return out


def rays(cam, uv):
    """(unit rays, share from bearings_many). bearings_many covers kb4 past 90 degrees, every other model only in front
    of the camera. What it leaves: the sphere models' closed-form inverse (valid past 90 degrees), and for radtan MVIS's
    Newton inverse of its projection. Every added ray must project back to its pixel."""
    d = bearings_many(cam, uv)
    model, cal = cam.distortion_model_name(), cam.cal_vec
    first = ~np.isnan(d[..., 0])
    fill = KERNEL.get(model) or (model == "radtan" and (lambda p, v: newton_ray("radtan", v, p, tol_px=1e-9)))
    if fill:
        for i in zip(*np.nonzero(~first)):
            if np.isfinite(uv[i]).all() and (r := fill(uv[i], cal)) is not None and np.isfinite(r).all():
                r = r / np.linalg.norm(r)
                d[i] = r if np.abs(cam.project(r) - uv[i]).max() <= PX_TOL else NAN3
    if model == "radtan":   # past the polynomial's fold a pixel has two rays and neither is the lens's
        d[rice.off_axis_deg(d) >= math.degrees(rice.radial_fold(cal[4:6]))] = np.nan
    return d, first


# --- 1. lens table --------------------------------------------------------------------------------------------------

K = [500.0, 500.0, 320.0, 240.0]
K2 = [1000.0, 1000.0, 320.0, 240.0]
BROWN = [-0.31501213, 0.08470226, -0.00025599, -0.0002737]        # VI-Rig cam0
KB = [0.00475522, -0.00353241, 0.00136654, -0.00060584]           # TUM-VI cam0
r2d = math.degrees
# id, MVIS model, MVIS vector, textbook formula, its domain (half angle, deg)
LENSES = [
    ("pinhole", "radtan", [*K, 0, 0, 0, 0], lambda d: rice.brown(d, K), 90),
    ("radial_k1", "radtan", [*K, -0.25, 0, 0, 0], lambda d: rice.brown(d, K, -0.25), r2d(rice.radial_fold([-0.25]))),
    ("pincushion", "radtan", [*K, 0.25, 0, 0, 0], lambda d: rice.brown(d, K, 0.25), 90),
    ("brown_conrady", "radtan", [*K, *BROWN], lambda d: rice.brown(d, K, *BROWN), r2d(rice.radial_fold(BROWN[:2]))),
    ("equidistant_kb4", "kb4", [*K, 0, 0, 0, 0], lambda d: rice.radius_lens(d, K, lambda t: t), 180),
    ("kb4", "kb4", [*K, *KB], lambda d: rice.radius_lens(d, K, lambda t: rice.kb(t, KB)), None),
    ("stereographic_ucm", "ucm", [*K, 0.5], lambda d: rice.radius_lens(d, K, lambda t: 2 * np.tan(t / 2)), 180),
    ("equisolid", "double_sphere", [*K2, 1, 1], lambda d: rice.radius_lens(d, K, lambda t: 2 * np.sin(t / 2)), 180),
]


def lens_row(name, model, cal, textbook, domain):
    cam = build_camera_model(model, np.array(cal, float))
    domain = domain or math.degrees(kb_valid_domain(cal)["max_theta_rad"])
    th = np.arange(0.25, domain, 0.25)
    d = rice.cone(th)
    uv = textbook(d)
    e_px = np.linalg.norm(project(cam, d) - uv, axis=-1)
    got, _ = rays(cam, uv)
    e_ang = rice.angle_deg(got, d)
    px_to, px_err = rice.holds(th, e_px, 1e-5)
    ray_to, ray_err = rice.holds(th, e_ang, 1e-3)
    return {"id": name, "model": model, "params": [round(float(v), 8) for v in cal], "domain_half_deg": round(domain, 2),
           "project_half_deg": px_to, "project_err_px": px_err, "ray_half_deg": ray_to, "ray_err_deg": ray_err}


def not_covered():
    d5, size, f = [-0.30, 0.10, 0.0, 0.0, -0.02], [640, 480], 500.0
    Kc = [f, f, 319.5, 239.5]
    return {"k3": {"size": size, "K": Kc, "k1_k2_p1_p2_k3": d5,
                   "fit_k1_k2_p1_p2": rice.fit_four(size, Kc, d5)}}


# --- 2. devices -----------------------------------------------------------------------------------------------------

def corner_masks(devs, views: dict) -> dict:
    """{slug: [run lengths of the near-a-corner mask, one list per camera]}, from all board corners MVIS detected."""
    from scipy.spatial import cKDTree
    out = {}
    for dev in devs:
        cams = json.loads(open(views[dev["slug"]], encoding="utf-8").read())["scene"]["cams"]
        out[dev["slug"]] = []
        for c in dev["cams"]:
            b64 = cams[c["id"]]["uvb"]
            px = np.frombuffer(base64.b64decode(b64 + "=" * (-len(b64) % 4)), "<i2").reshape(-1, 2).astype(float)
            dist, _ = cKDTree(px).query(rice.patch_centres(c["size"]))
            out[dev["slug"]].append(rice.mask_runs(dist <= rice.NEAR_PX))
    return out


def samples(uv, ray, cls, n=12):
    """[u, v, ray x, y, z, class] of the patches the figure draws: about n across, plus every third sharp-turn patch."""
    s = max(1, round(max(cls.shape) / n))
    pick = np.zeros(cls.shape, bool)
    pick[s // 2::s, s // 2::s] = True
    extra = np.argwhere((cls == rice.TURN) & ~pick)[::3]
    pick[tuple(extra.T)] = True
    pick &= cls != rice.NO_RAY
    return {"step": s, "samples": [[*(round(float(x), 1) for x in p), *(round(float(x), 4) for x in d), int(k)]
                                   for p, d, k in zip(uv[pick], ray[pick], cls[pick])]}


def pole_patch(ray, turn, reach_deg=8.0):
    """Every patch near the end of the vertical axis it comes closest to: [angle to the image's right, angle forward
    (deg), turn of its x axis to a neighbour (deg)]."""
    i = np.unravel_index(np.nanargmin(rice.pole_deg(ray)), turn.shape)
    sel = (rice.pole_deg(ray) <= reach_deg) & (np.sign(ray[..., 1]) == np.sign(ray[i][1]))
    return {"end": "bottom" if ray[i][1] > 0 else "top",
            "patches": [[round(math.degrees(x), 2), round(math.degrees(z), 2), round(float(t))]
                        for (x, _, z), t in zip(ray[sel], turn[sel])]}


def camera(c, near_runs):
    cam = build_camera_model(c["model"], np.array(c["K"] + c["d"], float))
    uv = rice.patch_centres(c["size"])
    ray, first = rays(cam, uv)
    back = np.linalg.norm(project(cam, ray) - uv, axis=-1)
    near = rice.mask_from_runs(near_runs, uv.shape[:2])
    s = rice.summary(ray, c["th"], near)
    turn = rice.x_turn_deg(rice.frames(ray))
    cls = rice.classify(ray, turn, rice.checked(ray, c["th"], near))
    out = {"id": c["id"], "model": c["model"], "size": c["size"], "board_deg": c["th"], **s,
           "bearings_many": int(first.sum()), "round_trip_max_px": float(f"{np.nanmax(back):.1e}"), "classes": rice.runs(cls)}
    scale = rice.atlas_scale(c["size"])
    if scale < 1:
        a = rice.summary(rays(cam, rice.patch_centres(c["size"], scale))[0], c["th"])
        out["atlas_size"] = {"scale": round(scale, 4), **{k: a[k] for k in (
            "grid", "n", "ray", "inside", "turn", "turn_inside", "max_turn_inside_deg", "pole_min_inside_deg")}}
    if c.get("figure"):
        out |= samples(uv, ray, cls)
        if s["turn_inside"]:
            out["pole"] = pole_patch(ray, turn)
    return out, uv, ray, cls


# --- 3. cross view --------------------------------------------------------------------------------------------------

def cross_view(dev, done):
    """World = camera 0. Each example pairs a camera 0 patch with the camera 1 patch whose ray is closest in direction."""
    R_wc = [exp_so3(c["r"]).T for c in dev["cams"]]
    centre = [-R @ np.array(c["t"], float) / 1000 for R, c in zip(R_wc, dev["cams"])]
    sel = [cls == rice.SEEN for _, _, _, cls in done]
    T = [rice.poses(R, t, ray[s]) for R, t, (_, _, ray, _), s in zip(R_wc, centre, done, sel)]
    uv = [u[s] for (_, u, _, _), s in zip(done, sel)]
    idx = [np.argwhere(s) for s in sel]
    pairs = []
    for name, target in (("centre", (372, 281)), ("top left", (120, 120)), ("bottom right", (600, 440))):
        i = int(np.argmin(np.linalg.norm(uv[0] - target, axis=1)))
        j = int(np.argmax(T[1][:, :3, 2] @ T[0][i, :3, 2]))
        M = rice.relative(T[0][i:i + 1], T[1][j:j + 1])[0, 0]
        side = lambda k, n: {"patch_row_col": idx[k][n].tolist(), "px": uv[k][n].tolist(),
                             "ray": np.round(R_wc[k].T @ T[k][n, :3, 2], 6).tolist(),
                             "log_R_c": np.round(rotvec(R_wc[k].T @ T[k][n, :3, :3]), 5).tolist()}
        pairs.append({"name": name, "cam0": side(0, i), "cam1": side(1, j),
                      "log_R": np.round(rotvec(M[:3, :3]), 5).tolist(), "t_mm": np.round(M[:3, 3] * 1000, 3).tolist()})
    rng = np.random.default_rng(0)
    A, B = T[0], T[1]
    M, err, ray_change = rice.relative(A, B), np.zeros(2), 0.0
    n_motions = 20
    for _ in range(n_motions):
        G = np.eye(4)
        axis = rng.normal(size=3)
        G[:3, :3] = exp_so3(axis / np.linalg.norm(axis) * rng.uniform(0, math.pi))
        G[:3, 3] = rng.uniform(-10, 10, 3)
        D = np.abs(rice.relative(G @ A, G @ B) - M)
        err = np.maximum(err, [D[..., :3, :3].max(), D[..., :3, 3].max()])
        ray_change = max(ray_change, float(np.abs((G @ A)[:, :3, 2] - A[:, :3, 2]).max()))
        only_b = float(np.abs(rice.relative(A, G @ B) - M)[..., :3, :3].max())
    return {"device": dev["slug"], "cams": [0, 1], "pairs": pairs,
            "invariance": {"patch_pairs": len(A) * len(B), "motions": n_motions, "translation_range_m": 10,
                           "max_rotation_entry_change": float(f"{err[0]:.1e}"), "max_translation_change_m": float(f"{err[1]:.1e}"),
                           "max_world_ray_change": round(ray_change, 2), "rotation_entry_change_if_only_cam1_moves": round(only_b, 2)}}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--views", action="append", default=[], metavar="SLUG=FILE", help="rebuild the corner file")
    views = dict(v.split("=", 1) for v in ap.parse_args().views)
    devs = yaml.safe_load((DATA / "atlas_rice_cameras.yaml").read_text(encoding="utf-8"))["devices"]
    if views:
        CORNERS.write_text(json.dumps(corner_masks(devs, views), separators=(",", ":")) + "\n", encoding="utf-8")
    near = json.loads(CORNERS.read_text(encoding="utf-8"))
    out = {"mvis": mvis.__version__, "patch_px": rice.PATCH, "turn_limit_deg": rice.TURN_DEG, "near_px": rice.NEAR_PX,
           "classes": ["no ray", "ray, no board corner nearby", "ray, x axis turns over the limit", "ray, board corner nearby"],
           "lenses": [lens_row(*row) for row in LENSES], "not_covered": not_covered(), "devices": []}
    for dev in devs:
        done = [camera(c, n) for c, n in zip(dev["cams"], near[dev["slug"]])]
        out["devices"].append({k: dev[k] for k in ("slug", "label", "run", "page") if k in dev} | {"cams": [d[0] for d in done]})
        if dev["slug"] == "virig-4imus-3cams":
            out["cross_view"] = cross_view(dev, done)
    text = json.dumps(out, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
    if bad := lint.public_problems(lint.process_strings(text)) + lint.refusals(text):
        raise SystemExit("\n".join(bad))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(_lib.REPO)} ({len(text) / 1000:.0f} kB)")


if __name__ == "__main__":
    main()
