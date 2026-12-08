import test from 'node:test';
import assert from 'node:assert/strict';

import { computeFraming } from '../src/lib/framing.js';

function projectPoints(points, target, distance, viewport, fov = 55) {
  const aspect = viewport.width / viewport.height;
  const tanY = Math.tan(((fov * 0.5) * Math.PI) / 180);
  const tanX = tanY * aspect;
  return points.map(([x, y, z]) => {
    const depth = distance - z;
    const ndcX = (x - target.x) / (depth * tanX);
    const ndcY = (y - target.y) / (depth * tanY);
    return {
      sx: (ndcX * 0.5 + 0.5) * viewport.width,
      sy: (-ndcY * 0.5 + 0.5) * viewport.height,
    };
  });
}

test('centers point set in free desktop region left of panel with 12% padding', () => {
  const pts = [
    [-0.4, -0.3, 0],
    [0.4, 0.3, 0],
  ];
  const camera = { position: [0, 0, 5], target: [0, 0, 0], fov: 55, minDistance: 1.0, maxDistance: 9.0 };
  const viewport = { width: 1280, height: 800 };
  const panelWidthPx = 440;

  const { target, distance } = computeFraming(pts, camera, viewport, { panelWidthPx });
  const projected = projectPoints(pts, target, distance, viewport);
  const xs = projected.map((p) => p.sx);
  const ys = projected.map((p) => p.sy);
  const freeW = 1280 - panelWidthPx;
  const midX = (Math.min(...xs) + Math.max(...xs)) * 0.5;
  const midY = (Math.min(...ys) + Math.max(...ys)) * 0.5;

  assert.ok(Math.abs(midX - freeW * 0.5) < 1.0, `Expected center X ~${freeW * 0.5}, got ${midX}`);
  assert.ok(Math.abs(midY - 400) < 1.0, `Expected center Y ~400, got ${midY}`);
  assert.ok(Math.min(...xs) >= freeW * 0.12 - 1e-3);
  assert.ok(Math.max(...xs) <= freeW * 0.88 + 1e-3);
  assert.ok(Math.min(...ys) >= 800 * 0.12 - 1e-3);
  assert.ok(Math.max(...ys) <= 800 * 0.88 + 1e-3);
});

test('centers points inside top 38% free region on mobile viewport when panelWidthPx is 0', () => {
  const pts = [
    [-0.2, -0.2, 0.1],
    [0.2, 0.2, -0.1],
  ];
  const camera = { position: [0, 0, 5], target: [0, 0, 0], fov: 55, minDistance: 1.0, maxDistance: 9.0 };
  const viewport = { width: 360, height: 740 };

  const { target, distance } = computeFraming(pts, camera, viewport, { panelWidthPx: 0 });
  const projected = projectPoints(pts, target, distance, viewport);
  const ys = projected.map((p) => p.sy);
  const midY = (Math.min(...ys) + Math.max(...ys)) * 0.5;

  assert.ok(Math.abs(midY - viewport.height * 0.19) < 1.5, `Expected mobile midY ~140.6, got ${midY}`);
  assert.ok(Math.min(...ys) >= viewport.height * 0.06 - 1e-3);
  assert.ok(Math.max(...ys) <= viewport.height * 0.36 + 1e-3);
});

test('respects distance clamp [minDistance*1.4, maxDistance*0.8]', () => {
  const camera = { position: [0, 0, 5], target: [0, 0, 0], fov: 55, minDistance: 1.0, maxDistance: 9.0 };
  const viewport = { width: 1280, height: 800 };

  const closeRes = computeFraming([[0, 0, 0], [0.001, 0.001, 0]], camera, viewport, { panelWidthPx: 440 });
  assert.equal(closeRes.distance, 1.4);

  const farRes = computeFraming([[-12, -12, 0], [12, 12, 0]], camera, viewport, { panelWidthPx: 440 });
  assert.equal(farRes.distance, 7.2);
});

test('handles a single point and panelWidthPx 0 on desktop', () => {
  const camera = { position: [0, 0, 5], target: [0, 0, 0], fov: 55, minDistance: 1.0, maxDistance: 9.0 };
  const viewport = { width: 1280, height: 800 };

  const { target, distance } = computeFraming([[1.2, -0.4, 0.3]], camera, viewport, { panelWidthPx: 0 });
  assert.equal(distance, 1.4);
  assert.ok(Math.abs(target.x - 1.2) < 1e-6);
  assert.ok(Math.abs(target.y - (-0.4)) < 1e-6);
  assert.ok(Math.abs(target.z - 0.3) < 1e-6);
});
