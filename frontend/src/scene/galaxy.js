import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { categoryColor, readSceneColors } from './colors.js';

const CHUNK_VERTEX = `
  attribute vec3 color;
  attribute float aSize;
  attribute float aPhase;
  attribute float aState;
  uniform float uPixelRatio;
  uniform float uTime;
  uniform float uTwinkle;
  varying vec3 vColor;
  varying float vState;
  varying float vTwinkle;

  void main() {
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    float pr = uPixelRatio;
    float size = clamp(aSize * pr * (300.0 / max(0.05, -mv.z)), 1.0 * pr, 14.0 * pr);
    if (aState > 0.5 && aState < 1.5) size = min(14.0 * pr, size * 2.2);
    gl_PointSize = size;
    gl_Position = projectionMatrix * mv;
    vColor = color;
    vState = aState;
    vTwinkle = 1.0 + uTwinkle * 0.15 * sin(uTime * 0.8 + aPhase);
  }
`;

const CHUNK_FRAGMENT = `
  uniform float uBrightness;
  uniform vec3 uAmber;
  varying vec3 vColor;
  varying float vState;
  varying float vTwinkle;

  void main() {
    float radius = length(gl_PointCoord - vec2(0.5));
    float disc = 1.0 - smoothstep(0.12, 0.5, radius);
    float core = 1.0 - smoothstep(0.0, 0.25, radius);
    float alpha = disc * (uBrightness + core * 0.42) * vTwinkle * 0.12;
    vec3 color = vColor;

    if (vState > 1.5) alpha *= 0.12;
    if (vState > 0.5 && vState < 1.5) {
      float outer = 1.0 - smoothstep(0.44, 0.47, radius);
      float inner = smoothstep(0.36, 0.39, radius);
      float ring = outer * inner;
      color = mix(vColor, vec3(1.0), core * 0.92);
      color = mix(color, uAmber, ring);
      alpha = max(alpha, ring * 0.95 + core * 0.9);
    }

    gl_FragColor = vec4(color, alpha);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }
`;

const SOFT_VERTEX = `
  attribute vec3 color;
  uniform float uPixelRatio;
  uniform float uPointSize;
  varying vec3 vColor;
  void main() {
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    gl_PointSize = uPointSize * uPixelRatio;
    gl_Position = projectionMatrix * mv;
    vColor = color;
  }
`;

