import './styles/tokens.css';
import './styles/base.css';
import './styles/components.css';

import '@fontsource/dm-serif-display/latin-400.css';
import '@fontsource/ibm-plex-sans/latin-400.css';
import '@fontsource/ibm-plex-sans/latin-600.css';
import '@fontsource/jetbrains-mono/latin-400.css';

import { mountLanding } from './landing.js';
import { supportsWebGL } from './scene/webgl.js';

const params = new URLSearchParams(location.search);
if (params.has('bare')) {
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
        if (params.has('debug')) {
          window.__galaxy = galaxy;
        }
        galaxy.start();
      } catch (error) {
        document.documentElement.classList.add('no-webgl');
        document.documentElement.dataset.galaxy = 'fallback';
        console.warn('[Orbitarium] Galaxy unavailable; showing the static observatory.', error);
      }
    });
  });
});
