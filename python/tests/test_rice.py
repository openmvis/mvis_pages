"""RICE frames against a fixture worked out by hand from the paper's formulas, and the committed page data."""
import json
import math

import numpy as np
import pytest
import yaml

from mvis_site import DATA, rice
from mvis_site.geometry import exp_so3, rotvec

SITE = DATA.parents[1] / "site"
K = [200.0, 200.0, 127.5, 127.5]


def pinhole_rays(size=(256, 256)):
    uv = rice.patch_centres(size)
    d = np.concatenate([(uv - K[2:]) / K[:2], np.ones((*uv.shape[:2], 1))], -1)
    return uv, d / np.linalg.norm(d, axis=-1, keepdims=True)


def test_patch_centres_crop_and_resize():
    uv = rice.patch_centres([256, 256])
    assert uv.shape == (16, 16, 2) and uv[0, 1].tolist() == [23.5, 7.5]
    assert rice.patch_centres([720, 540])[0, 0].tolist() == [7.5, 13.5]        # 540 = 33 * 16 + 12: 6 rows cut on top
    half = rice.patch_centres([1440, 1440], 0.5)
    assert half.shape == (45, 45, 2) and half[0, 0].tolist() == [15.5, 15.5]   # a patch now covers 32 source pixels
    assert rice.atlas_scale([1920, 1200]) == 0.6 and rice.atlas_scale([544, 640]) == 1.0


def test_frames_and_relative_pose_match_the_fixture():
    uv, d = pinhole_rays()
    R = rice.frames(d)
    for (row, col), w in (((0, 0), (0.463468932, -0.530113524, 0.128373462)),
                          ((8, 8), (-0.039941456, 0.039973370, 0.000798510)),
                          ((15, 3), (-0.508762666, -0.337886020, -0.088788159))):
        assert np.allclose(rotvec(R[row, col]), w, atol=1e-8)
    A = rice.poses(np.eye(3), np.zeros(3), d[0, :1])
    B = rice.poses(exp_so3([0.1, -0.4, 0.05]), [0.5, -0.1, 0.2], d[15, 3:4])
    M = rice.relative(A, B)[0, 0]
    assert np.allclose(M[:3, 3], [0.531645614, -0.128151116, -0.030499714], atol=1e-8)
    assert abs(np.array([1, -2, 0.5, 3]) @ M @ [0.5, 1, -1.5, 2] - 8.511004879631013) < 1e-10
    G = np.eye(4)
    G[:3, :3], G[:3, 3] = exp_so3([0.7, -0.3, 1.1]), [4, -5, 6]
    assert np.abs(rice.relative(G @ A, G @ B)[0, 0] - M).max() < 1e-14
    assert np.abs(rice.relative(A, G @ B)[0, 0] - M).max() > 0.1


def test_frame_is_undefined_on_the_down_axis_and_flips_across_it():
    R = rice.frames(np.array([[0, 1, 0], [0, 1, 1e-3], [0, 1, -1e-3], [np.nan] * 3], float))
    assert np.isnan(R[0]).any() and np.isnan(R[3]).all()
    assert np.allclose(R[1][:, 0], [1, 0, 0]) and np.allclose(R[2][:, 0], [-1, 0, 0])
    assert abs(rice.pole_deg(np.array([math.sin(0.1), -math.cos(0.1), 0])) - math.degrees(0.1)) < 1e-12


def test_summary_counts_every_patch_once():
    """An ideal 193 degree lens whose circle fills 512 x 512: few patches near the two poles turn fast."""
    uv = rice.patch_centres([512, 512]) - 255.5
    r = np.hypot(*np.moveaxis(uv, -1, 0))
    th = r / (256 / math.radians(96.5))
    d = np.stack([np.sin(th) * uv[..., 0] / r, np.sin(th) * uv[..., 1] / r, np.cos(th)], -1)
    d[r > 256] = np.nan
    near = uv[..., 0] < 0            # the board was only ever seen on the left
    s = rice.summary(d, 90.0, near)
    seen = rice.checked(d, 90.0, near)
    cls = rice.classify(d, rice.x_turn_deg(rice.frames(d)), seen)
    n = np.bincount(cls.ravel(), minlength=4)
    assert s["n"] == 1024 == n.sum() and s["ray"] == 812 == n[1:].sum() and s["turn"] == 28 == n[rice.TURN]
    assert 0 < s["turn_inside"] == s["turn_inside_over"]["30"] < 28 and s["no_frame"] == 0
    assert 2 * s["seen"] == s["inside"] and s["seen_pct"] == round(100 * s["seen"] / 1024, 1)
    assert "seen" not in rice.summary(d, 90.0)
    assert s["max_turn_deg"] == pytest.approx(114, abs=0.5)
    back = np.array([np.repeat(row[::2], row[1::2]) for row in rice.runs(cls)])
    assert (back == cls).all()


