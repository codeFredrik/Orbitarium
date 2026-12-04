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
  if (isBare) {
    setState({ mode: 'demo' });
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
let pendingHighlightIds = null;

window.addEventListener('orbitarium:sources', (event) => {
  const chunkIds = Array.isArray(event?.detail?.chunkIds) ? event.detail.chunkIds : [];
  pendingHighlightIds = chunkIds;
  if (galaxyRef && typeof galaxyRef.setHighlight === 'function') {
    try {
      galaxyRef.setHighlight(chunkIds);
    } catch (error) {
      console.warn('[Orbitarium] Failed to highlight galaxy sources:', error);
    }
  }
});

window.addEventListener('orbitarium:clear-highlight', () => {
  pendingHighlightIds = null;
  if (galaxyRef && typeof galaxyRef.clearHighlight === 'function') {
    try {
      galaxyRef.clearHighlight();
    } catch (error) {
      console.warn('[Orbitarium] Failed to clear galaxy highlight:', error);
    }
  }
});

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
        const { createGalaxy } = await import('./scene/galaxy.js');
        const canvas = document.querySelector('#galaxy-canvas');
        const galaxy = createGalaxy(canvas, map);
        galaxyRef = galaxy;
        if (params.has('debug')) {
          window.__galaxy = galaxy;
        }
        galaxy.start();
        if (pendingHighlightIds && pendingHighlightIds.length > 0) {
          galaxy.setHighlight(pendingHighlightIds);
        }
      } catch (error) {
        document.documentElement.classList.add('no-webgl');
        document.documentElement.dataset.galaxy = 'fallback';
        console.warn('[Orbitarium] Galaxy unavailable; showing the static observatory.', error);
      }
    });
  });
});
