// Shared maths and SVG helpers for the camera-model figures (model-figs/*.astro).
// The projections are ports of the MVIS kernels, in normalised units (fx = fy = 1, cx = cy = 0), with the same sign
// conventions and the same "no pixel" rules (null where MVIS returns None / NaN):
//   pinhole + radtan  src/mvis/camera/pinhole_radtan.py (GTSAM Cal3DS2)
//   equidistant       src/mvis/camera/pinhole_equidistant.py (GTSAM Cal3Fisheye)
//   fov               src/mvis/camera/fov_model.py
//   kb4, fold         src/mvis/calibration/factors/custom_projections.py project_kb, _kb_fold
//   eucm              project_eucm
//   double sphere     project_double_sphere
//   omni-radtan       project_omni_radtan
// scripts/model-figs.test.mjs checks them against values MVIS itself wrote (scripts/fixtures/model-figs-ref.json).
// Plain erasable TypeScript, no imports, so node --test can load this file directly.
//
// The detailed figures on /concepts/camera-model/ each use ModelFigure.astro with two 320 x 260 SVG panels:
//   (a) side view, x right = off the axis, z up = the optical axis. The four fisheye figures use one scale, SIDE_U px
//       per unit of the unit sphere, with the centre O at x = SIDE_OX; the image plane is drawn at z = 1 (double
//       sphere: its own plane z = 1 - xi, tangent to sphere 2) and the pixel placed with hitOnPlane(). Shared marks:
//       '90°' at the right end of the 90° line above it, 'optical axis' top left of the axis, 'image plane' at the
//       left end above the plane, upright 'O' left below the centre, the moved-back centre C as an accent dot with an
//       italic 'C' to its right, the shift as a gray dimension line left of the axis with its label below the sphere.
//       Every panel (a) follows two example rays, RAY_NEAR_DEG = 45° and RAY_WIDE_DEG = 100° off the axis, one style per
//       ray in the side views: the scene part (3D point to O, with a gray arrowhead) in gray, the model's own steps in the
//       accent, 45° solid and 100° dashed. Each 3D point is labelled '3D point, 45°' / '3D point, 100°' and each pixel
//       an accent dot tagged '45°' / '100°' just above the plane. The 45° point sits beyond the image plane (a scene
//       point beyond the virtual plane is normal); its gray ray crosses the plane line, the accent dot is the pixel.
//   (b) RadiusPlot.astro: unitRadius() (radius over the focal length at the axis, so every curve starts with slope
//       1), the dashed tan θ reference, the thin θ line (equidistant ideal r = fθ), the 90° marker, 'r / f' and '90°'
//       above the frame, and a full-height light band: the nominal field of view of the 195° lens (to LENS_EDGE_DEG)
//       or, for pinhole + radtan, the field to the image corner.
// The four fisheye fits overlay within a few px up to 95° (tested), so their panels (b) look nearly the same by
// design: on this lens the models agree where the board was and differ in how they get there and past the data.
// Peaks past the 110° plot: kb4 folds at 121.3°, omni-radtan peaks at 123.8°, double sphere 126.1°, EUCM 126.8°.
// MVIS has no fold test for EUCM and double sphere (any w > 0 projects), unlike Basalt.

export type Vec3 = readonly [number, number, number];
export type Pt = readonly [number, number];

export type ModelName = 'pinhole_radtan' | 'equidistant' | 'kb4' | 'eucm' | 'double_sphere' | 'omni_radtan' | 'fov';
export type Radtan = { k1: number; k2: number; p1: number; p2: number };
export type Kb = { k1: number; k2: number; k3: number; k4: number };
export type Eucm = { alpha: number; beta: number };
export type Ds = { xi: number; alpha: number };
export type Omni = { xi: number } & Radtan;
export type Fov = { omega: number };
export type Params = Radtan | Kb | Eucm | Ds | Omni | Fov;

export const DEG = Math.PI / 180;

