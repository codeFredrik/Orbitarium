const CATEGORY_LABELS = {
  solar_system: 'Solar System',
  stars_galaxies: 'Stars & Galaxies',
  cosmology: 'Cosmology',
  missions: 'Space Missions',
  instruments: 'Instruments',
  space_science: 'Space Science',
};

const REDUCED_MOTION_QUERY = '(prefers-reduced-motion: reduce)';
const COARSE_POINTER_QUERY = '(pointer: coarse)';
const MOBILE_QUERY = '(max-width: 768px)';
const TICK_INTERVAL_MS = 1000 / 30;
const HOVER_DEBOUNCE_MS = 60;
const TOUCH_HOLD_MS = 2500;

function isReducedMotion() {
  return typeof window !== 'undefined' && window.matchMedia(REDUCED_MOTION_QUERY).matches;
}

function isMobileViewport() {
  return typeof window !== 'undefined' && window.matchMedia(MOBILE_QUERY).matches;
}

function isCoarsePointer() {
  return typeof window !== 'undefined' && window.matchMedia(COARSE_POINTER_QUERY).matches;
}

function fmtSigned(value) {
  const num = Number(value) || 0;
  return `${num >= 0 ? '+' : '-'}${Math.abs(num).toFixed(3)}`;
}

function truncateTitle(title, maxLen = 32) {
  const text = String(title || '');
  if (text.length <= maxLen) return text;
  return `${text.slice(0, maxLen - 1)}…`;
}

function categoryColorVar(category) {
  return CATEGORY_LABELS[category] ? `var(--cat-${category})` : 'var(--accent-cyan)';
}

function findVisibleAnchorPoint(anchorEl) {
  if (!anchorEl || !anchorEl.isConnected) return null;
  const rect = anchorEl.getBoundingClientRect();
  if (rect.width <= 0 || rect.height <= 0) return null;

  const scrollBox = anchorEl.closest('.chat-turns');
  if (scrollBox) {
    const boxRect = scrollBox.getBoundingClientRect();
    if (rect.bottom < boxRect.top || rect.top > boxRect.bottom) {
      return null;
    }
  }

  const vw = window.innerWidth;
  const vh = window.innerHeight;
  if (rect.right < 0 || rect.left > vw || rect.bottom < 0 || rect.top > vh) {
    return null;
  }

  if (isMobileViewport()) {
    return { x: rect.left + rect.width * 0.5, y: rect.top };
  }
  return { x: rect.left, y: rect.top + rect.height * 0.5 };
}

/**
 * Mount the non-interactive star overlay: numbered markers, active connector SVG path,
 * HUD reticle, and canvas star hover inspection.
 */
