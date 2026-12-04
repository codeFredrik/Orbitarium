const state = {
  mode: 'probing', // 'probing' | 'live' | 'demo' | 'waking'
  apiBase: '',
  explicitApi: false,
  turns: [],
  history: [],
  streaming: false,
  chatOpen: false,
  offlineGemini: false,
  wakingFeedback: '',
};

const listeners = new Set();

function syncDocumentDataset(current) {
  if (typeof document === 'undefined') return;
  const root = document.documentElement;
  if (current.chatOpen) {
    if (current.streaming) {
      root.dataset.chat = 'streaming';
    } else {
      root.dataset.chat = 'done';
    }
    return;
  }

  if (current.mode === 'waking') {
    root.dataset.chat = 'waking';
  } else if (current.mode === 'probing') {
    root.dataset.chat = 'probing';
  } else {
    root.dataset.chat = 'idle';
  }
}

export function getState() {
  return state;
}

export function setState(patch) {
  Object.assign(state, patch);
  syncDocumentDataset(state);
  const snapshot = { ...state };
  listeners.forEach((listener) => {
    listener(snapshot);
  });
  return snapshot;
}

export function subscribe(listener) {
  listeners.add(listener);
  listener({ ...state });
  return () => listeners.delete(listener);
}

syncDocumentDataset(state);