// ---------------------------------------------------------------------------------------------------------------
// Representative parameters. KB4, EUCM, DS and OMNI use fits of one lens: TUM-VI cam1 (195° Lensagon
// BF2M2020S23, 1024 px images), MVIS fisheye-model refresh 2026-12-25, case TUMVI_cam1_c0 (openmvis-internal
// results/fisheye_model_comparison/refresh_20261225/scores/TUMVI_cam1_c0.json, "new" rows). Median error of all four
// 0.103–0.109 px on the held-out recordings, so the four curves describe the same lens. fx is per model: the
// models put the focal length in different places (see slope0()).
// radtan: EuRoC MAV cam0 published calibration (about 90° horizontal field of view), the usual normal-lens example.
// ---------------------------------------------------------------------------------------------------------------
export const RADTAN: Radtan = { k1: -0.28340811, k2: 0.07395907, p1: 0.00019359, p2: 1.76187114e-5 };
export const FOV: Fov = { omega: 1.4 }; // illustrative, not a calibration
export const KB4: Kb = { k1: 0.005157208369243967, k2: -0.002569042351842715, k3: 0.00013625566186870584, k4: -0.00024717734003479303 };
export const KB4_FX = 382.14546831228216;
export const EUCM: Eucm = { alpha: 0.628819726181914, beta: 1.045555345592091 };
export const DS: Ds = { xi: -0.177549645105014, alpha: 0.5922113434926436 };
export const DS_FX = 314.4056402443016;
export const OMNI: Omni = {
  xi: 1.7959970729618637, k1: -0.058955787823669566, k2: 0.1788327392819031,
  p1: 0.0002924042285515432, p2: 0.0009541404480000795,
};
export const OMNI_FX = 1068.588556410237;

/** TUM-VI cam1: a 195° lens, so its nominal field of view reaches 97.5° off the axis. */
export const LENS_FOV_DEG = 195;
export const LENS_EDGE_DEG = LENS_FOV_DEG / 2;
/** The two example rays every panel (a) follows, in degrees off the optical axis. */
export const RAY_NEAR_DEG = 45;
export const RAY_WIDE_DEG = 100;
/** Panel (a) of the four fisheye figures: SVG px per unit of the unit sphere, and x of the centre O. */
export const SIDE_U = 70;
export const SIDE_OX = 100;

export const PARAMS: Record<ModelName, Params> = {
  fov: FOV,
  pinhole_radtan: RADTAN, equidistant: KB4, kb4: KB4, eucm: EUCM, double_sphere: DS, omni_radtan: OMNI,
};

// ---------------------------------------------------------------------------------------------------------------
// Projections: camera-frame point -> normalised image point [mx, my], or null where MVIS has no pixel.
// ---------------------------------------------------------------------------------------------------------------

function radtan(x: number, y: number, k: Radtan): Pt {
  const r2 = x * x + y * y;
  const radial = 1 + k.k1 * r2 + k.k2 * r2 * r2;
  return [x * radial + 2 * k.p1 * x * y + k.p2 * (r2 + 2 * x * x), y * radial + k.p1 * (r2 + 2 * y * y) + 2 * k.p2 * x * y];
}

/** Pinhole + radtan: valid for Z > 0 only. */
export function projectPinholeRadtan(P: Vec3, k: Radtan): Pt | null {
  const [X, Y, Z] = P;
  if (!(Z > 0)) return null;
  return radtan(X / Z, Y / Z, k);
}

/** Devernay–Faugeras FOV, in normalised coordinates. Use the scale limit on the optical axis. No pixel for
 *  Z <= 1e-8, as in MVIS project_fov. */
export function projectFov([X, Y, Z]: Vec3, { omega }: Fov): Pt | null {
  if (!(Z > 1e-8)) return null;
  const x = X / Z, y = Y / Z, r = Math.hypot(x, y);
  if (omega === 0) return [x, y];
  const t = 2 * Math.tan(omega / 2);
  const scale = r === 0 ? t / omega : Math.atan(t * r) / (omega * r);
  return [x * scale, y * scale];
}

function kbP(theta: number, k: Kb): { p: number; dp: number } {
  const t2 = theta * theta, t4 = t2 * t2, t6 = t4 * t2, t8 = t4 * t4;
  return {
    p: 1 + k.k1 * t2 + k.k2 * t4 + k.k3 * t6 + k.k4 * t8,
    dp: 1 + 3 * k.k1 * t2 + 5 * k.k2 * t4 + 7 * k.k3 * t6 + 9 * k.k4 * t8,
  };
}

/** theta_d(theta) of Kannala–Brandt: theta (1 + k1 theta^2 + ... + k4 theta^8). */
export function kbThetaD(theta: number, k: Kb): number {
  return theta * kbP(theta, k).p;
}

