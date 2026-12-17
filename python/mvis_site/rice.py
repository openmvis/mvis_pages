"""RICE ray frames (Atlas, arXiv:2612.12474, Sec. 3.2 and App. A.3) and textbook lens formulas, over plain arrays.

MVIS is never imported here: the export passes its rays and projections in. Camera frame: x right, y down, z forward.
Pixel (0, 0) is the centre of the first pixel, as in MVIS (its corners come from cv2.cornerSubPix).
"""
from __future__ import annotations

import math

import numpy as np

PATCH = 16
ATLAS_HW = (720, 1280)   # largest image size the paper lists
TURN_DEG = 30.0          # our limit: the x axis turns more than this to a 4-neighbour
NEAR_PX = 32.0           # our limit: a patch counts as board-checked with a detected corner this close (2 patches)
NO_RAY, UNSEEN, TURN, SEEN = range(4)   # patch classes; SEEN = board-checked and the x axis is steady


def atlas_scale(size) -> float:
    """Shrink factor (never above 1) that fits a w x h image into the paper's largest size."""
    return min(1.0, ATLAS_HW[0] / size[1], ATLAS_HW[1] / size[0])


def patch_centres(size, scale: float = 1.0) -> np.ndarray:
    """(rows, cols, 2) patch centres in pixels of the ORIGINAL w x h image: resize by scale, then cut a centred crop
    whose sides are multiples of 16."""
    axes = []
    for n in size:
        new = round(n * scale)
        m = new // PATCH
        axes.append((np.arange(m) * PATCH + (new - m * PATCH) / 2 + PATCH / 2) * n / new - 0.5)
    return np.stack(np.meshgrid(*axes), -1)


def frames(d) -> np.ndarray:
    """(..., 3, 3) rotations [x y z] of rays d: z along the ray, x = e_y x z normalised, y = z x x. NaN without a ray
    and for a ray exactly along the image's down axis, where x has no direction."""
    with np.errstate(divide="ignore", invalid="ignore"):
        z = d / np.linalg.norm(d, axis=-1, keepdims=True)
        x = np.stack([z[..., 2], np.zeros(z.shape[:-1]), -z[..., 0]], -1)
        x = x / np.linalg.norm(x, axis=-1, keepdims=True)
    return np.stack([x, np.cross(z, x), z], -1)


def angle_deg(a, b) -> np.ndarray:
    """Angle between vectors; accurate for tiny angles, unlike acos of the dot product."""
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(a, b), axis=-1), (a * b).sum(-1)))


def off_axis_deg(d) -> np.ndarray:
    return np.degrees(np.arctan2(np.hypot(d[..., 0], d[..., 1]), d[..., 2]))


def pole_deg(d) -> np.ndarray:
    """Angle between unit rays and the nearer end of the image's vertical axis (+e_y or -e_y)."""
    return np.degrees(np.arctan2(np.hypot(d[..., 0], d[..., 2]), np.abs(d[..., 1])))


def x_turn_deg(R) -> np.ndarray:
    """Per patch of a (rows, cols, 3, 3) grid: the largest turn of the x axis to a 4-neighbour that has a frame."""
    x = R[..., 0]
    out = np.zeros(x.shape[:2])
    for a, b in (((slice(1, None), slice(None)), (slice(None, -1), slice(None))),
                 ((slice(None), slice(1, None)), (slice(None), slice(None, -1)))):
        t = np.nan_to_num(angle_deg(x[a], x[b]))
        out[a] = np.maximum(out[a], t)
        out[b] = np.maximum(out[b], t)
    return out


def checked(ray, limit_deg: float, near) -> np.ndarray:
    """Patches the board checked: a detected corner nearby, and no further off axis than the widest corner the solve used.
    The angle alone is not enough: it is one radius per camera, and many recordings reach it on one side only."""
    return near & (off_axis_deg(ray) <= limit_deg)


def classify(ray, turn, seen) -> np.ndarray:
    return np.where(np.isnan(ray[..., 0]), NO_RAY, np.where(turn > TURN_DEG, TURN, np.where(seen, SEEN, UNSEEN)))


