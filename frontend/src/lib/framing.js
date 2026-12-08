/**
 * Pure perspective camera framing solver for highlighted 3D points.
 */

const DEG_TO_RAD = Math.PI / 180;

function toVec3(point) {
  if (Array.isArray(point)) {
    return { x: Number(point[0]) || 0, y: Number(point[1]) || 0, z: Number(point[2]) || 0 };
  }
  return { x: Number(point?.x) || 0, y: Number(point?.y) || 0, z: Number(point?.z) || 0 };
}

function sub(a, b) {
  return { x: a.x - b.x, y: a.y - b.y, z: a.z - b.z };
}

function dot(a, b) {
  return a.x * b.x + a.y * b.y + a.z * b.z;
}

function cross(a, b) {
  return {
    x: a.y * b.z - a.z * b.y,
    y: a.z * b.x - a.x * b.z,
    z: a.x * b.y - a.y * b.x,
  };
}

function normalize(v, fallback = { x: 0, y: 0, z: -1 }) {
  const len = Math.hypot(v.x, v.y, v.z);
  if (len <= 1e-8) return { ...fallback };
  return { x: v.x / len, y: v.y / len, z: v.z / len };
}

function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value));
}

function deriveCameraBasis(camera) {
  const pos = toVec3(camera?.position || [0, 0, 5]);
  const hasTarget = camera?.target !== undefined && camera?.target !== null;
  const target = toVec3(hasTarget ? camera.target : [0, 0, 0]);

  const el = camera?.matrixWorld?.elements;
  if (el && el.length === 16) {
    const right = normalize({ x: el[0], y: el[1], z: el[2] }, { x: 1, y: 0, z: 0 });
    const up = normalize({ x: el[4], y: el[5], z: el[6] }, { x: 0, y: 1, z: 0 });
    const forward = normalize({ x: -el[8], y: -el[9], z: -el[10] }, { x: 0, y: 0, z: -1 });
    return { right, up, forward };
  }

  const forward = camera?.forward
    ? normalize(toVec3(camera.forward))
    : normalize(sub(target, pos));
  const worldUp = Math.abs(forward.y) > 0.98 ? { x: 0, y: 0, z: 1 } : { x: 0, y: 1, z: 0 };
  const right = camera?.right
    ? normalize(toVec3(camera.right), { x: 1, y: 0, z: 0 })
    : normalize(cross(forward, worldUp), { x: 1, y: 0, z: 0 });
  const up = camera?.up
    ? normalize(toVec3(camera.up), { x: 0, y: 1, z: 0 })
    : normalize(cross(right, forward), { x: 0, y: 1, z: 0 });
  return { right, up, forward };
}

function computeFreeNdcBox(viewport, panelWidthPx) {
  const vw = Math.max(1, Number(viewport?.width) || 1280);
  const vh = Math.max(1, Number(viewport?.height) || 800);
  const panelW = Math.max(0, Number(panelWidthPx) || 0);
  const isMobile = vw <= 768 && panelW === 0;

  let freeLeftPx = 0;
  let freeRightPx = Math.max(20, vw - panelW);
  let freeTopPx = 0;
  let freeBottomPx = vh;
  let padRatioX = 0.12;
  let padRatioY = 0.12;

  if (isMobile) {
    freeBottomPx = vh * 0.38;
    // Keep at least 12% of the 38% strip and enforce >= 6% viewport top/bottom margin around its center (19%).
    padRatioY = Math.max(0.12, (0.06 * vh) / Math.max(1, freeBottomPx));
  }

  const freeW = Math.max(1, freeRightPx - freeLeftPx);
  const freeH = Math.max(1, freeBottomPx - freeTopPx);
  const innerLeft = freeLeftPx + freeW * padRatioX;
  const innerRight = freeRightPx - freeW * padRatioX;
  const innerTop = freeTopPx + freeH * padRatioY;
  const innerBottom = freeBottomPx - freeH * padRatioY;

  const nx0 = (innerLeft / vw) * 2 - 1;
  const nx1 = (innerRight / vw) * 2 - 1;
  const ny1 = 1 - (innerTop / vh) * 2;
  const ny0 = 1 - (innerBottom / vh) * 2;

  return {
    cx: (nx0 + nx1) * 0.5,
    cy: (ny0 + ny1) * 0.5,
    hx: Math.max(0.05, (nx1 - nx0) * 0.5),
    hy: Math.max(0.05, (ny1 - ny0) * 0.5),
  };
}