const foldCache = new Map<string, number>();
/** First fold of theta_d (d theta_d / d theta = 0) in (0, pi), else pi. MVIS _kb_fold takes the exact polynomial
 *  roots; here a scan in u = theta^2 plus bisection gives the same root to ~1e-13 rad. */
export function kbFold(k: Kb): number {
  const key = `${k.k1},${k.k2},${k.k3},${k.k4}`;
  const hit = foldCache.get(key);
  if (hit !== undefined) return hit;
  let fold = Math.PI;
  if (k.k1 || k.k2 || k.k3 || k.k4) {
    const d = (u: number) => 1 + 3 * k.k1 * u + 5 * k.k2 * u * u + 7 * k.k3 * u ** 3 + 9 * k.k4 * u ** 4;
    const uMax = Math.PI * Math.PI, n = 20000;
    let a = 0;
    for (let i = 1; i <= n; i++) {
      const b = (uMax * i) / n;
      if (d(b) <= 0) {
        let lo = a, hi = b;
        for (let j = 0; j < 100; j++) { const m = 0.5 * (lo + hi); if (d(m) > 0) lo = m; else hi = m; }
        fold = Math.sqrt(0.5 * (lo + hi));
        break;
      }
      a = b;
    }
  }
  foldCache.set(key, fold);
  return fold;
}

/** kb4: theta from atan2, so it works past 90°; null at theta = pi and from the first fold on. */
export function projectKb4(P: Vec3, k: Kb): Pt | null {
  const [X, Y, Z] = P;
  const rho2 = X * X + Y * Y, r2 = rho2 + Z * Z;
  if (r2 < 1e-20) return null;
  const rho = Math.sqrt(rho2);
  const theta = Math.atan2(rho, Z);
  if (theta >= Math.PI || theta >= kbFold(k)) return null;
  const { p, dp } = kbP(theta, k);
  if (dp <= 0) return null;
  const a = Z > 0 && rho < 1e-9 * Math.sqrt(r2) ? (1 - rho2 / (3 * Z * Z)) / Z : theta / rho;
  const s = a * p;
  return [s * X, s * Y];
}

/** equidistant (GTSAM Cal3Fisheye): divides by Z first, so valid for Z > 0 only (theta < 90°). No fold test on
 *  projection, as in MVIS; the fold only limits the inverse. */
export function projectEquidistant(P: Vec3, k: Kb): Pt | null {
  const [X, Y, Z] = P;
  if (!(Z > 0)) return null;
  const x = X / Z, y = Y / Z, r = Math.hypot(x, y);
  const t = Math.atan(r);
  const s = (r > 1e-8 ? t / r : 1) * kbP(t, k).p;
  return [s * x, s * y];
}

/** EUCM: d = sqrt(beta (X^2 + Y^2) + Z^2), w = alpha d + (1 - alpha) Z; valid while w > 0 (MVIS has no fold test). */
export function projectEucm(P: Vec3, e: Eucm): Pt | null {
  const [X, Y, Z] = P;
  const d = Math.sqrt(e.beta * (X * X + Y * Y) + Z * Z);
  if (d < 1e-10) return null;
  const w = e.alpha * d + (1 - e.alpha) * Z;
  if (w <= 1e-10) return null;
  return [X / w, Y / w];
}

/** Double sphere: d1 = |P|, zs = xi d1 + Z, d2 = |(X, Y, zs)|, w = alpha d2 + (1 - alpha) zs; valid while w > 0. */
export function projectDoubleSphere(P: Vec3, s: Ds): Pt | null {
  const [X, Y, Z] = P;
  const d1 = Math.hypot(X, Y, Z);
  if (d1 < 1e-10) return null;
  const zs = s.xi * d1 + Z;
  const d2 = Math.hypot(X, Y, zs);
  if (d2 < 1e-10) return null;
  const w = s.alpha * d2 + (1 - s.alpha) * zs;
  if (w <= 1e-10) return null;
  return [X / w, Y / w];
}

/** omni-radtan (Mei): x = X / (Z + xi |P|), then radtan; valid while Z + xi |P| > 0. */
export function projectOmniRadtan(P: Vec3, o: Omni): Pt | null {
  const [X, Y, Z] = P;
  const d = Math.hypot(X, Y, Z);
  if (d < 1e-10) return null;
  const den = Z + o.xi * d;
  if (den <= 1e-10) return null;
  return radtan(X / den, Y / den, o);
}