def mask_runs(mask) -> list[int]:
    """Run lengths of a boolean array in row order, the first run being False (length 0 if it starts True)."""
    m = np.r_[False, np.ravel(mask)]
    cut = np.r_[0, np.flatnonzero(np.diff(m)) + 1, len(m)]
    n = np.diff(cut)
    return [int(n[0]) - 1, *map(int, n[1:])]


def mask_from_runs(n, shape) -> np.ndarray:
    return np.repeat(np.arange(len(n)) % 2 == 1, n).reshape(shape)


def runs(cls) -> list[list[int]]:
    """Row by row [class, count, class, count, ...]."""
    out = []
    for row in cls:
        cut = np.r_[0, np.flatnonzero(np.diff(row)) + 1, len(row)]
        out.append([int(v) for a, b in zip(cut[:-1], cut[1:]) for v in (row[a], b - a)])
    return out


def summary(ray, limit_deg: float, near=None) -> dict:
    """Counts and angles of one camera's patch grid (rows, cols, 3) of unit rays (NaN = no ray). near = the mask of
    patches with a board corner nearby; without it the board-checked counts are left out."""
    R = frames(ray)
    turn = x_turn_deg(R)
    has = ~np.isnan(ray[..., 0])
    inside = off_axis_deg(ray) <= limit_deg
    F = R[~np.isnan(R[..., 0, 0])]
    out = {
        "grid": [ray.shape[1], ray.shape[0]], "n": has.size,
        "ray": int(has.sum()), "inside": int(inside.sum()),
        "turn": int((turn > TURN_DEG).sum()), "turn_inside": int((inside & (turn > TURN_DEG)).sum()),
        "turn_inside_over": {str(t): int((inside & (turn > t)).sum()) for t in (15, 30, 60)},
        "no_frame": int(has.sum()) - len(F),
        "max_ray_deg": round(float(np.nanmax(off_axis_deg(ray))), 1),
        "pole_min_deg": round(float(np.nanmin(pole_deg(ray))), 2),
        "pole_min_inside_deg": round(float(pole_deg(ray[inside]).min()), 2),
        "max_turn_deg": round(float(turn.max()), 1), "max_turn_inside_deg": round(float(turn[inside].max()), 1),
        "ortho_err": float(f"{np.abs(np.swapaxes(F, -1, -2) @ F - np.eye(3)).max():.1e}"),
        "det_err": float(f"{np.abs(np.linalg.det(F) - 1).max():.1e}"),
    }
    if near is not None:
        seen = checked(ray, limit_deg, near)
        out |= {"seen": int(seen.sum()), "seen_pct": round(100 * float(seen.mean()), 1)}
    return out


def poses(R_wc, c, ray) -> np.ndarray:
    """(..., 4, 4) ray frame -> world, from the camera's pose (R_wc, centre c) and its unit rays."""
    T = np.zeros((*ray.shape[:-1], 4, 4))
    T[..., :3, :3] = R_wc @ frames(ray)
    T[..., :3, 3], T[..., 3, 3] = c, 1.0
    return T


def relative(A, B) -> np.ndarray:
    """M[i, j] = inv(A_i) B_j for (n, 4, 4) and (m, 4, 4) rigid transforms."""
    inv = np.zeros_like(A)
    inv[:, :3, :3] = np.swapaxes(A[:, :3, :3], 1, 2)
    inv[:, :3, 3] = -np.einsum("nji,nj->ni", A[:, :3, :3], A[:, :3, 3])
    inv[:, 3, 3] = 1.0
    return np.einsum("nab,mbc->nmac", inv, B)


# --- textbook lenses: unit rays (..., 3) -> pixels, NaN outside the formula's domain -------------------------------

def radial_fold(k) -> float:
    """Angle (rad) where r (1 + k1 r^2 + k2 r^4 + k3 r^6), r = tan(theta), stops rising; pi/2 if it never does."""
    k1, k2, k3 = (*k, 0.0, 0.0)[:3]
    s = np.roots([7 * k3, 5 * k2, 3 * k1, 1.0])
    s = s[(abs(s.imag) < 1e-12) & (s.real > 0)].real
    return math.atan(math.sqrt(s.min())) if len(s) else math.pi / 2


