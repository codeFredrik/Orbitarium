import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { computeFraming } from '../lib/framing.js';
import { pickNearestScreen } from '../lib/pick.js';
import { mountStarLayer } from '../ui/starlayer.js';
import { categoryColor, readSceneColors } from './colors.js';

export { mountStarLayer };

const SOFT_TONE_GLSL = `
  vec3 softTone(vec3 c) {
    return min(vec3(0.92), 1.0 - exp(-max(c, vec3(0.0)) * 1.6));
  }
`;

const CHUNK_VERTEX = `
  attribute vec3 color;
  attribute float aSize;
  attribute float aPhase;
  attribute float aState;
  uniform float uPixelRatio;
  uniform float uViewportScale;
  uniform float uTime;
  uniform float uTwinkle;
  varying vec3 vColor;
  varying float vState;
  varying float vTwinkle;

  void main() {
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    float pr = uPixelRatio;
    float size = clamp(aSize * 1.35 * uViewportScale * pr * (300.0 / max(0.05, -mv.z)), 1.0 * pr, 19.0 * pr);
    if (aState > 1.5 && aState < 2.5) size = min(size, 6.0 * pr);
    if (aState > 0.5 && aState < 1.5) size = min(19.0 * pr, size * 2.2);
    if (aState > 2.5) size = min(24.0 * pr, size * 2.75);
    gl_PointSize = size;
    gl_Position = projectionMatrix * mv;
    vColor = color;
    vState = aState;
    vTwinkle = 1.0 + uTwinkle * 0.15 * sin(uTime * 0.8 + aPhase);
  }
`;

const CHUNK_FRAGMENT = `
  uniform float uBrightness;
  uniform float uAlphaScale;
  uniform vec3 uAmber;
  varying vec3 vColor;
  varying float vState;
  varying float vTwinkle;
  ${SOFT_TONE_GLSL}

  void main() {
    float radius = length(gl_PointCoord - vec2(0.5));
    float glow = pow(max(0.0, 1.0 - radius * 2.0), 2.6);
    float core = exp(-radius * radius * 34.0);
    float alpha = (glow * uBrightness * 0.044 + core * 0.088) * vTwinkle * uAlphaScale;
    vec3 color = vColor * (0.48 + core * 0.14);

    if (vState > 1.5 && vState < 2.5) alpha *= 0.12;
    if ((vState > 0.5 && vState < 1.5) || vState > 2.5) {
      float outer = 1.0 - smoothstep(0.44, 0.47, radius);
      float inner = smoothstep(0.36, 0.39, radius);
      float ring = outer * inner;
      float boost = vState > 2.5 ? 1.15 : 1.0;
      color = mix(vColor, vec3(1.0), core * 0.94);
      color = mix(color, uAmber * boost, ring);
      alpha = max(alpha, min(0.95, (ring * 0.95 + core * 0.92) * boost));
    }

    gl_FragColor = vec4(softTone(color), min(0.92, alpha));
    #include <colorspace_fragment>
  }
`;

const HALO_VERTEX = `
  attribute vec3 color;
  attribute float aSize;
  attribute float aState;
  uniform float uPixelRatio;
  uniform float uViewportScale;
  varying vec3 vColor;
  varying float vState;

  void main() {
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    float pr = uPixelRatio;
    if (aState > 1.5 && aState < 2.5) {
      gl_PointSize = 0.0;
      gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
      vColor = color;
      vState = aState;
      return;
    }
    float base = clamp(aSize * 1.35 * uViewportScale * pr * (300.0 / max(0.05, -mv.z)), 1.0 * pr, 19.0 * pr);
    gl_PointSize = clamp(base * (aState > 2.5 ? 4.4 : 3.2), 4.0 * pr, (aState > 2.5 ? 72.0 : 56.0) * pr);
    gl_Position = projectionMatrix * mv;
    vColor = color;
    vState = aState;
  }
`;

const HALO_FRAGMENT = `
  uniform float uAlphaScale;
  varying vec3 vColor;
  varying float vState;
  ${SOFT_TONE_GLSL}

  void main() {
    float radius = length(gl_PointCoord - vec2(0.5));
    float falloff = exp(-radius * radius * 16.0) * (1.0 - smoothstep(0.18, 0.5, radius));
    float alpha = falloff * 0.06 * uAlphaScale;
    if (vState > 1.5 && vState < 2.5) alpha *= 0.12;
    if (vState > 2.5) alpha *= 2.4;
    gl_FragColor = vec4(softTone(vColor * 0.30), min(0.92, alpha));
    #include <colorspace_fragment>
  }
`;

const SOFT_VERTEX = `
  attribute vec3 color;
  uniform float uPixelRatio;
  uniform float uViewportScale;
  uniform float uPointSize;
  varying vec3 vColor;
  void main() {
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    gl_PointSize = uPointSize * uViewportScale * uPixelRatio;
    gl_Position = projectionMatrix * mv;
    vColor = color;
  }
`;

const SOFT_FRAGMENT = `
  uniform float uOpacity;
  uniform float uAlphaScale;
  varying vec3 vColor;
  ${SOFT_TONE_GLSL}
  void main() {
    float radius = length(gl_PointCoord - vec2(0.5));
    float glow = exp(-radius * radius * 18.0) * (1.0 - smoothstep(0.18, 0.5, radius));
    float alpha = glow * uOpacity * uAlphaScale;
    gl_FragColor = vec4(softTone(vColor * 0.42), min(0.92, alpha));
    #include <colorspace_fragment>
  }
`;