export function project(model: ModelName, P: Vec3, params: Params = PARAMS[model]): Pt | null {
  switch (model) {
    case 'pinhole_radtan': return projectPinholeRadtan(P, params as Radtan);
    case 'fov': return projectFov(P, params as Fov);
    case 'equidistant': return projectEquidistant(P, params as Kb);
    case 'kb4': return projectKb4(P, params as Kb);
    case 'eucm': return projectEucm(P, params as Eucm);
    case 'double_sphere': return projectDoubleSphere(P, params as Ds);
    case 'omni_radtan': return projectOmniRadtan(P, params as Omni);
  }
}

// ---------------------------------------------------------------------------------------------------------------
// Image radius against incidence angle theta (the angle of the ray off the optical axis).
// ---------------------------------------------------------------------------------------------------------------

/** Unit ray at incidence angle theta (rad) and azimuth phi (rad, 0 = along +X). */
export function rayAt(theta: number, phi = 0): Vec3 {
  return [Math.sin(theta) * Math.cos(phi), Math.sin(theta) * Math.sin(phi), Math.cos(theta)];
}

/** Normalised image radius |m| of the ray at theta (rad), or null where the model has no pixel. */
export function radius(model: ModelName, theta: number, params: Params = PARAMS[model], phi = 0): number | null {
  const m = project(model, rayAt(theta, phi), params);
  return m ? Math.hypot(m[0], m[1]) : null;
}

/** d|m| / d theta at the axis. Double sphere and omni-radtan have slope 1 / (1 + xi): those two keep
 *  part of the focal length in xi, which is why their fx differs (DS_FX / (1 + xi) and OMNI_FX / (1 + xi) are both
 *  about KB4_FX on the TUM-VI lens). */
export function slope0(model: ModelName, params: Params = PARAMS[model]): number {
  if (model === 'fov') {
    const { omega } = params as Fov;
    return omega === 0 ? 1 : 2 * Math.tan(omega / 2) / omega;
  }
  return model === 'double_sphere' || model === 'omni_radtan' ? 1 / (1 + (params as Ds).xi) : 1;
}

/** Image radius scaled to slope 1 at the axis, so every model and tan(theta) and theta start out the same.
 *  Times the model's fx * slope0 it is pixels from the centre. Use this for the radius plots. */
export function unitRadius(model: ModelName, theta: number, params: Params = PARAMS[model], phi = 0): number | null {
  const r = radius(model, theta, params, phi);
  return r === null ? null : r / slope0(model, params);
}

/** Where the image radius stops growing: the first theta (rad) in (0, maxTheta] after which a larger angle gives a
 *  smaller radius, so two rays would share one pixel. null when the radius grows all the way to maxTheta or the
 *  domain ends first. For kb4 this is kbFold(). MVIS checks it for kb4 and UCM only; for EUCM and double sphere
 *  it allows any w > 0, which runs past this point. */
export function radiusPeak(model: ModelName, params: Params = PARAMS[model], maxTheta = Math.PI - 1e-6): number | null {
  if (model === 'kb4' || model === 'equidistant') {
    const f = kbFold(params as Kb);
    return f < maxTheta ? f : null;
  }
  const n = 3600, h = maxTheta / n;
  let prev = 0;
  for (let i = 1; i <= n; i++) {
    const r = radius(model, i * h, params);
    if (r === null) return null;
    if (r <= prev) {
      let lo = (i - 2) * h, hi = i * h;           // golden-section on the bracket around the maximum
      const g = (Math.sqrt(5) - 1) / 2;
      for (let j = 0; j < 80; j++) {
        const a = hi - g * (hi - lo), b = lo + g * (hi - lo);
        if ((radius(model, a, params) ?? -1) < (radius(model, b, params) ?? -1)) lo = a; else hi = b;
      }
      return 0.5 * (lo + hi);
    }
    prev = r;
  }
  return null;
}

/** perspective reference: tan(theta), null at and past 90°. */
export function tanRadius(theta: number): number | null {
  return theta < Math.PI / 2 - 1e-9 ? Math.tan(theta) : null;
}

/** [thetaDeg, r | null] at every stepDeg from 0 to maxDeg, for curve(). */
export function sampleCurve(f: (theta: number) => number | null, maxDeg = 110, stepDeg = 0.5): Array<[number, number | null]> {
  const out: Array<[number, number | null]> = [];
  for (let d = 0; d <= maxDeg + 1e-9; d += stepDeg) out.push([d, f(d * DEG)]);
  return out;
}