def brown(d, K, k1=0.0, k2=0.0, p1=0.0, p2=0.0, k3=0.0) -> np.ndarray:
    """Pinhole with Brown-Conrady distortion, OpenCV order and signs."""
    z = np.where(d[..., 2] > 0, d[..., 2], np.nan)
    x, y = d[..., 0] / z, d[..., 1] / z
    r2 = x * x + y * y
    s = 1 + r2 * (k1 + r2 * (k2 + r2 * k3))
    return np.stack([K[0] * (x * s + 2 * p1 * x * y + p2 * (r2 + 2 * x * x)) + K[2],
                     K[1] * (y * s + p1 * (r2 + 2 * y * y) + 2 * p2 * x * y) + K[3]], -1)


def radius_lens(d, K, radius) -> np.ndarray:
    """Any lens given by image radius / f = radius(theta)."""
    rho = np.hypot(d[..., 0], d[..., 1])
    s = radius(np.arctan2(rho, d[..., 2])) / np.where(rho > 0, rho, 1.0)
    return np.stack([K[0] * s * d[..., 0] + K[2], K[1] * s * d[..., 1] + K[3]], -1)


def kb(theta, k) -> np.ndarray:
    t2 = theta * theta
    return theta * (1 + t2 * (k[0] + t2 * (k[1] + t2 * (k[2] + t2 * k[3]))))


def cone(theta_deg, n_az: int = 24) -> np.ndarray:
    """(thetas, n_az, 3) unit rays on rings around the optical axis."""
    th = np.radians(theta_deg)[:, None]
    ph = np.broadcast_to((np.arange(n_az) + 0.5) * 2 * math.pi / n_az, (len(th), n_az))
    return np.stack([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th) * np.ones(n_az)], -1)


def holds(theta_deg, err, tol: float) -> tuple[float | None, float | None]:
    """(largest theta up to which every ring stays within tol, worst error up to there); NaN counts as a failure."""
    bad = ~(err <= tol).all(axis=1)
    n = int(np.argmax(bad)) if bad.any() else len(bad)
    return (None, None) if n == 0 else (float(theta_deg[n - 1]), float(f"{err[:n].max():.1e}"))


def fit_four(size, K, d5) -> dict:
    """What k1 k2 p1 p2 leave of a lens that also has a k3 (d5 = k1 k2 p1 p2 k3, fx = fy): linear least squares in pixel
    error over the rays of every 8th pixel."""
    uv = np.stack(np.meshgrid(*(np.arange(0.0, n, 8) for n in size)), -1).reshape(-1, 2)
    f, cx, cy = K[0], K[2], K[3]
    xy = (uv - [cx, cy]) / f
    k1, k2, p1, p2, k3 = d5
    for _ in range(20):                       # rays of the exact lens, by Newton on the projection
        ray = np.c_[xy, np.ones(len(xy))]
        res = brown(ray, K, k1, k2, p1, p2, k3) - uv
        J = np.stack([(brown(ray + e, K, k1, k2, p1, p2, k3) - brown(ray - e, K, k1, k2, p1, p2, k3)) / 2e-6
                      for e in np.eye(3)[:2] * 1e-6], -1)
        xy = xy - np.linalg.solve(J, res[..., None])[..., 0]
    x, y = xy.T
    r2 = x * x + y * y
    cols = [(x * r2, y * r2), (x * r2 ** 2, y * r2 ** 2), (2 * x * y, r2 + 2 * y * y), (r2 + 2 * x * x, 2 * x * y)]
    A, b = [np.concatenate(c) * f for c in cols], uv.T.ravel() - np.concatenate([f * x + cx, f * y + cy])
    A = np.stack(A, 1)
    e = (A @ np.linalg.lstsq(A, b, rcond=None)[0] - b).reshape(2, -1)
    e = np.hypot(*e)
    drop = np.hypot(*(brown(np.c_[xy, np.ones(len(xy))], K, k1, k2, p1, p2) - uv).T)
    return {"rms_px": round(float(np.sqrt((e ** 2).mean())), 4), "max_px": round(float(e.max()), 3),
            "dropped_max_px": round(float(drop.max()), 2)}