def test_mask_runs_round_trip():
    for m in ([[1, 1, 0], [0, 1, 0]], [[0, 0, 0], [0, 0, 0]], [[0, 1, 1], [1, 1, 1]]):
        m = np.array(m, bool)
        assert (rice.mask_from_runs(rice.mask_runs(m), m.shape) == m).all()
    assert rice.mask_runs([True, True, False]) == [0, 2, 1]


def test_lens_formulas():
    d = rice.cone([10.0, 40.0])
    assert np.allclose(rice.off_axis_deg(d), [[10] * 24, [40] * 24])
    r = lambda uv: np.hypot(uv[..., 0] - K[2], uv[..., 1] - K[3])[:, 0] / 200
    t = np.radians([10, 40])
    assert np.allclose(r(rice.brown(d, K)), np.tan(t))
    assert np.allclose(r(rice.brown(d, K, -0.25)), np.tan(t) * (1 - 0.25 * np.tan(t) ** 2))
    assert np.allclose(r(rice.radius_lens(d, K, lambda a: rice.kb(a, [0.1, 0, 0, 0]))), t + 0.1 * t ** 3)
    assert np.allclose(rice.radius_lens(np.array([0.0, 0, 1]), K, lambda a: a), K[2:])
    assert np.isnan(rice.brown(np.array([0.0, 0.1, -1]), K)).all()
    # x = 0.1, y = 0.2, only p1: x + 2 p1 x y, y + p1 (r2 + 2 y2)
    assert np.allclose(rice.brown(np.array([0.1, 0.2, 1]), K, p1=0.01), np.array([0.1004, 0.2013]) * 200 + 127.5)
    assert math.tan(rice.radial_fold([-0.25])) == pytest.approx(1 / math.sqrt(0.75))
    assert rice.radial_fold([0.1, 0.0]) == math.pi / 2


def test_holds_stops_at_the_first_bad_ring():
    e = np.array([[0.0, 1e-9], [2e-9, 0], [np.nan, 0], [0, 0]])
    assert rice.holds([1, 2, 3, 4], e, 1e-6) == (2.0, 2e-9)
    assert rice.holds([1, 2], e[:2], 1e-6) == (2.0, 2e-9)
    assert rice.holds([3], e[2:3], 1e-6) == (None, None)


def test_fit_four_is_exact_without_k3_only():
    Kc = [500.0, 500.0, 319.5, 239.5]
    assert rice.fit_four([640, 480], Kc, [-0.3, 0.1, 1e-3, -2e-3, 0.0])["max_px"] < 1e-9
    e = rice.fit_four([640, 480], Kc, [-0.3, 0.1, 0, 0, -0.02])
    assert 0 < e["rms_px"] < e["max_px"] < e["dropped_max_px"]


# --- the committed files ---

@pytest.fixture(scope="module")
def cameras():
    return yaml.safe_load((DATA / "atlas_rice_cameras.yaml").read_text(encoding="utf-8"))["devices"]


@pytest.fixture(scope="module")
def page():
    return json.loads((SITE / "src/data/atlas/rice.json").read_text(encoding="utf-8"))


def test_calibrations_are_the_ones_on_the_linked_pages(cameras):
    """K, d, and the pose against camera 0; the page's r, p are camera -> IMU (rad, mm)."""
    for dev in cameras:
        kind = "examples" if "/examples/" in dev["page"] else "sensors"
        rigs = json.loads((SITE / f"src/data/{kind}/{dev['slug']}.json").read_text(encoding="utf-8"))["rigs"]
        close = lambda c, p: np.allclose(p["intr"][:len(c["K"] + c["d"])], c["K"] + c["d"], atol=6e-6)
        rig = next(r["cams"] for r in rigs if all(map(close, dev["cams"], r["cams"])))
        R0 = exp_so3(rig[0]["r"])
        for c, p in zip(dev["cams"], rig, strict=True):
            R = exp_so3(p["r"]).T
            assert np.linalg.norm(rotvec(R @ R0 @ exp_so3(c["r"]).T)) < 1e-4, (dev["slug"], c["id"])
            assert np.allclose(R @ np.subtract(rig[0]["p"], p["p"]), c["t"], atol=0.02), (dev["slug"], c["id"])


