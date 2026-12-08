import './styles/tokens.css';
import './styles/base.css';
import './styles/components.css';
import './styles/chat.css';

import '@fontsource/dm-serif-display/latin-400.css';
import '@fontsource/ibm-plex-sans/latin-400.css';
import '@fontsource/ibm-plex-sans/latin-600.css';
import '@fontsource/jetbrains-mono/latin-400.css';

import { checkHealth, isExplicitApi, resolveApiBase } from './api.js';
import { mountLanding } from './landing.js';
import { supportsWebGL } from './scene/webgl.js';
import { getState, setState, subscribe } from './state.js';
import { mountStatusPill } from './ui/status-pill.js';

const params = new URLSearchParams(location.search);
const isBare = params.has('bare');
if (isBare) {
  document.documentElement.classList.add('bare');
}

const dataUrl = (file) => `${import.meta.env.BASE_URL}data/${file}`;
const idle = window.requestIdleCallback || ((callback) => window.setTimeout(callback, 80));

// Paint the usable landing shell before waiting for either static payload.
mountLanding(null);

const topicsPromise = fetch(dataUrl('topics.json'))
  .then((response) => {
    if (!response.ok) throw new Error(`topics.json returned ${response.status}`);
    return response.json();
  })
  .catch(() => null);

const mapPromise = fetch(dataUrl('map.json'))
  .then((response) => {
    if (!response.ok) throw new Error(`map.json returned ${response.status}`);
    return response.json();
  })
  .catch(() => null);

const topics = await topicsPromise;
mountLanding(topics);

const apiBase = resolveApiBase();
const explicitApi = isExplicitApi();
const isDemoOnly =
  import.meta.env.VITE_DEMO_ONLY === '1' ||
  import.meta.env.VITE_DEMO_ONLY === 'true';
setState({ apiBase, explicitApi, mode: 'probing' });

const wakingBanner = document.querySelector('#waking-banner');
const wakingFeedback = document.querySelector('#waking-feedback');

subscribe((snapshot) => {
  if (wakingBanner && !isBare) {
    wakingBanner.hidden = snapshot.mode !== 'waking' || snapshot.chatOpen;
    if (wakingFeedback) {
      wakingFeedback.textContent = snapshot.wakingFeedback || '';
    }
  }
});

let wakeTimer = null;
function stopWakePolling() {
  if (wakeTimer) {
    window.clearInterval(wakeTimer);
    wakeTimer = null;
  }
}

function startWakePolling() {
  stopWakePolling();
  const startedAt = Date.now();
  wakeTimer = window.setInterval(async () => {
    const health = await checkHealth(apiBase, 2500);
    if (getState().mode !== 'waking') {
      stopWakePolling();
      return;
    }
    if (health.ok) {
      stopWakePolling();
      setState({
        mode: 'live',
        offlineGemini: Boolean(
          health.data?.gemini_configured === false || health.data?.offline_dev_mode,
        ),
        wakingFeedback: '',
      });
      return;
    }
    if (Date.now() - startedAt >= 90000) {
      stopWakePolling();
      setState({ mode: 'demo', wakingFeedback: '' });
    }
  }, 15000);
}

const probePromise = (async () => {
  if (isBare || (isDemoOnly && !explicitApi)) {
    setState({ mode: 'demo', wakingFeedback: '' });
    return;
  }
  const health = await checkHealth(apiBase, 2500);
  if (health.ok) {
    setState({
      mode: 'live',
      offlineGemini: Boolean(
        health.data?.gemini_configured === false || health.data?.offline_dev_mode,
      ),
      wakingFeedback: '',
    });
  } else if (explicitApi) {
    setState({ mode: 'waking', wakingFeedback: '' });
    startWakePolling();
  } else {
    setState({ mode: 'demo', wakingFeedback: '' });
  }
})();

let chatControllerPromise = null;
function loadChatController() {
  if (!chatControllerPromise) {
    chatControllerPromise = import('./ui/chat.js').then(({ mountChat }) =>
      mountChat({
        ensureBackendReady: async () => {
          if (getState().mode === 'probing') {
            await probePromise;
          }
        },
      }),
    );
  }
  return chatControllerPromise;
}

if (!isBare) {
  mountStatusPill({
    onHomeReset: async () => {
      const controller = chatControllerPromise ? await chatControllerPromise : null;
      if (controller) controller.resetToLanding();
      else {
        document.documentElement.classList.remove('chatting');
        setState({ chatOpen: false });
        document.querySelector('#ask-input')?.focus({ preventScroll: true });
      }
    },
    onSwitchToDemo: () => {
      stopWakePolling();
      setState({ mode: 'demo', wakingFeedback: '' });
    },
  });

  window.addEventListener('orbitarium:ask', async (event) => {
    const question = String(event?.detail?.question || '').trim();
    if (!question) return;

    if (getState().mode === 'probing') {
      await probePromise;
    }

    if (getState().mode === 'waking') {
      setState({ wakingFeedback: 'Still connecting…' });
      return;
    }

    const controller = await loadChatController();
    controller.askQuestion(question);
  });
}

