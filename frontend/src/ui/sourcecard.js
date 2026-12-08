import {
  isAllowedImageUrl,
  isWikipediaArticleUrl,
  placeCard,
} from '../lib/sourcecard.js';

export { isAllowedImageUrl, isWikipediaArticleUrl, placeCard };

const CATEGORY_LABELS = {
  solar_system: 'Solar System',
  stars_galaxies: 'Stars & Galaxies',
  cosmology: 'Cosmology',
  missions: 'Space Missions',
  instruments: 'Instruments',
  space_science: 'Space Science',
};

const AGENCY_LABELS = {
  nasa: 'NASA',
  esa: 'ESA',
  isro: 'ISRO',
  soviet_russian: 'Soviet / Roscosmos',
  multi: 'Multi-agency',
};

const MOBILE_QUERY = '(max-width: 768px)';

function isMobileViewport() {
  return typeof window !== 'undefined' && window.matchMedia(MOBILE_QUERY).matches;
}

function formatYear(year) {
  if (!Number.isInteger(year)) return '';
  return year < 0 ? `${Math.abs(year)} BCE` : String(year);
}

/**
 * Mount the floating (desktop) / inline-sheet (mobile) Source Card controller.
 */
export function mountSourceCard({ onActiveChange } = {}) {
  const card = document.createElement('section');
  card.id = 'source-card';
  card.className = 'source-card';
  card.hidden = true;

  card.innerHTML = `
    <button type="button" class="source-card-close" aria-label="Close source card" hidden>×</button>
    <div class="source-card-media" hidden>
      <img loading="lazy" decoding="async" referrerpolicy="no-referrer" width="320" height="200" alt="" />
    </div>
    <div class="source-card-content">
      <h3 class="source-card-title"></h3>
      <p class="source-card-section"></p>
      <div class="source-card-meta"></div>
      <a class="source-card-link" target="_blank" rel="noopener noreferrer" hidden>Read on Wikipedia</a>
      <p class="source-card-license">Text: Wikipedia, CC BY-SA 4.0. Image: Wikimedia Commons; see the article for its license.</p>
    </div>
  `;

  const closeBtn = card.querySelector('.source-card-close');
  const mediaEl = card.querySelector('.source-card-media');
  const imgEl = card.querySelector('.source-card-media img');
  const titleEl = card.querySelector('.source-card-title');
  const sectionEl = card.querySelector('.source-card-section');
  const metaEl = card.querySelector('.source-card-meta');
  const wikiLinkEl = card.querySelector('.source-card-link');

  imgEl.addEventListener('error', () => {
    mediaEl.hidden = true;
  });

  let isPinned = false;
  let activeCite = null;
  let activeTurnEl = null;
  let currentSource = null;
  let lastTriggerEl = null;
  let currentAnchorEl = null;
  let currentRowEl = null;
  let suppressedPeekEl = null;

  function populateContent(source) {
    titleEl.textContent = source?.title || 'Verified source';
    sectionEl.textContent = source?.section || '';
    sectionEl.hidden = !source?.section;

    const category = String(source?.category || 'space_science');
    const catLabel = CATEGORY_LABELS[category] || category.replace(/_/g, ' ');
    const catVar = CATEGORY_LABELS[category] ? `var(--cat-${category})` : 'var(--accent-cyan)';
    const agencyLabel = source?.agency ? (AGENCY_LABELS[source.agency] || String(source.agency).toUpperCase()) : '';
    const yearLabel = formatYear(source?.year);

    metaEl.replaceChildren();
    const catSpan = document.createElement('span');
    catSpan.className = 'source-card-cat';
    catSpan.style.color = catVar;
    const dot = document.createElement('span');
    dot.className = 'source-card-cat-dot';
    dot.style.backgroundColor = catVar;
    dot.setAttribute('aria-hidden', 'true');
    const catText = document.createElement('span');
    catText.textContent = catLabel;
    catSpan.append(dot, catText);
    metaEl.append(catSpan);

    if (agencyLabel) {
      const agencySpan = document.createElement('span');
      agencySpan.className = 'source-card-tag';
      agencySpan.textContent = agencyLabel;
      metaEl.append(agencySpan);
    }

    if (yearLabel) {
      const yearSpan = document.createElement('span');
      yearSpan.className = 'source-card-tag';
      yearSpan.textContent = `Year: ${yearLabel}`;
      metaEl.append(yearSpan);
    }

    if (isAllowedImageUrl(source?.image_url)) {
      imgEl.alt = source?.title || '';
      imgEl.src = source.image_url;
      mediaEl.hidden = false;
    } else {
      imgEl.removeAttribute('src');
      imgEl.alt = '';
      mediaEl.hidden = true;
    }

    if (isWikipediaArticleUrl(source?.url)) {
      wikiLinkEl.href = source.url;
      wikiLinkEl.hidden = false;
    } else {
      wikiLinkEl.removeAttribute('href');
      wikiLinkEl.hidden = true;
    }
  }

  function clearActiveMarkers() {
    document.querySelectorAll('#chat-panel .cite[aria-pressed="true"]').forEach((btn) => {
      btn.setAttribute('aria-pressed', 'false');
    });
    document.querySelectorAll('#chat-panel .source-item.is-active').forEach((item) => {
      item.classList.remove('is-active');
    });
  }

  function notifyActiveCite() {
    if (!currentSource) {
      onActiveChange?.({ source: null, pinned: false });
      window.dispatchEvent(
        new CustomEvent('orbitarium:active-cite', { detail: null }),
      );
      return;
    }
    const anchorEl =
      currentAnchorEl && currentAnchorEl.isConnected ? currentAnchorEl : currentRowEl;
    onActiveChange?.({ source: currentSource, pinned: isPinned });
    window.dispatchEvent(
      new CustomEvent('orbitarium:active-cite', {
        detail: {
          chunkId: currentSource.chunk_id,
          cite: activeCite,
          anchorEl,
          pinned: isPinned,
        },
      }),
    );
  }

  function positionDesktopCard() {
    if (card.hidden || isMobileViewport()) return;
    const panelEl = document.querySelector('#chat-panel');
    const panelRect = panelEl?.getBoundingClientRect();
    const rowRect = currentRowEl?.getBoundingClientRect();
    const anchorRect =
      rowRect && rowRect.width > 0 && rowRect.height > 0
        ? rowRect
        : currentAnchorEl?.getBoundingClientRect() || { left: 824, top: 200, width: 40, height: 24 };

    const cardWidth = 320;
    const cardHeight = Math.max(180, card.offsetHeight || 280);
    const { left, top } = placeCard(
      anchorRect,
      { width: cardWidth, height: cardHeight },
      { width: window.innerWidth, height: window.innerHeight },
      { panelLeft: panelRect && panelRect.width > 0 ? panelRect.left : null },
    );

    card.style.left = `${left}px`;
    card.style.top = `${top}px`;
  }

  function close({ restoreFocus = false } = {}) {
    const wasPinned = isPinned;
    const returnTarget = lastTriggerEl;

    isPinned = false;
    activeCite = null;
    activeTurnEl = null;
    currentSource = null;
    currentAnchorEl = null;
    currentRowEl = null;
    lastTriggerEl = null;

    card.classList.remove('is-open', 'is-inline');
    card.hidden = true;
    card.removeAttribute('role');
    card.removeAttribute('aria-label');
    closeBtn.hidden = true;
    card.style.left = '';
    card.style.top = '';
    if (card.parentNode) card.remove();

    if (wasPinned) clearActiveMarkers();
    notifyActiveCite();

    if (restoreFocus && wasPinned && returnTarget?.isConnected) {
      suppressedPeekEl = returnTarget;
      returnTarget.focus({ preventScroll: true });
      suppressedPeekEl = null;
    }
  }

  function show({ source, cite, turnEl, anchorEl, sourceRowEl, pinned = false }) {
    if (!source) return;
    if (!pinned && isPinned) return;

    currentSource = source;
    activeCite = Number(cite);
    activeTurnEl = turnEl || null;
    currentAnchorEl = anchorEl || null;
    currentRowEl = sourceRowEl || null;
    isPinned = Boolean(pinned);

    if (pinned) {
      lastTriggerEl = anchorEl || document.activeElement;
      card.setAttribute('role', 'dialog');
      card.setAttribute('aria-label', `Source ${activeCite}: ${source.title || 'Passage'}`);
      closeBtn.hidden = false;
    } else {
      card.removeAttribute('role');
      card.removeAttribute('aria-label');
      closeBtn.hidden = true;
    }

    populateContent(source);

    if (isMobileViewport()) {
      if (!pinned || !currentRowEl) {
        close();
        return;
      }
      card.classList.add('is-inline');
      card.style.left = '';
      card.style.top = '';
      const details = currentRowEl.closest('details.turn-sources');
      if (details) details.open = true;
      currentRowEl.append(card);
      card.hidden = false;
      card.classList.add('is-open');

      window.requestAnimationFrame(() => {
        const turnsBox = document.querySelector('#chat-turns');
        if (turnsBox && card.isConnected) {
          const boxRect = turnsBox.getBoundingClientRect();
          const cardRect = card.getBoundingClientRect();
          if (cardRect.bottom > boxRect.bottom - 8) {
            turnsBox.scrollTop += cardRect.bottom - (boxRect.bottom - 8);
          } else if (cardRect.top < boxRect.top + 8) {
            turnsBox.scrollTop -= (boxRect.top + 8) - cardRect.top;
          }
        }
      });
    } else {
      card.classList.remove('is-inline');
      if (card.parentNode !== document.body) {
        document.body.append(card);
      }
      card.hidden = false;
      positionDesktopCard();
      window.requestAnimationFrame(() => {
        positionDesktopCard();
        card.classList.add('is-open');
      });
    }

    notifyActiveCite();
  }

  closeBtn.addEventListener('click', (event) => {
    event.stopPropagation();
    close({ restoreFocus: true });
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && !card.hidden) {
      event.preventDefault();
      event.stopImmediatePropagation();
      close({ restoreFocus: isPinned });
    }
  });

  document.addEventListener('click', (event) => {
    if (!isPinned || card.hidden) return;
    if (card.contains(event.target)) return;
    if (event.target.closest('.cite[data-cite], .source-item[data-cite]')) return;
    close({ restoreFocus: false });
  });

  window.addEventListener(
    'resize',
    () => {
      if (!card.hidden && !isMobileViewport()) positionDesktopCard();
    },
    { passive: true },
  );

  const onCiteEvent = (event) => {
    const detail = event?.detail;
    if (!detail?.source) return;
    const cite = Number(detail.cite ?? detail.source.id ?? 1);
    const turnEl =
      detail.turnEl ||
      detail.anchorEl?.closest?.('.turn') ||
      document.querySelector('#chat-turns .turn:last-child');
    const sourceRowEl =
      detail.sourceRowEl ||
      turnEl?.querySelector?.(`.source-item[data-cite="${cite}"]`) ||
      null;
    const anchorEl =
      detail.anchorEl ||
      turnEl?.querySelector?.(`.cite[data-cite="${cite}"]`) ||
      sourceRowEl?.querySelector?.('.source-badge') ||
      null;
    show({
      source: detail.source,
      cite,
      turnEl,
      anchorEl,
      sourceRowEl,
      pinned: true,
    });
  };

  window.addEventListener('orbitarium:cite', onCiteEvent);

  return {
    peek(params) {
      if (suppressedPeekEl && params?.anchorEl === suppressedPeekEl) return;
      show({ ...params, pinned: false });
    },
    hidePeek() {
      if (!isPinned && !card.hidden) close({ restoreFocus: false });
    },
    pin(params) {
      show({ ...params, pinned: true });
    },
    close,
    isPinned: () => isPinned && !card.hidden,
    getActiveCite: () => (card.hidden ? null : { cite: activeCite, turnEl: activeTurnEl }),
    destroy() {
      window.removeEventListener('orbitarium:cite', onCiteEvent);
      close({ restoreFocus: false });
    },
  };
}