def test_page_data_is_in_step_and_adds_up(cameras, page):
    assert [(d["slug"], c["id"], c["size"], c["th"]) for d in cameras for c in d["cams"]] == \
           [(d["slug"], c["id"], c["size"], c["board_deg"]) for d in page["devices"] for c in d["cams"]]
    near = json.loads((DATA / "atlas_rice_corners.json").read_text(encoding="utf-8"))
    for dev in page["devices"]:
        for c, runs in zip(dev["cams"], near[dev["slug"]], strict=True):
            cls = np.array([np.repeat(row[::2], row[1::2]) for row in c["classes"]])
            n = np.bincount(cls.ravel(), minlength=4)
            assert cls.shape == tuple(c["grid"][::-1]) and cls.size == c["n"]
            assert n[rice.TURN] == c["turn"] and n[1:].sum() == c["ray"] and c["seen"] - n[rice.SEEN] in range(c["turn"] + 1)
            assert not (cls == rice.SEEN)[~rice.mask_from_runs(runs, cls.shape)].any()
            assert c["ortho_err"] < 1e-14 and c["det_err"] < 1e-14 and c["round_trip_max_px"] < 1e-3
    assert page["cross_view"]["invariance"]["max_rotation_entry_change"] < 1e-13


def test_figure_rays_project_back_to_their_patch(cameras, page):
    """The committed rays through the plain formulas, so an edited number cannot pass unseen."""
    f = {"radtan": lambda d, c: rice.brown(d, c["K"], *c["d"]),
         "eucm": lambda d, c: np.array(c["K"][:2]) * d[..., :2] / (
             c["d"][0] * np.sqrt(c["d"][1] * (d[..., :2] ** 2).sum(-1) + d[..., 2] ** 2)
             + (1 - c["d"][0]) * d[..., 2])[..., None] + c["K"][2:]}
    f["kb4"] = f["equidistant"] = lambda d, c: rice.radius_lens(d, c["K"], lambda t: rice.kb(t, c["d"]))
    drawn = 0
    for dev, pub in zip(cameras, page["devices"]):
        for c, q in zip(dev["cams"], pub["cams"]):
            assert ("samples" in q) == bool(c.get("figure"))
            if "samples" in q:
                a = np.array(q["samples"])
                assert np.abs(f[c["model"]](a[:, 2:5], c) - a[:, :2]).max() < 0.5, (dev["slug"], c["id"])
                drawn += 1
    assert drawn == 10


def test_counts_follow_from_the_calibration(cameras, page):
    """Every number of the 15 fisheye cameras again, from the lens formula inverted on a fine table instead of by MVIS."""
    near = json.loads((DATA / "atlas_rice_corners.json").read_text(encoding="utf-8"))
    done = 0
    for dev, pub in zip(cameras, page["devices"]):
        for c, q, runs in zip(dev["cams"], pub["cams"], near[dev["slug"]]):
            if c["model"] == "radtan":
                continue
            t = np.linspace(0, math.pi / 2 if c["model"] == "equidistant" else math.pi, 400_001)[:-1]
            if c["model"] == "eucm":
                al, be = c["d"]
                w = al * np.sqrt(be * np.sin(t) ** 2 + np.cos(t) ** 2) + (1 - al) * np.cos(t)
                rad = np.where(w > 0, np.sin(t) / np.where(w > 0, w, 1), -1.0)
            else:
                rad = rice.kb(t, c["d"])
            end = int(np.argmax(np.diff(rad) <= 0)) or len(t) - 1      # the fold, or the end of the table
            m = (rice.patch_centres(c["size"]) - c["K"][2:]) / c["K"][:2]
            r = np.hypot(m[..., 0], m[..., 1])
            th = np.interp(r, rad[:end + 1], t[:end + 1], right=np.nan)
            ray = np.stack([np.sin(th) * m[..., 0] / r, np.sin(th) * m[..., 1] / r, np.cos(th)], -1)
            s = rice.summary(ray, c["th"], rice.mask_from_runs(runs, r.shape))
            for k in s.keys() - {"ortho_err", "det_err"}:
                assert s[k] == pytest.approx(q[k], abs=0.1 if "deg" in k else 0), (dev["slug"], c["id"], k)
            done += 1
    assert done == 15


def test_cross_view_pairs_follow_from_the_calibration(cameras, page):
    v = page["cross_view"]
    cams = next(d["cams"] for d in cameras if d["slug"] == v["device"])
    for p in v["pairs"]:
        A, B = (rice.poses(exp_so3(cams[i]["r"]).T, -exp_so3(cams[i]["r"]).T @ cams[i]["t"], np.array([[p[f"cam{i}"]["ray"]]]))[0]
                for i in (0, 1))
        M = rice.relative(A, B)[0, 0]
        assert np.allclose(rotvec(M[:3, :3]), p["log_R"], atol=2e-5) and np.allclose(M[:3, 3], p["t_mm"], atol=2e-3)