/**
 * Compute camera OrbitControls target and distance so `points3d` frame cleanly
 * inside the unoccluded free viewport region.
 */
export function computeFraming(points3d, camera, viewport, { panelWidthPx = 0 } = {}) {
  const minDist = Number(camera?.minDistance ?? viewport?.minDistance ?? 1.0);
  const maxDist = Number(camera?.maxDistance ?? viewport?.maxDistance ?? 9.0);
  const minClamp = minDist * 1.4;
  const maxClamp = maxDist * 0.8;

  const pts = (points3d || []).map(toVec3);
  if (pts.length === 0) {
    return {
      target: { x: 0, y: 0, z: 0 },
      distance: clamp(4.0, minClamp, maxClamp),
    };
  }

  const vw = Math.max(1, Number(viewport?.width) || 1280);
  const vh = Math.max(1, Number(viewport?.height) || 800);
  const aspect = vw / vh;
  const fovDeg = Number(camera?.fov || 55);
  const tanY = Math.tan(fovDeg * 0.5 * DEG_TO_RAD);
  const tanX = tanY * aspect;

  const { right, up, forward } = deriveCameraBasis(camera);
  const box = computeFreeNdcBox(viewport, panelWidthPx);

  // Use the world bounding-box midpoint as initial center before NDC refinement.
  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  let minZ = Infinity;
  let maxZ = -Infinity;
  for (const p of pts) {
    if (p.x < minX) minX = p.x;
    if (p.x > maxX) maxX = p.x;
    if (p.y < minY) minY = p.y;
    if (p.y > maxY) maxY = p.y;
    if (p.z < minZ) minZ = p.z;
    if (p.z > maxZ) maxZ = p.z;
  }
  const center3d = {
    x: (minX + maxX) * 0.5,
    y: (minY + maxY) * 0.5,
    z: (minZ + maxZ) * 0.5,
  };

  const locals = pts.map((p) => {
    const rel = sub(p, center3d);
    return {
      u: dot(rel, right),
      v: dot(rel, up),
      depthOffset: -dot(rel, forward),
    };
  });

  // Solve minimum distance so every point sits within the padded NDC box under perspective.
  let requiredDist = minClamp;
  for (const l of locals) {
    const reqX =
      l.depthOffset +
      Math.abs(l.u + box.cx * l.depthOffset * tanX) / Math.max(1e-4, box.hx * tanX);
    const reqY =
      l.depthOffset +
      Math.abs(l.v + box.cy * l.depthOffset * tanY) / Math.max(1e-4, box.hy * tanY);
    requiredDist = Math.max(requiredDist, reqX, reqY, l.depthOffset + 0.25);
  }
  const distance = clamp(requiredDist, minClamp, maxClamp);

  // Refine target in the view plane so the projected NDC bounding box centers cleanly at (cx, cy).
  let shiftU = box.cx * distance * tanX;
  let shiftV = box.cy * distance * tanY;
  for (let pass = 0; pass < 3; pass += 1) {
    let minNdcX = Infinity;
    let maxNdcX = -Infinity;
    let minNdcY = Infinity;
    let maxNdcY = -Infinity;
    for (const l of locals) {
      const depth = Math.max(0.05, distance - l.depthOffset);
      const nx = (l.u + shiftU) / (depth * tanX);
      const ny = (l.v + shiftV) / (depth * tanY);
      if (nx < minNdcX) minNdcX = nx;
      if (nx > maxNdcX) maxNdcX = nx;
      if (ny < minNdcY) minNdcY = ny;
      if (ny > maxNdcY) maxNdcY = ny;
    }
    const errX = (minNdcX + maxNdcX) * 0.5 - box.cx;
    const errY = (minNdcY + maxNdcY) * 0.5 - box.cy;
    shiftU -= errX * distance * tanX;
    shiftV -= errY * distance * tanY;
  }

  return {
    target: {
      x: center3d.x - right.x * shiftU - up.x * shiftV,
      y: center3d.y - right.y * shiftU - up.y * shiftV,
      z: center3d.z - right.z * shiftU - up.z * shiftV,
    },
    distance,
  };
}
