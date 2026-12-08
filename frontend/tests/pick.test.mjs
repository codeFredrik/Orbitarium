import test from 'node:test';
import assert from 'node:assert/strict';

import { pickNearestScreen } from '../src/lib/pick.js';

// Identity column-major matrix: ndc = (x, y, z), clip w = 1 unless row4 overrides.
const IDENTITY_MVP = new Float32Array([
  1, 0, 0, 0,
  0, 1, 0, 0,
  0, 0, 1, 0,
  0, 0, 0, 1,
]);

test('picks nearest chunk within maxPx and returns -1 beyond maxPx', () => {
  // For 1000x800: NDC (0,0) -> (500, 400); NDC (0.02, 0) -> (510, 400); NDC (0.1, 0) -> (550, 400)
  const positions = new Float32Array([
    0.0, 0.0, 0.0,
    0.02, 0.0, 0.0,
    0.1, 0.0, 0.0,
  ]);

  assert.equal(pickNearestScreen(508, 400, positions, IDENTITY_MVP, 1000, 800, 18), 1);
  assert.equal(pickNearestScreen(501, 400, positions, IDENTITY_MVP, 1000, 800, 18), 0);
  assert.equal(pickNearestScreen(550, 430, positions, IDENTITY_MVP, 1000, 800, 18), -1);
});

test('breaks distance ties deterministically in favor of lower chunk index', () => {
  // Both at screen (500, 400) -> exact tie
  const positions = new Float32Array([
    0.0, 0.0, 0.2,
    0.0, 0.0, -0.2,
  ]);

  assert.equal(pickNearestScreen(500, 400, positions, IDENTITY_MVP, 1000, 800, 18), 0);
});

test('ignores points behind the camera (w <= 0)', () => {
  // Projection where w = -z (looking along -z, so z > 0 is behind camera with w <= 0).
  const perspectiveLike = new Float32Array([
    1, 0, 0, 0,
    0, 1, 0, 0,
    0, 0, -1, -1,
    0, 0, 0, 0,
  ]);

  // Index 0 has z = +2 (w = -2 <= 0, behind camera at NDC center), index 1 has z = -2 (w = +2, in front).
  const positions = new Float32Array([
    0.0, 0.0, 2.0,
    0.02, 0.0, -2.0,
  ]);

  assert.equal(pickNearestScreen(502, 400, positions, perspectiveLike, 1000, 800, 18), 1);
});
