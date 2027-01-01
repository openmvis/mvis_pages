// Illustrative timestamps in milliseconds, shared by the shutter, alignment and rig views.
export const height = 480;
export const readout = 16;
export const interval = 20;
export const frame = 40;
export const offset = 20;
export const start = frame + offset;

export const rowDelay = (row: number) => row * readout / height;
export const angle = (fraction: number) => 15 - 30 * fraction;

// Draw the reference camera's straight path in SVG units. Rotate the rigid
// baseline with the reference pose, so the second camera follows the first.
// `labels` turns the two camera labels back, about their own camera, so the text stays upright.
export const baseline = 56;
export function rigPose(fraction: number) {
  const x = 48 + 200 * fraction;
  const y = 154;
  const degrees = angle(fraction);
  const rad = degrees * Math.PI / 180;
  const x1 = x + baseline * Math.cos(rad);
  const y1 = y + baseline * Math.sin(rad);
  return {
    transform: `translate(${x} ${y}) rotate(${degrees})`,
    rays: `M${x} ${y}L170 54L${x1} ${y1}`,
    labels: [`rotate(${-degrees})`, `rotate(${-degrees} ${baseline} 0)`],
  };
}