const HERO_VERTEX = `
  attribute vec3 color;
  uniform float uPixelRatio;
  uniform float uViewportScale;
  varying vec3 vColor;
  void main() {
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    gl_PointSize = 18.0 * uViewportScale * uPixelRatio;
    gl_Position = projectionMatrix * mv;
    vColor = color;
  }
`;

const HERO_FRAGMENT = `
  uniform float uAlphaScale;
  varying vec3 vColor;
  ${SOFT_TONE_GLSL}
  void main() {
    vec2 p = gl_PointCoord - vec2(0.5);
    float radius = length(p);
    // Core radius ~0.08 -> spike half-length 0.48 is ~6x core radius inside the 18px sprite.
    float core = 1.0 - smoothstep(0.0, 0.085, radius);
    float spikeX = exp(-abs(p.y) * 44.0) * (1.0 - smoothstep(0.02, 0.48, abs(p.x)));
    float spikeY = exp(-abs(p.x) * 44.0) * (1.0 - smoothstep(0.02, 0.48, abs(p.y)));
    float glint = max(spikeX, spikeY);
    float halo = (1.0 - smoothstep(0.06, 0.30, radius)) * 0.14;
    float alpha = min(0.35, (core * 0.35 + glint * 0.28 + halo) * uAlphaScale);
    vec3 color = mix(vColor, vec3(1.0), max(core, glint) * 0.45);
    gl_FragColor = vec4(softTone(color * 0.62), alpha);
    #include <colorspace_fragment>
  }
`;

function hash(index, seed = 0) {
  let value = (index + 1 + seed * 1013) | 0;
  value = Math.imul(value ^ (value >>> 16), 0x45d9f3b);
  value = Math.imul(value ^ (value >>> 16), 0x45d9f3b);
  value = (value ^ (value >>> 16)) >>> 0;
  return value / 0xffffffff;
}

function hashString(value) {
  let hashValue = 2166136261;
  for (let index = 0; index < value.length; index += 1) {
    hashValue ^= value.charCodeAt(index);
    hashValue = Math.imul(hashValue, 16777619);
  }
  return hashValue >>> 0;
}

function percentile(values, p) {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.min(sorted.length - 1, Math.floor((sorted.length - 1) * p))] || 0;
}

export function layoutPosition(data) {
  const center = [data.x, data.y, data.z].map(
    (axis) => (percentile(axis, 0.05) + percentile(axis, 0.95)) * 0.5,
  );
  const standardDeviations = [data.x, data.y, data.z].map((axis, axisIndex) => {
    const variance = axis.reduce((sum, value) => sum + (value - center[axisIndex]) ** 2, 0) / axis.length;
    return Math.sqrt(variance) || 1;
  });
  const normalizedRadii = Array.from({ length: data.n }, (_, index) => {
    const x = (data.x[index] - center[0]) / standardDeviations[0];
    const y = (data.y[index] - center[1]) / standardDeviations[1];
    const z = (data.z[index] - center[2]) / standardDeviations[2];
    return Math.sqrt(x * x + y * y + z * z);
  });
  const scale = 2.4 / Math.max(0.0001, percentile(normalizedRadii, 0.95));
  const axisScale = standardDeviations.map((value) => scale / value);
  const transform = (x, y, z) => [
    (x - center[0]) * axisScale[0],
    (y - center[1]) * axisScale[1],
    (z - center[2]) * axisScale[2],
  ];

  const tx = data.x.map((value) => (value - center[0]) * axisScale[0]);
  const ty = data.y.map((value) => (value - center[1]) * axisScale[1]);
  const x5 = percentile(tx, 0.05);
  const x95 = percentile(tx, 0.95);
  const y5 = percentile(ty, 0.05);
  const y95 = percentile(ty, 0.95);
  return {
    transform,
    center,
    standardDeviations,
    scale,
    halfExtentX: (x95 - x5) * 0.5,
    halfExtentY: (y95 - y5) * 0.5,
  };
}

function articleNebulaColor(title, colors, cache) {
  if (!cache.has(title)) {
    const palette = colors.nebulaColors?.length ? colors.nebulaColors : [colors.textMuted];
    const colorIndex = hashString(title) % palette.length;
    cache.set(title, new THREE.Color(palette[colorIndex]));
  }
  return cache.get(title);
}

function colorValues(category, title, index, colors, nebulaCache) {
  const color = new THREE.Color(categoryColor(category, colors));
  const hsl = {};
  color.getHSL(hsl);
  color.setHSL(
    (hsl.h + (hash(index, 3) - 0.5) * 0.035 + 1) % 1,
    THREE.MathUtils.clamp(hsl.s + (hash(index, 4) - 0.5) * 0.07, 0.25, 1),
    THREE.MathUtils.clamp(hsl.l + (hash(index, 5) - 0.5) * 0.08, 0.22, 0.92),
  );
  color.lerp(articleNebulaColor(title, colors, nebulaCache), 0.12);
  return [color.r, color.g, color.b];
}