let galaxyRef = null;
let starLayerRef = null;
let pendingSources = null;
let panelOpeningPromise = Promise.resolve();
let glideGen = 0;

function currentPanelWidthPx() {
  if (window.innerWidth <= 768) return 0;
  const panelEl = document.querySelector('#chat-panel');
  if (!panelEl || panelEl.hidden) return 0;
  const rect = panelEl.getBoundingClientRect();
  return rect.width > 0 ? Math.max(0, window.innerWidth - rect.left) : 456;
}

window.addEventListener('orbitarium:panel-opening', (event) => {
  const panel = event?.detail?.panel;
  if (!panel || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    panelOpeningPromise = Promise.resolve();
    return;
  }
  panelOpeningPromise = new Promise((resolve) => {
    let settled = false;
    const finish = () => {
      if (settled) return;
      settled = true;
      panel.removeEventListener('transitionend', onEnd);
      resolve();
    };
    const onEnd = (e) => {
      if (e.target === panel) finish();
    };
    panel.addEventListener('transitionend', onEnd);
    window.setTimeout(finish, 320);
  });
});

window.addEventListener('orbitarium:sources', async (event) => {
  const sources =
    Array.isArray(event?.detail?.sources) && event.detail.sources.length > 0
      ? event.detail.sources
      : Array.isArray(event?.detail?.chunkIds)
        ? event.detail.chunkIds
        : [];
  pendingSources = sources;
  const gen = ++glideGen;

  if (galaxyRef && typeof galaxyRef.setHighlight === 'function') {
    try {
      galaxyRef.setHighlight(sources);
      starLayerRef?.refresh();
    } catch (error) {
      console.warn('[Orbitarium] Failed to highlight galaxy sources:', error);
    }
  }

  await panelOpeningPromise;
  if (gen !== glideGen || !getState().chatOpen || !galaxyRef) return;
  if (typeof galaxyRef.glideToHighlight === 'function') {
    try {
      galaxyRef.glideToHighlight({ panelWidthPx: currentPanelWidthPx() });
      starLayerRef?.refresh();
    } catch (error) {
      console.warn('[Orbitarium] Failed to glide to galaxy sources:', error);
    }
  }
});

window.addEventListener('orbitarium:clear-highlight', () => {
  glideGen += 1;
  pendingSources = null;
  if (galaxyRef) {
    try {
      galaxyRef.clearHighlight?.();
      galaxyRef.resetCamera?.();
    } catch (error) {
      console.warn('[Orbitarium] Failed to clear galaxy highlight:', error);
    }
  }
});

window.addEventListener('orbitarium:pin-star', (event) => {
  if (galaxyRef && typeof galaxyRef.setPinned === 'function') {
    try {
      galaxyRef.setPinned(event?.detail?.chunkId ?? null);
      starLayerRef?.refresh();
    } catch (error) {
      console.warn('[Orbitarium] Failed to pin galaxy star:', error);
    }
  }
});

function handlePanelLayoutChange() {
  if (
    !getState().chatOpen ||
    !pendingSources ||
    pendingSources.length === 0 ||
    !galaxyRef ||
    galaxyRef.hasUserTouchedCamera?.()
  ) {
    return;
  }
  galaxyRef.glideToHighlight?.({
    panelWidthPx: currentPanelWidthPx(),
    immediate: true,
  });
  starLayerRef?.refresh();
}

window.addEventListener('resize', handlePanelLayoutChange, { passive: true });
window.addEventListener('orbitarium:panel-resize', handlePanelLayoutChange);

// Give the tagline, ask field, and ideas toggle a rendering opportunity before
// the dynamic import pulls Three.js into its own async chunk.
requestAnimationFrame(() => {
  requestAnimationFrame(() => {
    idle(async () => {
      if (!supportsWebGL()) {
        document.documentElement.classList.add('no-webgl');
        document.documentElement.dataset.galaxy = 'fallback';
        return;
      }

      try {
        const map = await mapPromise;
        const { createGalaxy, mountStarLayer } = await import('./scene/galaxy.js');
        const canvas = document.querySelector('#galaxy-canvas');
        const galaxy = createGalaxy(canvas, map);
        galaxyRef = galaxy;
        if (params.has('debug')) {
          window.__galaxy = galaxy;
        }
        if (!isBare) {
          starLayerRef = mountStarLayer({ getGalaxy: () => galaxyRef });
        }
        galaxy.start();
        if (pendingSources && pendingSources.length > 0) {
          galaxy.setHighlight(pendingSources);
          starLayerRef?.setTurnSources?.(pendingSources);
          galaxy.glideToHighlight?.({ panelWidthPx: currentPanelWidthPx() });
          starLayerRef?.refresh();
        }
      } catch (error) {
        document.documentElement.classList.add('no-webgl');
        document.documentElement.dataset.galaxy = 'fallback';
        console.warn('[Orbitarium] Galaxy unavailable; showing the static observatory.', error);
      }
    });
  });
});
