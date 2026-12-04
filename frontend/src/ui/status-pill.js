import { getState, subscribe } from '../state.js';

const MODE_LABELS = {
  probing: 'Checking archive…',
  live: 'Live archive',
  demo: 'Demo archive',
  waking: 'Waking observatory…',
};

function formatHost(apiBase) {
  if (!apiBase) return 'remote observatory';
  try {
    return new URL(apiBase, window.location.origin).host;
  } catch {
    return apiBase;
  }
}

function noteTextForState(snapshot) {
  switch (snapshot.mode) {
    case 'live':
      return snapshot.offlineGemini
        ? 'Live archive is reachable, running in extractive excerpts-only mode without Gemini.'
        : 'Connected to the live Orbitarium archive. Answers synthesize from verified NASA, ESA, and encyclopedic passages.';
    case 'waking':
      return `Waking observatory at ${formatHost(snapshot.apiBase)}… Checking every 15s (up to 90s).`;
    case 'demo':
      return 'Offline demo archive active. Replays curated recorded missions and astronomy answers; connect a live backend with ?api= to query anything.';
    default:
      return 'Checking whether a live Orbitarium backend is reachable from this page.';
  }
}

/**
 * Mount top-left HUD wordmark reset button, connection status pill, and explanatory note.
 */
export function mountStatusPill({ onHomeReset, onSwitchToDemo } = {}) {
  const hud = document.createElement('div');
  hud.id = 'hud-corner';
  hud.className = 'hud-corner';
  hud.innerHTML = `
    <button id="hud-home" class="hud-home" type="button" aria-label="Return to Orbitarium home" hidden>
      Orbitarium
    </button>
    <div class="status-pill-wrap">
      <button
        id="status-pill"
        class="status-pill"
        type="button"
        aria-expanded="false"
        aria-controls="status-note"
        data-mode="probing"
      >
        <span class="status-dot" aria-hidden="true"></span>
        <span class="status-label">Checking archive…</span>
      </button>
      <div id="status-note" class="status-note" role="note" hidden>
        <p id="status-note-text" class="status-note-text"></p>
        <button id="status-demo-fallback" class="status-note-action" type="button" hidden>
          Use demo archive instead
        </button>
      </div>
    </div>
  `;

  document.body.prepend(hud);

  const homeBtn = hud.querySelector('#hud-home');
  const pill = hud.querySelector('#status-pill');
  const pillLabel = hud.querySelector('.status-label');
  const note = hud.querySelector('#status-note');
  const noteText = hud.querySelector('#status-note-text');
  const demoFallbackBtn = hud.querySelector('#status-demo-fallback');
  const pillWrap = hud.querySelector('.status-pill-wrap');

  function closeNote(restoreFocus = false) {
    if (note.hidden) return;
    note.hidden = true;
    pill.setAttribute('aria-expanded', 'false');
    if (restoreFocus) pill.focus({ preventScroll: true });
  }

  pill.addEventListener('click', () => {
    const opening = note.hidden;
    note.hidden = !opening;
    pill.setAttribute('aria-expanded', opening ? 'true' : 'false');
  });

  homeBtn.addEventListener('click', () => {
    closeNote(false);
    onHomeReset?.();
  });

  demoFallbackBtn.addEventListener('click', () => {
    closeNote(false);
    onSwitchToDemo?.();
  });

  document.addEventListener('click', (event) => {
    if (!note.hidden && !pillWrap.contains(event.target)) {
      closeNote(false);
    }
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && !note.hidden) {
      event.stopImmediatePropagation();
      event.preventDefault();
      closeNote(true);
    }
  });

  const unsubscribe = subscribe((snapshot) => {
    pill.dataset.mode = snapshot.mode;
    pillLabel.textContent = MODE_LABELS[snapshot.mode] || MODE_LABELS.demo;
    noteText.textContent = noteTextForState(snapshot);
    demoFallbackBtn.hidden = snapshot.mode !== 'waking';
    homeBtn.hidden = !snapshot.chatOpen;
    if (snapshot.mode !== getState().mode) {
      pill.dataset.mode = getState().mode;
    }
  });

  return {
    el: hud,
    openNote() {
      note.hidden = false;
      pill.setAttribute('aria-expanded', 'true');
    },
    closeNote,
    destroy() {
      unsubscribe();
      hud.remove();
    },
  };
}