function makeChunkLayer(data, layout, colors, nebulaCache) {
  const positions = new Float32Array(data.n * 3);
  const pointColors = new Float32Array(data.n * 3);
  const sizes = new Float32Array(data.n);
  const phases = new Float32Array(data.n);
  const states = new Float32Array(data.n);

  for (let index = 0; index < data.n; index += 1) {
    const offset = index * 3;
    positions.set(layout.transform(data.x[index], data.y[index], data.z[index]), offset);
    const title = data.titles?.[data.title_idx?.[index]] || '';
    pointColors.set(colorValues(data.category[index], title, index, colors, nebulaCache), offset);
    sizes[index] = 1.6 + hash(index, 1) * 0.8;
    phases[index] = hash(index, 2) * Math.PI * 2;
  }

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  geometry.setAttribute('color', new THREE.BufferAttribute(pointColors, 3));
  geometry.setAttribute('aSize', new THREE.BufferAttribute(sizes, 1));
  geometry.setAttribute('aPhase', new THREE.BufferAttribute(phases, 1));
  geometry.setAttribute('aState', new THREE.BufferAttribute(states, 1));

  const material = new THREE.ShaderMaterial({
    vertexShader: CHUNK_VERTEX,
    fragmentShader: CHUNK_FRAGMENT,
    uniforms: {
      uTime: { value: 0 },
      uPixelRatio: { value: 1 },
      uViewportScale: { value: 1 },
      uAlphaScale: { value: 1 },
      uBrightness: { value: 1.15 },
      uTwinkle: { value: 1 },
      uAmber: { value: new THREE.Color(colors.accentAmber) },
    },
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });

  return { points: new THREE.Points(geometry, material), positions, states, stateAttribute: geometry.getAttribute('aState') };
}