const SOFT_FRAGMENT = `
  uniform float uOpacity;
  varying vec3 vColor;
  void main() {
    float radius = length(gl_PointCoord - vec2(0.5));
    float alpha = (1.0 - smoothstep(0.08, 0.5, radius)) * uOpacity;
    gl_FragColor = vec4(vColor, alpha);
    #include <tonemapping_fragment>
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

function colorValues(category, colors) {
  const color = new THREE.Color(categoryColor(category, colors));
  return [color.r, color.g, color.b];
}

function makeChunkLayer(data, colors) {
  const positions = new Float32Array(data.n * 3);
  const pointColors = new Float32Array(data.n * 3);
  const sizes = new Float32Array(data.n);
  const phases = new Float32Array(data.n);
  const states = new Float32Array(data.n);

  for (let index = 0; index < data.n; index += 1) {
    const offset = index * 3;
    positions[offset] = data.x[index] * 1.8;
    positions[offset + 1] = data.y[index] * 1.8;
    positions[offset + 2] = data.z[index] * 1.8;
    pointColors.set(colorValues(data.category[index], colors), offset);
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
      uBrightness: { value: 1.15 },
      uTwinkle: { value: 1 },
      uAmber: { value: new THREE.Color(colors.accentAmber) },
    },
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });

  return { points: new THREE.Points(geometry, material), states, stateAttribute: geometry.getAttribute('aState') };
}

function makeSoftLayer(entries, colors, pointSize, opacity) {
  const positions = new Float32Array(entries.length * 3);
  const pointColors = new Float32Array(entries.length * 3);
  entries.forEach((entry, index) => {
    const offset = index * 3;
    positions[offset] = entry.x * 1.8;
    positions[offset + 1] = entry.y * 1.8;
    positions[offset + 2] = entry.z * 1.8;
    pointColors.set(colorValues(entry.category, colors), offset);
  });

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  geometry.setAttribute('color', new THREE.BufferAttribute(pointColors, 3));
  const material = new THREE.ShaderMaterial({
    vertexShader: SOFT_VERTEX,
    fragmentShader: SOFT_FRAGMENT,
    uniforms: {
      uPixelRatio: { value: 1 },
      uPointSize: { value: pointSize },
      uOpacity: { value: opacity },
    },
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });

  return new THREE.Points(geometry, material);
}

function makeDust(colors) {
  const dust = Array.from({ length: 900 }, (_, index) => {
    const azimuth = hash(index, 3) * Math.PI * 2;
    const vertical = hash(index, 4) * 2 - 1;
    const radius = 6 + hash(index, 5) * 6;
    const ring = Math.sqrt(1 - vertical * vertical);
    const color = new THREE.Color(colors.textMuted);
    return {
      x: Math.cos(azimuth) * ring * radius,
      y: vertical * radius,
      z: Math.sin(azimuth) * ring * radius,
      category: 'dust',
      color,
    };
  });

  const positions = new Float32Array(dust.length * 3);
  const pointColors = new Float32Array(dust.length * 3);
  dust.forEach((point, index) => {
    const offset = index * 3;
    positions[offset] = point.x;
    positions[offset + 1] = point.y;
    positions[offset + 2] = point.z;
    pointColors.set([point.color.r, point.color.g, point.color.b], offset);
  });

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  geometry.setAttribute('color', new THREE.BufferAttribute(pointColors, 3));
  const material = new THREE.ShaderMaterial({
    vertexShader: SOFT_VERTEX,
    fragmentShader: SOFT_FRAGMENT,
    uniforms: {
      uPixelRatio: { value: 1 },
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
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(55, 1, 0.05, 100);
  camera.position.set(0, 0.35, 4.2);

  const renderer = new THREE.WebGLRenderer({
    canvas,
    antialias: true,
    alpha: false,
    powerPreference: 'high-performance',
  });
  renderer.setClearColor(0x05070d, 1);

  const controls = new OrbitControls(camera, canvas);
  controls.enablePan = false;
  controls.enableDamping = true;
  controls.dampingFactor = 0.06;
  controls.minDistance = 1.2;
  controls.maxDistance = 7;
  controls.rotateSpeed = 0.5;
  controls.autoRotate = true;
  controls.autoRotateSpeed = 0.25;

  const galaxy = new THREE.Group();
  const chunkLayer = makeChunkLayer(data, colors);
  galaxy.add(chunkLayer.points);
  galaxy.add(makeSoftLayer(data.article_centroids || [], colors, 5.0, 0.18));
  scene.add(galaxy);

  const dust = makeDust(colors);
  scene.add(dust);

  const labelsRoot = document.querySelector('#zoom-labels');
  const labelCache = new Map();
  const labelVectors = (data.article_centroids || []).map((entry) => ({
    entry,
    position: new THREE.Vector3(entry.x * 1.8, entry.y * 1.8, entry.z * 1.8),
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

  function setPixelRatio() {
    const compact = window.matchMedia('(pointer: coarse)').matches || window.innerWidth < 768;
    const ratio = Math.min(window.devicePixelRatio || 1, compact ? 1.5 : 2);
    renderer.setPixelRatio(ratio);
    chunkLayer.points.material.uniforms.uPixelRatio.value = ratio;
    galaxy.children[1].material.uniforms.uPixelRatio.value = ratio;
    dust.material.uniforms.uPixelRatio.value = ratio;
  }

  function resize() {
    const width = Math.max(1, window.innerWidth);
    const height = Math.max(1, window.innerHeight);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    setPixelRatio();
    renderer.setSize(width, height, false);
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
    if (!reducedMotion) {
      const delta = lastFrameTime ? Math.min((now - lastFrameTime) / 1000, 0.05) : 0;
      lastFrameTime = now;
      elapsedTime += delta;
      chunkLayer.points.material.uniforms.uTime.value = elapsedTime;
      pointer.currentX += (pointer.x - pointer.currentX) * 0.04;
      pointer.currentY += (pointer.y - pointer.currentY) * 0.04;
      galaxyRotation += delta * 0.012;
      galaxy.rotation.x = pointer.currentY;
      galaxy.rotation.y = galaxyRotation + pointer.currentX;
      dust.rotation.y += delta * 0.004;
      controls.update();
    }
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
    controls.autoRotate = !reducedMotion;
    chunkLayer.points.material.uniforms.uTwinkle.value = reducedMotion ? 0 : 1;
    lastFrameTime = 0;
    if (reducedMotion) {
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

  function setHighlight(chunkIds) {
    const selected = new Set(chunkIds || []);
    for (let index = 0; index < chunkLayer.states.length; index += 1) {
      chunkLayer.states[index] = selected.has(index) ? 1 : 2;
    }
    chunkLayer.stateAttribute.needsUpdate = true;
    renderOnDemand();
  }

  function clearHighlight() {
    chunkLayer.states.fill(0);
    chunkLayer.stateAttribute.needsUpdate = true;
    renderOnDemand();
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
  controls.autoRotate = !reducedMotion;
  chunkLayer.points.material.uniforms.uTwinkle.value = reducedMotion ? 0 : 1;
  controls.addEventListener('change', renderOnDemand);
  motionQuery.addEventListener('change', handleMotionChange);
  document.addEventListener('visibilitychange', handleVisibility);
  window.addEventListener('pointermove', handlePointer, { passive: true });
  canvas.addEventListener('webglcontextlost', handleContextLost, false);
  canvas.addEventListener('webglcontextrestored', handleContextRestored, false);
  resizeObserver = new ResizeObserver(resize);
  resizeObserver.observe(document.documentElement);
  resize();

  return { start, stop, resize, setHighlight, clearHighlight, dispose };
}