// ---------------------------------------------------------------------------------------------------------------
// Side-view constructions (panel a). 2-D coordinates: x = distance off the axis (the radial direction of the ray),
// z = along the optical axis, origin at the first projection centre, unit sphere radius 1. Each returns the points
// to draw and the normalised radius m it implies; m equals radius() (tested), so a drawing built from these is right.
// ---------------------------------------------------------------------------------------------------------------

export type Construction = {
  /** unit-sphere (or ellipsoid) point(s) the ray passes through, in drawing order */
  surface: Pt[];
  /** the perspective centre the last step projects from */
  centre: Pt;
  /** z of the plane the construction lands on (the normalised plane, x there = m before any radtan) */
  planeZ: number;
  /** x where the construction meets that plane, before any radtan */
  hit: number;
  /** normalised radius m of the model (= hit, or radtan(hit) for omni-radtan, theta_d for kb4) */
  m: number | null;
};

/** Pinhole: centre at the origin, plane z = 1, hit tan(theta); null at and past 90°. radtan then rescales the hit. */
export function pinholeConstruction(theta: number, k: Radtan = RADTAN): Construction | null {
  if (!(Math.cos(theta) > 0)) return null;
  const hit = Math.tan(theta);
  const [mx, my] = radtan(hit, 0, k);
  return { surface: [], centre: [0, 0], planeZ: 1, hit, m: Math.hypot(mx, my) };
}

/** kb4: the ray meets the unit sphere at angle theta; the image radius is theta_d, the arc length theta bent by the
 *  polynomial (equidistant ideal: radius = arc length). No perspective step: centre is the origin, hit = theta_d. */
export function kbConstruction(theta: number, k: Kb = KB4): Construction {
  const td = kbThetaD(theta, k);
  return { surface: [[Math.sin(theta), Math.cos(theta)]], centre: [0, 0], planeZ: 1, hit: td, m: radius('kb4', theta, k) };
}

/** UCM / EUCM (alpha form): the ray meets the ellipsoid beta x^2 + z^2 = 1 (the unit sphere for beta = 1), then a
 *  perspective step from (0, -alpha / (1 - alpha)) onto the plane z = 1. */
export function eucmConstruction(theta: number, e: Eucm = EUCM): Construction {
  const s = Math.sin(theta), c = Math.cos(theta);
  const d = Math.sqrt(e.beta * s * s + c * c);
  const S: Pt = [s / d, c / d];
  const cz = -e.alpha / (1 - e.alpha);
  const hit = (S[0] * (1 - cz)) / (S[1] - cz);
  return { surface: [S], centre: [0, cz], planeZ: 1, hit, m: radius('eucm', theta, e) };
}

/** Double sphere: the ray meets sphere 1 (centre origin) at S1; S1 is seen from sphere 2's centre (0, -xi) and pushed
 *  onto sphere 2 at S2; then a perspective step from (0, -xi - alpha / (1 - alpha)) onto the plane z = 1 - xi. */
export function dsConstruction(theta: number, p: Ds = DS): Construction {
  const s = Math.sin(theta), c = Math.cos(theta);
  const S1: Pt = [s, c];
  const zs = c + p.xi, d2 = Math.hypot(s, zs);
  const S2: Pt = [s / d2, zs / d2 - p.xi];
  const cz = -p.xi - p.alpha / (1 - p.alpha);
  const planeZ = 1 - p.xi;
  const hit = (S2[0] * (planeZ - cz)) / (S2[1] - cz);
  return { surface: [S1, S2], centre: [0, cz], planeZ, hit, m: radius('double_sphere', theta, p) };
}

/** omni-radtan (Mei): the ray meets the unit sphere at S, a perspective step from (0, -xi) onto the plane at unit
 *  distance from that centre (z = 1 - xi) gives x = sin / (cos + xi); radtan then rescales it. */
export function omniConstruction(theta: number, o: Omni = OMNI): Construction {
  const s = Math.sin(theta), c = Math.cos(theta);
  const den = c + o.xi;
  const hit = den > 1e-10 ? s / den : NaN;
  return { surface: [[s, c]], centre: [0, -o.xi], planeZ: 1 - o.xi, hit, m: radius('omni_radtan', theta, o) };
}