function makeHaloLayer(chunkGeometry) {
  const material = new THREE.ShaderMaterial({
    vertexShader: HALO_VERTEX,
    fragmentShader: HALO_FRAGMENT,
    uniforms: { uPixelRatio: { value: 1 }, uViewportScale: { value: 1 }, uAlphaScale: { value: 1 } },
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  return new THREE.Points(chunkGeometry, material);
}

function makeSoftLayer(entries, layout, colors, nebulaCache, pointSize, opacity) {
  const positions = new Float32Array(entries.length * 3);
  const pointColors = new Float32Array(entries.length * 3);
  entries.forEach((entry, index) => {
    const offset = index * 3;
    positions.set(layout.transform(entry.x, entry.y, entry.z), offset);
    pointColors.set(colorValues(entry.category, entry.title || '', index + 4000, colors, nebulaCache), offset);
  });

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  geometry.setAttribute('color', new THREE.BufferAttribute(pointColors, 3));
  const material = new THREE.ShaderMaterial({
    vertexShader: SOFT_VERTEX,
    fragmentShader: SOFT_FRAGMENT,
    uniforms: {
      uPixelRatio: { value: 1 },
      uViewportScale: { value: 1 },
      uAlphaScale: { value: 1 },
      uPointSize: { value: pointSize },
      uOpacity: { value: opacity },
    },
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });

  return new THREE.Points(geometry, material);
}

function makeHeroStars(entries, layout, colors, nebulaCache) {
  const heroes = [...entries].sort((a, b) => (b.count || 0) - (a.count || 0)).slice(0, 24);
  const positions = new Float32Array(heroes.length * 3);
  const pointColors = new Float32Array(heroes.length * 3);
  heroes.forEach((entry, index) => {
    const offset = index * 3;
    positions.set(layout.transform(entry.x, entry.y, entry.z), offset);
    pointColors.set(colorValues(entry.category, entry.title || '', index + 8000, colors, nebulaCache), offset);
  });

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  geometry.setAttribute('color', new THREE.BufferAttribute(pointColors, 3));
  const material = new THREE.ShaderMaterial({
    vertexShader: HERO_VERTEX,
    fragmentShader: HERO_FRAGMENT,
    uniforms: { uPixelRatio: { value: 1 }, uViewportScale: { value: 1 }, uAlphaScale: { value: 1 } },
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });

  return new THREE.Points(geometry, material);
}

function makeDust(colors) {
  const count = 900;
  const positions = new Float32Array(count * 3);
  const pointColors = new Float32Array(count * 3);
  const muted = new THREE.Color(colors.textMuted);
  const teal = new THREE.Color(colors.nebulaColors?.[1] || colors.textMuted);
  const rose = new THREE.Color(colors.nebulaColors?.[4] || colors.textMuted);

  for (let index = 0; index < count; index += 1) {
    const azimuth = hash(index, 13) * Math.PI * 2;
    const vertical = hash(index, 14) * 2 - 1;
    const radius = 6 + hash(index, 15) * 6;
    const ring = Math.sqrt(1 - vertical * vertical);
    const offset = index * 3;
    positions[offset] = Math.cos(azimuth) * ring * radius;
    positions[offset + 1] = vertical * radius;
    positions[offset + 2] = Math.sin(azimuth) * ring * radius;
    const color = muted.clone();
    const tint = hash(index, 16);
    if (tint > 0.82) color.lerp(teal, 0.55);
    else if (tint > 0.66) color.lerp(rose, 0.48);
    pointColors.set([color.r, color.g, color.b], offset);
  }

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  geometry.setAttribute('color', new THREE.BufferAttribute(pointColors, 3));
  const material = new THREE.ShaderMaterial({
    vertexShader: SOFT_VERTEX,
    fragmentShader: SOFT_FRAGMENT,
    uniforms: {
      uPixelRatio: { value: 1 },
      uViewportScale: { value: 1 },
      uAlphaScale: { value: 1 },
      uPointSize: { value: 0.7 },
      uOpacity: { value: 0.25 },
    },
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  return new THREE.Points(geometry, material);
}

function labelNode() {
  const node = document.createElement('span');
  node.className = 'zoom-label';
  const dot = document.createElement('span');
  dot.className = 'zoom-label-dot';
  const text = document.createElement('span');
  node.append(dot, text);
  return { node, dot, text };
}

export function createGalaxy(canvas, data) {
  const colors = readSceneColors();
  const layout = layoutPosition(data);
  const nebulaCache = new Map();
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(55, 1, 0.05, 100);
  const viewDirection = new THREE.Vector3(0, 0.12, 1).normalize();
  camera.position.copy(viewDirection).multiplyScalar(4.2);

  const renderer = new THREE.WebGLRenderer({
    canvas,
    antialias: true,
    alpha: true,
    powerPreference: 'high-performance',
  });
  renderer.setClearColor(0x000000, 0);

  const controls = new OrbitControls(camera, canvas);
  controls.enablePan = false;
  controls.enableDamping = true;
  controls.dampingFactor = 0.06;
  controls.minDistance = 1.0;
  controls.maxDistance = 9;
  controls.rotateSpeed = 0.5;
  controls.autoRotate = true;
  controls.autoRotateSpeed = 0.25;

  const centroids = data.article_centroids || [];
  const galaxy = new THREE.Group();
  const chunkLayer = makeChunkLayer(data, layout, colors, nebulaCache);
  const haloLayer = makeHaloLayer(chunkLayer.points.geometry);
  const centroidLayer = makeSoftLayer(centroids, layout, colors, nebulaCache, 9.0, 0.32);
  const heroLayer = makeHeroStars(centroids, layout, colors, nebulaCache);
  galaxy.add(haloLayer);
  galaxy.add(chunkLayer.points);
  galaxy.add(centroidLayer);
  galaxy.add(heroLayer);
  scene.add(galaxy);

  const dust = makeDust(colors);
  scene.add(dust);

  const labelsRoot = document.querySelector('#zoom-labels');
  const labelCache = new Map();
  const labelVectors = centroids.map((entry) => ({
    entry,
    position: new THREE.Vector3(...layout.transform(entry.x, entry.y, entry.z)),
  }));
  const pointer = { x: 0, y: 0, currentX: 0, currentY: 0 };
  let elapsedTime = 0;
  let lastFrameTime = 0;
  let galaxyRotation = 0;
  const motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
  let reducedMotion = motionQuery.matches;
  let frame = 0;
  let active = false;
  let contextLost = false;
  let firstFrame = false;
  let lastLabelUpdate = 0;
  let resizeObserver;
  let userInteracted = false;
  let autoRotateEnabled = true;
  let highlightActive = false;
  let cameraTouchedSinceHighlight = false;
  let pinnedChunkId = null;
  let highlightEntries = [];
  let activeTween = null;
  let cameraVelocity = 0;

  const initialTarget = new THREE.Vector3();
  const initialCameraPos = new THREE.Vector3().copy(camera.position);
  const prevCamPos = new THREE.Vector3().copy(camera.position);
  const prevTargetPos = new THREE.Vector3().copy(controls.target);
  const scratchVec = new THREE.Vector3();
  const scratchMvp = new THREE.Matrix4();
  const scratchVp = new THREE.Matrix4();
  const rawX = data.x || [];
  const rawY = data.y || [];
  const rawZ = data.z || [];
  const chunkCategories = data.category || [];
  const titleIdxArr = data.title_idx || [];
  const titleTable = data.titles || [];

  function syncAutoRotate() {
    controls.autoRotate = !reducedMotion && autoRotateEnabled && !highlightActive;
  }

  function applyHighlightStates() {
    const selected = new Set(highlightEntries.map((item) => item.chunkId));
    const hasHighlight = selected.size > 0 || pinnedChunkId !== null;
    for (let index = 0; index < chunkLayer.states.length; index += 1) {
      if (index === pinnedChunkId) {
        chunkLayer.states[index] = 3;
      } else if (selected.has(index)) {
        chunkLayer.states[index] = 1;
      } else {
        chunkLayer.states[index] = hasHighlight ? 2 : 0;
      }
    }
    chunkLayer.stateAttribute.needsUpdate = true;
  }

  function updateGalaxyScale(aspect) {
    const stretch = THREE.MathUtils.clamp((aspect - 1) / 0.8, 0, 1);
    galaxy.scale.x = THREE.MathUtils.lerp(1, 1.7, stretch);
  }

  function calculateCameraDistance(width, height) {
    const aspect = width / Math.max(1, height);
    const verticalTangent = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    const horizontalTangent = verticalTangent * aspect;
    const horizontalRadius = layout.halfExtentX * galaxy.scale.x;
    const verticalRadius = layout.halfExtentY;
    const horizontalFill = aspect < 1 ? 0.60 : 0.88;
    const horizontalDistance = horizontalRadius / (horizontalFill * horizontalTangent);
    const verticalDistance = verticalRadius / (0.80 * verticalTangent);
    return THREE.MathUtils.clamp(
      Math.max(horizontalDistance, verticalDistance),
      controls.minDistance * 1.6,
      controls.maxDistance * 0.9,
    );
  }

  function setPixelRatio(width = window.innerWidth, height = window.innerHeight) {
    const compact = window.matchMedia('(pointer: coarse)').matches || width < 768;
    const ratio = Math.min(window.devicePixelRatio || 1, compact ? 1.5 : 2);
    const viewportScale = THREE.MathUtils.clamp(Math.sqrt((width * height) / (1280 * 800)), 0.48, 1);
    const alphaScale = THREE.MathUtils.clamp(width / 760, 0.36, 1);
    renderer.setPixelRatio(ratio);
    for (const object of [chunkLayer.points, haloLayer, centroidLayer, heroLayer, dust]) {
      object.material.uniforms.uPixelRatio.value = ratio;
      object.material.uniforms.uViewportScale.value = viewportScale;
      object.material.uniforms.uAlphaScale.value = alphaScale;
    }
  }

  function recenterInScreenSpace(distance) {
    galaxy.updateMatrixWorld(true);
    camera.updateMatrixWorld(true);
    const posAttr = chunkLayer.points.geometry.getAttribute('position');
    const count = posAttr.count;
    if (!count) return;
    const xs = new Float64Array(count);
    const ys = new Float64Array(count);
    const point = new THREE.Vector3();
    let sumX = 0;
    let sumY = 0;
    for (let index = 0; index < count; index += 1) {
      point.fromBufferAttribute(posAttr, index).applyMatrix4(galaxy.matrixWorld).project(camera);
      const sx = point.x * 0.5 + 0.5;
      const sy = -point.y * 0.5 + 0.5;
      xs[index] = sx;
      ys[index] = sy;
      sumX += sx;
      sumY += sy;
    }
    xs.sort();
    ys.sort();
    const meanX = sumX / count;
    const meanY = sumY / count;
    const medX = xs[Math.floor(count * 0.5)];
    const centerX = meanX * 0.25 + medX * 0.75;
    const dx = centerX - 0.5;
    const dy = meanY - 0.5;
    if (Math.abs(dx) <= 0.03 && Math.abs(dy) <= 0.03) return;

    const worldHeight = 2 * distance * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    const worldWidth = worldHeight * camera.aspect;
    const right = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 0).normalize();
    const up = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 1).normalize();
    const shift = right.multiplyScalar(dx * worldWidth).addScaledVector(up, -dy * worldHeight);
    controls.target.add(shift);
    camera.position.add(shift);
    const prevDamping = controls.enableDamping;
    controls.enableDamping = false;
    controls.update();
    controls.enableDamping = prevDamping;
  }

  function resize() {
    const width = Math.max(1, window.innerWidth);
    const height = Math.max(1, window.innerHeight);
    const aspect = width / height;
    camera.aspect = aspect;
    camera.updateProjectionMatrix();
    updateGalaxyScale(aspect);
    setPixelRatio(width, height);
    renderer.setSize(width, height, false);
    if (!userInteracted) {
      const distance = calculateCameraDistance(width, height);
      controls.target.set(0, 0, 0);
      camera.position.copy(viewDirection).multiplyScalar(distance);
      const prevDamping = controls.enableDamping;
      controls.enableDamping = false;
      controls.update();
      controls.enableDamping = prevDamping;
      recenterInScreenSpace(distance);
      initialTarget.copy(controls.target);
      initialCameraPos.copy(camera.position);
    }
    if (reducedMotion) renderFrame(performance.now());
  }

  function updateLabels(now) {
    if (!labelsRoot || now - lastLabelUpdate < 1000 / 15) return;
    lastLabelUpdate = now;
    if (controls.getDistance() >= 2.2) {
      labelsRoot.replaceChildren();
      return;
    }

    galaxy.updateMatrixWorld(true);
    const width = window.innerWidth;
    const height = window.innerHeight;
    const candidates = [];
    for (const item of labelVectors) {
      const world = galaxy.localToWorld(item.position.clone());
      const projected = world.project(camera);
      if (projected.z < -1 || projected.z > 1) continue;
      const x = (projected.x * 0.5 + 0.5) * width;
      const y = (-projected.y * 0.5 + 0.5) * height;
      if (x < width * 0.15 || x > width * 0.85 || y < height * 0.15 || y > height * 0.85) continue;
      candidates.push({ item, x, y, distance: camera.position.distanceTo(world) });
    }

    candidates.sort((a, b) => a.distance - b.distance);
    const kept = [];
    for (const candidate of candidates) {
      if (kept.some((other) => Math.hypot(candidate.x - other.x, candidate.y - other.y) < 90)) continue;
      kept.push(candidate);
      if (kept.length === 10) break;
    }

    const fragment = document.createDocumentFragment();
    const activeNodes = new Set();
    for (const candidate of kept) {
      const title = candidate.item.entry.title;
      let label = labelCache.get(title);
      if (!label) {
        label = labelNode();
        labelCache.set(title, label);
      }
      label.text.textContent = title;
      label.dot.style.backgroundColor = categoryColor(candidate.item.entry.category, colors);
      label.node.style.left = `${candidate.x}px`;
      label.node.style.top = `${candidate.y}px`;
      activeNodes.add(label.node);
      fragment.append(label.node);
    }
    for (const label of labelCache.values()) {
      if (!activeNodes.has(label.node)) label.node.remove();
    }
    labelsRoot.replaceChildren(fragment);
  }

  function renderFrame(now = performance.now()) {
    if (contextLost) return;
    if (activeTween) {
      const rawT = Math.min(1, Math.max(0, (now - activeTween.startTime) / activeTween.durationMs));
      const ease = rawT < 0.5 ? 4 * rawT * rawT * rawT : 1 - ((-2 * rawT + 2) ** 3) / 2;
      controls.target.lerpVectors(activeTween.fromTarget, activeTween.toTarget, ease);
      camera.position.lerpVectors(activeTween.fromPos, activeTween.toPos, ease);
      const prevDamping = controls.enableDamping;
      controls.enableDamping = false;
      controls.update();
      controls.enableDamping = prevDamping;
      if (rawT >= 1) {
        activeTween = null;
        cameraVelocity = 0;
      } else {
        cameraVelocity = 1;
      }
    }

    if (!reducedMotion) {
      const delta = lastFrameTime ? Math.min((now - lastFrameTime) / 1000, 0.05) : 0;
      lastFrameTime = now;
      elapsedTime += delta;
      chunkLayer.points.material.uniforms.uTime.value = elapsedTime;
      pointer.currentX += (pointer.x - pointer.currentX) * 0.04;
      pointer.currentY += (pointer.y - pointer.currentY) * 0.04;
      if (autoRotateEnabled && !highlightActive) {
        galaxyRotation += delta * 0.012;
        dust.rotation.y += delta * 0.004;
      }
      galaxy.rotation.x = pointer.currentY;
      galaxy.rotation.y = galaxyRotation + pointer.currentX;
      if (!activeTween) {
        controls.update();
        const camDelta =
          camera.position.distanceTo(prevCamPos) + controls.target.distanceTo(prevTargetPos);
        cameraVelocity = camDelta < 1e-4 ? 0 : camDelta;
      }
    } else if (!activeTween) {
      cameraVelocity = 0;
    }

    prevCamPos.copy(camera.position);
    prevTargetPos.copy(controls.target);
    renderer.render(scene, camera);
    updateLabels(now);
    if (!firstFrame) {
      firstFrame = true;
      document.documentElement.dataset.galaxy = 'ready';
      window.__orbitariumReady = true;
    }
  }

  function animate() {
    if (!active || document.hidden || contextLost) return;
    renderFrame(performance.now());
    frame = window.requestAnimationFrame(animate);
  }

  function renderOnDemand() {
    if (reducedMotion && active && !document.hidden && !contextLost) {
      renderFrame(performance.now());
    }
  }

  function handleVisibility() {
    if (document.hidden) {
      if (frame) window.cancelAnimationFrame(frame);
      frame = 0;
      lastFrameTime = 0;
      return;
    }
    lastFrameTime = 0;
    if (active && !reducedMotion) {
      if (!frame) frame = window.requestAnimationFrame(animate);
    } else {
      renderOnDemand();
    }
  }

  function handleMotionChange(event) {
    reducedMotion = event.matches;
    controls.enableDamping = !reducedMotion;
    syncAutoRotate();
    chunkLayer.points.material.uniforms.uTwinkle.value = reducedMotion ? 0 : 1;
    lastFrameTime = 0;
    if (reducedMotion) {
      if (activeTween) {
        controls.target.copy(activeTween.toTarget);
        camera.position.copy(activeTween.toPos);
        controls.enableDamping = false;
        controls.update();
        activeTween = null;
        cameraVelocity = 0;
      }
      if (frame) window.cancelAnimationFrame(frame);
      frame = 0;
      renderOnDemand();
    } else if (active && !document.hidden && !frame) {
      frame = window.requestAnimationFrame(animate);
    }
  }

  function handlePointer(event) {
    if (reducedMotion) return;
    pointer.x = ((event.clientX / window.innerWidth) * 2 - 1) * 0.04;
    pointer.y = ((event.clientY / window.innerHeight) * 2 - 1) * 0.04;
  }

  function markInteracted() {
    userInteracted = true;
    cameraTouchedSinceHighlight = true;
    if (activeTween) {
      activeTween = null;
      cameraVelocity = 0;
    }
  }

  function handleContextLost(event) {
    event.preventDefault();
    contextLost = true;
    if (frame) window.cancelAnimationFrame(frame);
    frame = 0;
  }

  function handleContextRestored() {
    contextLost = false;
    lastFrameTime = 0;
    if (active) {
      if (reducedMotion) renderOnDemand();
      else if (!document.hidden && !frame) frame = window.requestAnimationFrame(animate);
    }
  }

  function setHighlight(input) {
    const items = Array.isArray(input) ? input : [];
    highlightEntries = items
      .map((item, idx) => {
        if (typeof item === 'number') {
          return { id: idx + 1, chunkId: item };
        }
        if (item && typeof item === 'object') {
          const chunkId = Number(item.chunk_id ?? item.chunkId);
          return Number.isInteger(chunkId) ? { id: Number(item.id || idx + 1), chunkId } : null;
        }
        return null;
      })
      .filter((entry) => entry && Number.isInteger(entry.chunkId) && entry.chunkId >= 0 && entry.chunkId < chunkLayer.states.length);

    pinnedChunkId = null;
    cameraTouchedSinceHighlight = false;
    highlightActive = highlightEntries.length > 0;
    syncAutoRotate();
    applyHighlightStates();
    renderOnDemand();
  }

  function setPinned(chunkId) {
    const num = Number(chunkId);
    pinnedChunkId =
      chunkId !== null && Number.isInteger(num) && num >= 0 && num < chunkLayer.states.length
        ? num
        : null;
    applyHighlightStates();
    renderOnDemand();
  }

  function clearHighlight() {
    highlightEntries = [];
    pinnedChunkId = null;
    highlightActive = false;
    cameraTouchedSinceHighlight = false;
    activeTween = null;
    cameraVelocity = 0;
    syncAutoRotate();
    chunkLayer.states.fill(0);
    chunkLayer.stateAttribute.needsUpdate = true;
    renderOnDemand();
  }

  function startTween({ toTarget, toPos, durationMs, immediate }) {
    activeTween = null;
    if (immediate || reducedMotion) {
      controls.target.copy(toTarget);
      camera.position.copy(toPos);
      const prevDamping = controls.enableDamping;
      controls.enableDamping = false;
      controls.update();
      controls.enableDamping = prevDamping;
      prevCamPos.copy(camera.position);
      prevTargetPos.copy(controls.target);
      cameraVelocity = 0;
      renderFrame(performance.now());
      return;
    }

    activeTween = {
      startTime: performance.now(),
      durationMs,
      fromTarget: controls.target.clone(),
      toTarget: toTarget.clone(),
      fromPos: camera.position.clone(),
      toPos: toPos.clone(),
    };
    cameraVelocity = 1;
    if (active && !document.hidden && !frame) {
      frame = window.requestAnimationFrame(animate);
    }
  }

  function glideToHighlight({ panelWidthPx = 0, immediate = false } = {}) {
    if (highlightEntries.length === 0) return;

    galaxy.updateMatrixWorld(true);
    camera.updateMatrixWorld(true);

    const posAttr = chunkLayer.points.geometry.getAttribute('position');
    const worldPoints = [];
    for (const entry of highlightEntries) {
      if (entry.chunkId < 0 || entry.chunkId >= posAttr.count) continue;
      scratchVec.fromBufferAttribute(posAttr, entry.chunkId).applyMatrix4(galaxy.matrixWorld);
      worldPoints.push([scratchVec.x, scratchVec.y, scratchVec.z]);
    }
    if (worldPoints.length === 0) return;

    const framing = computeFraming(
      worldPoints,
      {
        position: camera.position,
        target: controls.target,
        fov: camera.fov,
        minDistance: controls.minDistance,
        maxDistance: controls.maxDistance,
      },
      { width: window.innerWidth, height: window.innerHeight },
      { panelWidthPx },
    );

    const toTarget = new THREE.Vector3(framing.target.x, framing.target.y, framing.target.z);
    const dir = camera.position.clone().sub(controls.target);
    if (dir.lengthSq() < 1e-6) dir.copy(viewDirection);
    dir.normalize();
    const toPos = toTarget.clone().addScaledVector(dir, framing.distance);

    startTween({ toTarget, toPos, durationMs: 900, immediate });
  }

  function resetCamera({ immediate = false } = {}) {
    highlightActive = false;
    userInteracted = false;
    cameraTouchedSinceHighlight = false;
    autoRotateEnabled = true;
    syncAutoRotate();

    const width = Math.max(1, window.innerWidth);
    const height = Math.max(1, window.innerHeight);
    updateGalaxyScale(width / height);
    const distance = calculateCameraDistance(width, height);
    const baseTarget = new THREE.Vector3(0, 0, 0);
    const basePos = viewDirection.clone().multiplyScalar(distance);

    // Solve recenter shift without mutating the live camera before tweening.
    const savedTarget = controls.target.clone();
    const savedPos = camera.position.clone();
    const prevDamping = controls.enableDamping;
    controls.enableDamping = false;
    controls.target.copy(baseTarget);
    camera.position.copy(basePos);
    controls.update();
    recenterInScreenSpace(distance);
    const fittedTarget = controls.target.clone();
    const fittedPos = camera.position.clone();
    controls.target.copy(savedTarget);
    camera.position.copy(savedPos);
    controls.update();
    controls.enableDamping = prevDamping;

    initialTarget.copy(fittedTarget);
    initialCameraPos.copy(fittedPos);
    startTween({ toTarget: fittedTarget, toPos: fittedPos, durationMs: 700, immediate });
  }

  function getChunkInfo(chunkIndex) {
    const idx = Number(chunkIndex);
    if (!Number.isInteger(idx) || idx < 0 || idx >= data.n) return null;
    const title = titleTable[titleIdxArr[idx]] || '';
    const category = chunkCategories[idx] || 'space_science';
    return {
      chunkId: idx,
      title,
      category,
      rawCoords: [Number(rawX[idx]) || 0, Number(rawY[idx]) || 0, Number(rawZ[idx]) || 0],
    };
  }

  function projectChunk(chunkIndex) {
    const idx = Number(chunkIndex);
    if (!Number.isInteger(idx) || idx < 0 || idx >= data.n) return null;
    galaxy.updateMatrixWorld(true);
    camera.updateMatrixWorld(true);
    const posAttr = chunkLayer.points.geometry.getAttribute('position');
    scratchVec.fromBufferAttribute(posAttr, idx).applyMatrix4(galaxy.matrixWorld).project(camera);
    const width = Math.max(1, window.innerWidth);
    const height = Math.max(1, window.innerHeight);
    const x = (scratchVec.x * 0.5 + 0.5) * width;
    const y = (-scratchVec.y * 0.5 + 0.5) * height;
    const inFront = scratchVec.z >= -1 && scratchVec.z <= 1;
    const onScreen = inFront && x >= 0 && x <= width && y >= 0 && y <= height;
    const info = getChunkInfo(idx);
    return {
      ...info,
      x,
      y,
      inFront,
      onScreen,
    };
  }

  function getHighlightScreenPositions() {
    if (highlightEntries.length === 0) return [];
    galaxy.updateMatrixWorld(true);
    camera.updateMatrixWorld(true);
    const posAttr = chunkLayer.points.geometry.getAttribute('position');
    const width = Math.max(1, window.innerWidth);
    const height = Math.max(1, window.innerHeight);
    const results = [];
    for (const entry of highlightEntries) {
      if (entry.chunkId < 0 || entry.chunkId >= posAttr.count) continue;
      scratchVec.fromBufferAttribute(posAttr, entry.chunkId).applyMatrix4(galaxy.matrixWorld).project(camera);
      if (scratchVec.z < -1 || scratchVec.z > 1) continue;
      results.push({
        id: entry.id,
        chunkId: entry.chunkId,
        x: (scratchVec.x * 0.5 + 0.5) * width,
        y: (-scratchVec.y * 0.5 + 0.5) * height,
      });
    }
    return results;
  }

  function pickNearest(screenX, screenY, maxPx = 18) {
    galaxy.updateMatrixWorld(true);
    camera.updateMatrixWorld(true);
    camera.matrixWorldInverse.copy(camera.matrixWorld).invert();
    scratchVp.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse);
    scratchMvp.multiplyMatrices(scratchVp, galaxy.matrixWorld);
    return pickNearestScreen(
      screenX,
      screenY,
      chunkLayer.positions,
      scratchMvp.elements,
      window.innerWidth,
      window.innerHeight,
      maxPx,
    );
  }

  function start() {
    active = true;
    lastFrameTime = 0;
    if (reducedMotion) {
      renderFrame(performance.now());
    } else if (!document.hidden && !frame) {
      frame = window.requestAnimationFrame(animate);
    }
  }

  function renderOnce() {
    renderFrame(performance.now());
  }

  function setAutoRotate(enabled) {
    autoRotateEnabled = Boolean(enabled);
    syncAutoRotate();
    if (!autoRotateEnabled) lastFrameTime = 0;
  }

  function setAzimuth(radians) {
    const offset = camera.position.clone().sub(controls.target);
    const spherical = new THREE.Spherical().setFromVector3(offset);
    spherical.theta = radians;
    offset.setFromSpherical(spherical);
    camera.position.copy(controls.target).add(offset);
    const prevDamping = controls.enableDamping;
    controls.enableDamping = false;
    controls.update();
    controls.enableDamping = prevDamping;
    renderOnDemand();
  }

  function stop() {
    active = false;
    if (frame) window.cancelAnimationFrame(frame);
    frame = 0;
    lastFrameTime = 0;
  }

  function dispose() {
    stop();
    resizeObserver?.disconnect();
    controls.removeEventListener('change', renderOnDemand);
    controls.removeEventListener('start', markInteracted);
    controls.dispose();
    motionQuery.removeEventListener('change', handleMotionChange);
    document.removeEventListener('visibilitychange', handleVisibility);
    window.removeEventListener('pointermove', handlePointer);
    canvas.removeEventListener('webglcontextlost', handleContextLost);
    canvas.removeEventListener('webglcontextrestored', handleContextRestored);
    scene.traverse((object) => {
      object.geometry?.dispose();
      if (Array.isArray(object.material)) object.material.forEach((material) => material.dispose());
      else object.material?.dispose();
    });
    renderer.dispose();
    labelsRoot?.replaceChildren();
  }

  controls.enableDamping = !reducedMotion;
  syncAutoRotate();
  chunkLayer.points.material.uniforms.uTwinkle.value = reducedMotion ? 0 : 1;
  controls.addEventListener('change', renderOnDemand);
  controls.addEventListener('start', markInteracted);
  motionQuery.addEventListener('change', handleMotionChange);
  document.addEventListener('visibilitychange', handleVisibility);
  window.addEventListener('pointermove', handlePointer, { passive: true });
  canvas.addEventListener('webglcontextlost', handleContextLost, false);
  canvas.addEventListener('webglcontextrestored', handleContextRestored, false);
  resizeObserver = new ResizeObserver(resize);
  resizeObserver.observe(document.documentElement);
  resize();

  return {
    start,
    stop,
    resize,
    renderOnce,
    setAutoRotate,
    setAzimuth,
    setHighlight,
    setPinned,
    clearHighlight,
    glideToHighlight,
    resetCamera,
    getHighlightScreenPositions,
    pickNearest,
    getChunkInfo,
    projectChunk,
    getCameraVelocity: () => cameraVelocity,
    hasUserTouchedCamera: () => cameraTouchedSinceHighlight,
    dispose,
  };
}
