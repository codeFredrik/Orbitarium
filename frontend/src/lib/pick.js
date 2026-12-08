/**
 * Pure screen-space nearest-star picker over packed Float32 positions.
 * Performs zero per-point heap allocations.
 */
export function pickNearestScreen(
  screenX,
  screenY,
  positions,
  mvpMatrix,
  viewportWidth,
  viewportHeight,
  maxPx = 18,
) {
  if (!positions || !mvpMatrix || positions.length < 3 || mvpMatrix.length !== 16) {
    return -1;
  }

  const width = Math.max(1, Number(viewportWidth) || 1);
  const height = Math.max(1, Number(viewportHeight) || 1);
  const maxDistSq = maxPx * maxPx;

  const m0 = mvpMatrix[0];
  const m1 = mvpMatrix[1];
  const m2 = mvpMatrix[2];
  const m3 = mvpMatrix[3];
  const m4 = mvpMatrix[4];
  const m5 = mvpMatrix[5];
  const m6 = mvpMatrix[6];
  const m7 = mvpMatrix[7];
  const m8 = mvpMatrix[8];
  const m9 = mvpMatrix[9];
  const m10 = mvpMatrix[10];
  const m11 = mvpMatrix[11];
  const m12 = mvpMatrix[12];
  const m13 = mvpMatrix[13];
  const m14 = mvpMatrix[14];
  const m15 = mvpMatrix[15];

  const count = Math.floor(positions.length / 3);
  let bestIndex = -1;
  let bestDistSq = maxDistSq;

  for (let index = 0; index < count; index += 1) {
    const offset = index * 3;
    const px = positions[offset];
    const py = positions[offset + 1];
    const pz = positions[offset + 2];

    const cw = m3 * px + m7 * py + m11 * pz + m15;
    if (cw <= 0) continue;

    const invW = 1 / cw;
    const ndcZ = (m2 * px + m6 * py + m10 * pz + m14) * invW;
    if (ndcZ < -1 || ndcZ > 1) continue;

    const ndcX = (m0 * px + m4 * py + m8 * pz + m12) * invW;
    const ndcY = (m1 * px + m5 * py + m9 * pz + m13) * invW;

    const sx = (ndcX * 0.5 + 0.5) * width;
    const sy = (-ndcY * 0.5 + 0.5) * height;

    const dx = sx - screenX;
    const dy = sy - screenY;
    const distSq = dx * dx + dy * dy;

    if (distSq <= bestDistSq && (distSq < bestDistSq || bestIndex === -1)) {
      bestDistSq = distSq;
      bestIndex = index;
    }
  }

  return bestIndex;
}