/** Where the construction's last ray (centre through the surface point) crosses another plane z: a drawing may put
 *  the image plane anywhere along the axis, it only scales the picture (z = 1 for every model reads best). */
export function hitOnPlane(c: Construction, z: number): number {
  return (c.hit * (z - c.centre[1])) / (c.planeZ - c.centre[1]);
}

// ---------------------------------------------------------------------------------------------------------------
// SVG helpers. Components keep the markup; these only do numbers and path strings.
// ---------------------------------------------------------------------------------------------------------------

/** A coordinate or label for SVG: rounded to `digits`, no trailing zeros, no "-0". */
export function fmt(n: number, digits = 1): string {
  const v = Number(n.toFixed(digits));
  return Object.is(v, -0) ? '0' : String(v);
}

/** Linear map from [d0, d1] onto [r0, r1]. */
export function scale(d0: number, d1: number, r0: number, r1: number): (v: number) => number {
  const k = (r1 - r0) / (d1 - d0);
  return (v) => r0 + (v - d0) * k;
}

/** "x,y x,y ..." for <polyline points>. */
export function points(pts: readonly Pt[]): string {
  return pts.map(([x, y]) => `${fmt(x)},${fmt(y)}`).join(' ');
}

/** One path "M..L.." from points that may be null: a null or a point outside the clip box breaks the line, so a
 *  model's curve stops where its domain ends and tan(theta) stops at the top of the plot instead of shooting off. */
export function path(pts: ReadonlyArray<Pt | null>, clip?: { x0: number; y0: number; x1: number; y1: number }): string {
  let d = '', pen = false;
  for (const p of pts) {
    const ok = p && Number.isFinite(p[0]) && Number.isFinite(p[1])
      && (!clip || (p[0] >= clip.x0 - 0.5 && p[0] <= clip.x1 + 0.5 && p[1] >= clip.y0 - 0.5 && p[1] <= clip.y1 + 0.5));
    if (!ok) { pen = false; continue; }
    d += `${pen ? 'L' : 'M'}${fmt(p![0])},${fmt(p![1])}`;
    pen = true;
  }
  return d;
}

/** Arc on a circle of radius r (SVG units) around (cx, cy), from angle a0 to a1 (rad, measured from +z = up the
 *  page towards +x = right, the way theta is measured in the side view). */
export function arc(cx: number, cy: number, r: number, a0: number, a1: number): string {
  const p = (a: number) => `${fmt(cx + r * Math.sin(a))},${fmt(cy - r * Math.cos(a))}`;
  const large = Math.abs(a1 - a0) > Math.PI ? 1 : 0, sweep = a1 > a0 ? 1 : 0;
  return `M${p(a0)}A${fmt(r)},${fmt(r)} 0 ${large} ${sweep} ${p(a1)}`;
}

/** Radius plot frame: a theta axis 0..maxDeg and an r axis 0..rMax inside box (SVG units, y down). Returns the two
 *  maps, the tick lists and a curve() that turns sampleCurve() output into a clipped path. */
export function radiusFrame(box: { x: number; y: number; w: number; h: number }, maxDeg = 110, rMax = 2.5,
  xTicks = [0, 30, 60, 90], yStep = 0.5) {
  const sx = scale(0, maxDeg, box.x, box.x + box.w);
  const sy = scale(0, rMax, box.y + box.h, box.y);
  const yTicks: number[] = [];
  for (let v = 0; v <= rMax + 1e-9; v += yStep) yTicks.push(Number(v.toFixed(6)));
  const clip = { x0: box.x, y0: box.y, x1: box.x + box.w, y1: box.y + box.h };
  const curve = (samples: Array<[number, number | null]>) =>
    path(samples.map(([d, r]) => (r === null ? null : ([sx(d), sy(r)] as Pt))), clip);
  return { sx, sy, xTicks, yTicks, clip, curve };
}

/** The panel (b) frame every figure uses: theta 0..110°, r / f 0..2.5. */
export function plotFrame() {
  return radiusFrame({ x: 44, y: 16, w: 260, h: 200 }, 110, 2.5);
}

/** id for a <marker> or <clipPath>: prefixed by the model so figures on one page never share an id. */
export function svgId(model: ModelName, name: string): string {
  return `mf-${model.replace(/_/g, '-')}-${name}`;
}