export function mountStarLayer({ getGalaxy } = {}) {
  const root = document.createElement('div');
  root.id = 'star-layer';
  root.className = 'star-layer';
  root.setAttribute('aria-hidden', 'true');

  root.innerHTML = `
    <svg class="star-svg" xmlns="http://www.w3.org/2000/svg">
      <path class="star-connector" hidden />
    </svg>
    <div class="star-markers"></div>
    <div class="star-reticle" hidden>
      <svg class="reticle-ring" width="44" height="44" viewBox="-22 -22 44 44">
        <circle cx="0" cy="0" r="14" />
        <line x1="0" y1="-14" x2="0" y2="-20" />
        <line x1="14" y1="0" x2="20" y2="0" />
        <line x1="0" y1="14" x2="0" y2="20" />
        <line x1="-14" y1="0" x2="-20" y2="0" />
      </svg>
      <div class="reticle-readout"></div>
    </div>
  `;

  const zoomLabels = document.querySelector('#zoom-labels');
  if (zoomLabels && zoomLabels.parentNode) {
    zoomLabels.after(root);
  } else {
    document.body.prepend(root);
  }

  const svgEl = root.querySelector('.star-svg');
  const connectorEl = root.querySelector('.star-connector');
  const markersEl = root.querySelector('.star-markers');
  const reticleEl = root.querySelector('.star-reticle');
  const readoutEl = root.querySelector('.reticle-readout');

  const markerPool = new Map();
  let turnSources = [];
  let activeCiteState = null; // { chunkId, anchorEl, cite }
  let hoverChunkId = null;
  let hoverDebounceTimer = null;
  let lastPickRunAt = 0;
  let touchHideTimer = null;
  let rafId = 0;
  let lastTickAt = 0;
  let lastConnectorKey = '';
  let lastPointerEventAt = 0;

  function shouldTick() {
    if (document.hidden || document.documentElement.classList.contains('bare')) return false;
    return Boolean(getGalaxy?.()) && (turnSources.length > 0 || activeCiteState || hoverChunkId !== null);
  }

  function stopLoop() {
    if (rafId) {
      window.cancelAnimationFrame(rafId);
      rafId = 0;
    }
  }

  function ensureLoop() {
    if (!shouldTick()) {
      stopLoop();
      return;
    }
    if (!rafId) {
      rafId = window.requestAnimationFrame(tick);
    }
  }

  function renderReadoutForCitation(projected) {
    const [rx, ry, rz] = projected.rawCoords || [0, 0, 0];
    const line1 = 'EMBEDDING SPACE';
    const line2 = `x ${fmtSigned(rx)}  y ${fmtSigned(ry)}  z ${fmtSigned(rz)}`;
    const line3 = truncateTitle(projected.title, 32);

    readoutEl.className = 'reticle-readout is-cite';
    readoutEl.replaceChildren();

    const p1 = document.createElement('div');
    p1.className = 'reticle-kicker';
    p1.textContent = line1;

    const p2 = document.createElement('div');
    p2.className = 'reticle-coords';
    p2.textContent = line2;

    const p3 = document.createElement('div');
    p3.className = 'reticle-title';
    p3.textContent = line3;

    readoutEl.append(p1, p2, p3);
  }

  function renderReadoutForHover(projected) {
    const category = projected.category || 'space_science';
    const label = CATEGORY_LABELS[category] || category.replace(/_/g, ' ');
    const catColor = categoryColorVar(category);

    readoutEl.className = 'reticle-readout is-hover';
    readoutEl.replaceChildren();

    const row = document.createElement('div');
    row.className = 'reticle-hover-line';

    const dot = document.createElement('span');
    dot.className = 'reticle-hover-dot';
    dot.style.backgroundColor = catColor;

    const text = document.createElement('span');
    text.className = 'reticle-hover-text';
    text.textContent = `${projected.title} · ${label}`;

    row.append(dot, text);
    readoutEl.append(row);
  }

  function rectsOverlap(x, y, w, h, rect) {
    if (!rect || rect.width <= 0 || rect.height <= 0) return false;
    return (
      x < rect.right + 8 &&
      x + w > rect.left - 8 &&
      y < rect.bottom + 8 &&
      y + h > rect.top - 8
    );
  }

  function positionReadout(sx, sy) {
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const margin = 8;
    const rw = reticleEl.offsetWidth || 44;
    const rh = reticleEl.offsetHeight || 44;
    const w = readoutEl.offsetWidth || 210;
    const h = readoutEl.offsetHeight || 56;
    const ringClear = Math.ceil(Math.max(rw, rh) * 0.5) + 6;

    const chatPanel = document.getElementById('chat-panel');
    const panelOpen = Boolean(chatPanel?.classList.contains('is-open'));
    const panelRect = panelOpen ? chatPanel.getBoundingClientRect() : null;
    const sourceCard = document.getElementById('source-card');
    const cardRect =
      sourceCard && !sourceCard.hidden && !sourceCard.classList.contains('is-inline')
        ? sourceCard.getBoundingClientRect()
        : null;

    const minX = margin;
    let maxX = vw - margin;
    if (panelRect && vw > 768 && panelRect.left > minX + w + 24) {
      maxX = Math.min(maxX, panelRect.left - margin);
    }

    const minY = margin;
    let maxY = vh - margin;
    if (panelRect && vw <= 768 && panelRect.top > minY + h + 40) {
      maxY = Math.min(maxY, panelRect.top - margin);
    }

    const fitsRight = sx + ringClear + w <= maxX;
    const fitsLeft = sx - ringClear - w >= minX;
    const preferLeft = sx > minX + (maxX - minX) * 0.56;

    const clampX = (x) => Math.min(Math.max(x, minX), Math.max(minX, maxX - w));
    const clampY = (y) => Math.min(Math.max(y, minY), Math.max(minY, maxY - h));
    const placeAbove = sy > maxY - Math.max(h + 16, 90);
    const sideY = clampY(placeAbove ? sy - h - 12 : sy - h * 0.5);

    const candidates = [];
    if (preferLeft) {
      if (fitsLeft) candidates.push({ x: sx - ringClear - w, y: sideY, ax: 'left', ay: placeAbove ? 'above' : 'below' });
      if (fitsRight) candidates.push({ x: sx + ringClear, y: sideY, ax: 'right', ay: placeAbove ? 'above' : 'below' });
    } else {
      if (fitsRight) candidates.push({ x: sx + ringClear, y: sideY, ax: 'right', ay: placeAbove ? 'above' : 'below' });
      if (fitsLeft) candidates.push({ x: sx - ringClear - w, y: sideY, ax: 'left', ay: placeAbove ? 'above' : 'below' });
    }

    const cx = clampX(sx - w * 0.5);
    const centeredAx = cx + w * 0.5 < sx ? 'left' : 'right';
    const belowY = sy + ringClear;
    const aboveY = sy - ringClear - h;
    if (belowY + h <= maxY) {
      candidates.push({ x: cx, y: belowY, ax: centeredAx, ay: 'below' });
    }
    if (aboveY >= minY) {
      candidates.push({ x: cx, y: aboveY, ax: centeredAx, ay: 'above' });
    }
    if (candidates.length === 0) {
      const useAbove = sy - minY > maxY - sy;
      candidates.push({
        x: cx,
        y: clampY(useAbove ? aboveY : belowY),
        ax: centeredAx,
        ay: useAbove ? 'above' : 'below',
      });
    }

    const chosen =
      candidates.find((c) => !rectsOverlap(c.x, c.y, w, h, cardRect)) || candidates[0];

    readoutEl.dataset.alignX = chosen.ax;
    readoutEl.dataset.alignY = chosen.ay;
    readoutEl.style.left = `${(chosen.x - (sx - rw * 0.5)).toFixed(1)}px`;
    readoutEl.style.right = 'auto';
    readoutEl.style.top = `${(chosen.y - (sy - rh * 0.5)).toFixed(1)}px`;
    readoutEl.style.bottom = 'auto';
    readoutEl.style.transform = 'none';
  }

  function updateConnector(starX, starY, onScreen) {
    if (!activeCiteState || !onScreen) {
      connectorEl.setAttribute('hidden', '');
      connectorEl.hidden = true;
      lastConnectorKey = '';
      return;
    }

    const anchorPt = findVisibleAnchorPoint(activeCiteState.anchorEl);
    if (!anchorPt) {
      connectorEl.setAttribute('hidden', '');
      connectorEl.hidden = true;
      return;
    }

    const d = `M ${starX.toFixed(1)} ${starY.toFixed(1)} L ${anchorPt.x.toFixed(1)} ${anchorPt.y.toFixed(1)}`;
    connectorEl.setAttribute('d', d);
    connectorEl.removeAttribute('hidden');
    connectorEl.hidden = false;

    const key = `${activeCiteState.chunkId}:${activeCiteState.cite || ''}`;
    if (key !== lastConnectorKey) {
      lastConnectorKey = key;
      const len = Math.hypot(anchorPt.x - starX, anchorPt.y - starY);
      if (!isReducedMotion() && len > 1) {
        connectorEl.style.transition = 'none';
        connectorEl.style.strokeDasharray = `${len}`;
        connectorEl.style.strokeDashoffset = `${len}`;
        // Force style flush cleanly before transitioning dashoffset to zero.
        connectorEl.getBoundingClientRect();
        connectorEl.style.transition = 'stroke-dashoffset 300ms cubic-bezier(0.2, 0.8, 0.2, 1)';
        connectorEl.style.strokeDashoffset = '0';
      } else {
        connectorEl.style.transition = 'none';
        connectorEl.style.strokeDasharray = 'none';
        connectorEl.style.strokeDashoffset = '0';
      }
    }
  }

  function updateMarkers(galaxy) {
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const positions = galaxy.getHighlightScreenPositions?.() || [];
    const seen = new Set();

    for (const item of positions) {
      if (item.x < 0 || item.x > vw || item.y < 0 || item.y > vh) continue;
      const key = String(item.chunkId);
      seen.add(key);

      let marker = markerPool.get(key);
      if (!marker) {
        marker = document.createElement('span');
        marker.className = 'star-marker';
        markerPool.set(key, marker);
        markersEl.append(marker);
      }
      marker.textContent = String(item.id);
      marker.style.left = `${(item.x + 10).toFixed(1)}px`;
      marker.style.top = `${(item.y - 10).toFixed(1)}px`;
    }

    for (const [key, marker] of markerPool.entries()) {
      if (!seen.has(key)) {
        marker.remove();
        markerPool.delete(key);
      }
    }
  }

  function renderFrame() {
    const galaxy = getGalaxy?.();
    if (!galaxy || document.documentElement.classList.contains('bare')) {
      markersEl.replaceChildren();
      markerPool.clear();
      reticleEl.hidden = true;
      connectorEl.setAttribute('hidden', '');
      connectorEl.hidden = true;
      return;
    }

    updateMarkers(galaxy);

    const isHoverExplore = hoverChunkId !== null;
    const targetChunkId = isHoverExplore ? hoverChunkId : activeCiteState?.chunkId;
    if (targetChunkId === null || targetChunkId === undefined) {
      reticleEl.hidden = true;
      connectorEl.setAttribute('hidden', '');
      connectorEl.hidden = true;
      lastConnectorKey = '';
      return;
    }

    const projected = galaxy.projectChunk?.(targetChunkId);
    if (!projected || !projected.onScreen) {
      reticleEl.hidden = true;
      connectorEl.setAttribute('hidden', '');
      connectorEl.hidden = true;
      return;
    }

    reticleEl.hidden = false;
    reticleEl.style.left = `${projected.x.toFixed(1)}px`;
    reticleEl.style.top = `${projected.y.toFixed(1)}px`;

    if (isHoverExplore) {
      renderReadoutForHover(projected);
      positionReadout(projected.x, projected.y);
      if (activeCiteState) {
        const citeProj = galaxy.projectChunk?.(activeCiteState.chunkId);
        updateConnector(citeProj?.x || 0, citeProj?.y || 0, Boolean(citeProj?.onScreen));
      } else {
        connectorEl.setAttribute('hidden', '');
        connectorEl.hidden = true;
      }
    } else {
      renderReadoutForCitation(projected);
      positionReadout(projected.x, projected.y);
      updateConnector(projected.x, projected.y, true);
    }
  }

  function tick(now) {
    rafId = 0;
    if (!shouldTick()) return;
    if (now - lastTickAt >= TICK_INTERVAL_MS) {
      lastTickAt = now;
      renderFrame();
    }
    rafId = window.requestAnimationFrame(tick);
  }

  function isPointerOverUi(target) {
    if (!target || typeof target.closest !== 'function') return false;
    return Boolean(
      target.closest(
        '#chat-panel, #hud-corner, .source-card, .ask-form, .ideas-wrap, .waking-banner',
      ),
    );
  }

  function clearHoverStar() {
    window.clearTimeout(hoverDebounceTimer);
    hoverDebounceTimer = null;
    if (hoverChunkId !== null) {
      hoverChunkId = null;
      renderFrame();
      ensureLoop();
    }
  }

  function handlePointerMove(event) {
    if (isCoarsePointer() || event.pointerType === 'touch') return;
    if (isPointerOverUi(event.target)) {
      clearHoverStar();
      return;
    }

    const galaxy = getGalaxy?.();
    if (!galaxy || typeof galaxy.pickNearest !== 'function') return;

    const now = performance.now();
    if (now - lastPointerEventAt < TICK_INTERVAL_MS) return;
    lastPointerEventAt = now;

    const { clientX, clientY } = event;
    window.clearTimeout(hoverDebounceTimer);
    hoverDebounceTimer = window.setTimeout(() => {
      const idx = galaxy.pickNearest(clientX, clientY, 18);
      hoverChunkId = idx >= 0 ? idx : null;
      renderFrame();
      ensureLoop();
    }, HOVER_DEBOUNCE_MS);
  }

  function handleCanvasTap(event) {
    if (!isCoarsePointer() && event.pointerType !== 'touch') return;
    if (isPointerOverUi(event.target)) return;

    const galaxy = getGalaxy?.();
    if (!galaxy || typeof galaxy.pickNearest !== 'function') return;

    const idx = galaxy.pickNearest(event.clientX, event.clientY, 18);
    window.clearTimeout(touchHideTimer);
    if (idx >= 0) {
      hoverChunkId = idx;
      renderFrame();
      ensureLoop();
      touchHideTimer = window.setTimeout(() => {
        hoverChunkId = null;
        renderFrame();
        ensureLoop();
      }, TOUCH_HOLD_MS);
    } else {
      clearHoverStar();
    }
  }

  function handleVisibilityChange() {
    if (document.hidden) {
      stopLoop();
    } else {
      ensureLoop();
    }
  }

  document.addEventListener('pointermove', handlePointerMove, { passive: true });
  document.addEventListener('pointerdown', handleCanvasTap, { passive: true });
  document.addEventListener('pointerleave', clearHoverStar, { passive: true });
  window.addEventListener('blur', clearHoverStar);
  document.addEventListener('visibilitychange', handleVisibilityChange);

  const onSourcesEvent = (event) => {
    turnSources = Array.isArray(event?.detail?.sources) ? event.detail.sources : [];
    lastTickAt = 0;
    renderFrame();
    ensureLoop();
  };

  const onClearEvent = () => {
    turnSources = [];
    activeCiteState = null;
    lastConnectorKey = '';
    clearHoverStar();
    renderFrame();
    stopLoop();
  };

  const onActiveCiteEvent = (event) => {
    const detail = event?.detail;
    if (!detail || detail.chunkId === null || detail.chunkId === undefined) {
      activeCiteState = null;
      lastConnectorKey = '';
    } else {
      activeCiteState = {
        chunkId: Number(detail.chunkId),
        cite: detail.cite,
        anchorEl: detail.anchorEl || null,
      };
    }
    lastTickAt = 0;
    renderFrame();
    ensureLoop();
  };

  window.addEventListener('orbitarium:sources', onSourcesEvent);
  window.addEventListener('orbitarium:clear-highlight', onClearEvent);
  window.addEventListener('orbitarium:active-cite', onActiveCiteEvent);

  return {
    setTurnSources(sources) {
      turnSources = Array.isArray(sources) ? sources : [];
      lastTickAt = 0;
      renderFrame();
      ensureLoop();
    },
    refresh() {
      lastTickAt = 0;
      renderFrame();
      ensureLoop();
    },
    destroy() {
      stopLoop();
      window.clearTimeout(hoverDebounceTimer);
      window.clearTimeout(touchHideTimer);
      document.removeEventListener('pointermove', handlePointerMove);
      document.removeEventListener('pointerdown', handleCanvasTap);
      document.removeEventListener('pointerleave', clearHoverStar);
      window.removeEventListener('blur', clearHoverStar);
      document.removeEventListener('visibilitychange', handleVisibilityChange);
      window.removeEventListener('orbitarium:sources', onSourcesEvent);
      window.removeEventListener('orbitarium:clear-highlight', onClearEvent);
      window.removeEventListener('orbitarium:active-cite', onActiveCiteEvent);
      root.remove();
    },
  };
}
