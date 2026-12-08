import { matchRecording, replayRecording } from '../lib/demo.js';
import { renderAnswer } from '../lib/markdown.js';
import { getState, setState } from '../state.js';
import { mountSourceCard } from './sourcecard.js';

let apiModule = null;
let apiModulePromise = null;

function loadApiModule() {
  if (!apiModulePromise) {
    apiModulePromise = import('../api.js').then((mod) => {
      apiModule = mod;
      return mod;
    });
  }
  return apiModulePromise;
}

const REFUSAL_STATUSES = new Set([
  'refused_off_topic',
  'ungrounded_rejected',
  'entity_check',
  'refused',
]);

let sourcesBlockCounter = 0;

/**
 * Partition returned sources into those cited inline as `[n]` in the answer text
 * and the remaining uncited sources, preserving returned order.
 */
export function splitCitedSources(sources, answerText = '') {
  if (!Array.isArray(sources) || sources.length === 0) {
    return { cited: [], uncited: [] };
  }

  const citedIndices = new Set();
  const text = String(answerText ?? '');
  const pattern = /\[(\d{1,2})\]/g;
  let match;
  while ((match = pattern.exec(text)) !== null) {
    const num = Number(match[1]);
    if (!Number.isInteger(num) || num < 1) continue;
    let idx = sources.findIndex((item) => Number(item?.id) === num);
    if (idx < 0 && num <= sources.length) {
      idx = num - 1;
    }
    if (idx >= 0 && idx < sources.length) {
      citedIndices.add(idx);
    }
  }

  const cited = [];
  const uncited = [];
  sources.forEach((source, index) => {
    if (citedIndices.has(index)) {
      cited.push(source);
    } else {
      uncited.push(source);
    }
  });
  return { cited, uncited };
}

const CATEGORY_LABELS = {
  solar_system: 'Solar System',
  stars_galaxies: 'Stars & Galaxies',
  cosmology: 'Cosmology',
  missions: 'Space Missions',
  instruments: 'Instruments',
  space_science: 'Space Science',
};

const SNAP_HEIGHTS_VH = [32, 62, 88];
const MOBILE_QUERY = '(max-width: 768px)';
const REDUCED_MOTION_QUERY = '(prefers-reduced-motion: reduce)';

function isReducedMotion() {
  return typeof window !== 'undefined' && window.matchMedia(REDUCED_MOTION_QUERY).matches;
}

function isMobileViewport() {
  return typeof window !== 'undefined' && window.matchMedia(MOBILE_QUERY).matches;
}

function isWikipediaUrl(url) {
  return typeof url === 'string' && url.startsWith('https://en.wikipedia.org/');
}

function formatYear(year) {
  if (!Number.isInteger(year)) return '';
  return year < 0 ? `${Math.abs(year)} BCE` : String(year);
}

function formatAgency(agency) {
  if (!agency) return '';
  const map = {
    nasa: 'NASA',
    esa: 'ESA',
    isro: 'ISRO',
    soviet_russian: 'Soviet / Roscosmos',
    multi: 'Multi-agency',
  };
  return map[agency] || String(agency).toUpperCase();
}

function nearestSnap(vh) {
  return SNAP_HEIGHTS_VH.reduce((best, candidate) =>
    Math.abs(candidate - vh) < Math.abs(best - vh) ? candidate : best,
  );
}

function createTurnElements(question) {
  const article = document.createElement('article');
  article.className = 'turn';

  const heading = document.createElement('h2');
  heading.className = 'turn-question';
  heading.textContent = question;

  const statusLine = document.createElement('p');
  statusLine.className = 'turn-status';
  statusLine.innerHTML =
    '<span class="orbit-spinner" aria-hidden="true"><i></i><i></i><i></i></span>' +
    '<span class="turn-status-text">Consulting the observatory archives…</span>';

  const answerEl = document.createElement('div');
  answerEl.className = 'turn-answer';
  answerEl.setAttribute('aria-busy', 'true');

  const extrasEl = document.createElement('div');
  extrasEl.className = 'turn-extras';

  article.append(heading, statusLine, answerEl, extrasEl);
  return { article, statusLine, statusTextEl: statusLine.querySelector('.turn-status-text'), answerEl, extrasEl };
}

function buildSourceRow(source, displayIndex) {
  const num = Number.isInteger(Number(source?.id)) ? Number(source.id) : displayIndex + 1;
  const category = String(source?.category || 'space_science');
  const catLabel = CATEGORY_LABELS[category] || category.replace(/_/g, ' ');
  const catColor = CATEGORY_LABELS[category] ? `var(--cat-${category})` : 'var(--accent-cyan)';

  const li = document.createElement('li');
  li.className = 'source-item';
  li.dataset.cite = String(num);
  li.style.setProperty('--source-cat-color', catColor);

  const badge = document.createElement('button');
  badge.type = 'button';
  badge.className = 'source-badge';
  badge.dataset.cite = String(num);
  badge.setAttribute('aria-label', `Highlight source ${num}: ${source?.title || 'Passage'}`);
  badge.textContent = String(num);

  const body = document.createElement('div');
  body.className = 'source-body';

  const titleLine = document.createElement('div');
  titleLine.className = 'source-title-line';
  if (isWikipediaUrl(source?.url)) {
    const link = document.createElement('a');
    link.className = 'source-link';
    link.href = source.url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    link.textContent = source.title || `Source ${num}`;
    titleLine.append(link);
  } else {
    const titleSpan = document.createElement('span');
    titleSpan.className = 'source-title-text';
    titleSpan.textContent = source?.title || `Source ${num}`;
    titleLine.append(titleSpan);
  }

  if (source?.section) {
    const sec = document.createElement('span');
    sec.className = 'source-section';
    sec.textContent = ` · ${source.section}`;
    titleLine.append(sec);
  }

  const meta = document.createElement('div');
  meta.className = 'source-meta';

  const catWrap = document.createElement('span');
  catWrap.className = 'source-cat';
  const dot = document.createElement('span');
  dot.className = 'source-cat-dot';
  dot.setAttribute('aria-hidden', 'true');
  const catText = document.createElement('span');
  catText.textContent = catLabel;
  catWrap.append(dot, catText);
  meta.append(catWrap);

  const agencyLabel = formatAgency(source?.agency);
  if (agencyLabel) {
    const agencySpan = document.createElement('span');
    agencySpan.className = 'source-tag';
    agencySpan.textContent = agencyLabel;
    meta.append(agencySpan);
  }

  const yearLabel = formatYear(source?.year);
  if (yearLabel) {
    const yearSpan = document.createElement('span');
    yearSpan.className = 'source-tag';
    yearSpan.textContent = yearLabel;
    meta.append(yearSpan);
  }

  body.append(titleLine, meta);
  li.append(badge, body);
  return li;
}

function buildSourceListElement(allSources, items, { id = '', className = 'sources-list', hidden = false } = {}) {
  const list = document.createElement('ol');
  list.className = className;
  if (id) list.id = id;
  if (hidden) list.hidden = true;
  for (const source of items) {
    const originalIndex = allSources.indexOf(source);
    list.append(buildSourceRow(source, originalIndex >= 0 ? originalIndex : 0));
  }
  return list;
}

function buildSourceHeading(text) {
  const heading = document.createElement('div');
  heading.className = 'sources-group-heading';
  heading.textContent = text;
  return heading;
}

function renderSourcesBlock(
  extrasEl,
  sources,
  { answerText = '', isRefusal = false, uncitedExpanded = false, listId = '', onToggleUncited } = {},
) {
  extrasEl.querySelector('.turn-sources')?.remove();
  if (isRefusal || !Array.isArray(sources) || sources.length === 0) return;

  const { cited, uncited } = splitCitedSources(sources, answerText);

  const details = document.createElement('details');
  details.className = 'turn-sources';
  details.open = true;

  const summary = document.createElement('summary');
  summary.className = 'sources-summary';
  summary.textContent = `Sources (${sources.length})`;

  const body = document.createElement('div');
  body.className = 'sources-body';

  if (cited.length > 0) {
    const citedGroup = document.createElement('div');
    citedGroup.className = 'sources-group sources-group-cited';
    citedGroup.append(
      buildSourceHeading('Cited'),
      buildSourceListElement(sources, cited),
    );
    body.append(citedGroup);

    if (uncited.length > 0) {
      const uncitedGroup = document.createElement('div');
      uncitedGroup.className = 'sources-group sources-group-uncited';

      const targetId = listId || `sources-uncited-${++sourcesBlockCounter}`;
      const expanded = Boolean(uncitedExpanded);
      const toggle = document.createElement('button');
      toggle.type = 'button';
      toggle.className = 'sources-disclosure';
      toggle.setAttribute('aria-expanded', String(expanded));
      toggle.setAttribute('aria-controls', targetId);
      toggle.textContent = `Also retrieved (${uncited.length})`;

      const uncitedList = buildSourceListElement(sources, uncited, {
        id: targetId,
        className: 'sources-list sources-list-uncited',
        hidden: !expanded,
      });

      toggle.addEventListener('click', () => {
        const nextExpanded = toggle.getAttribute('aria-expanded') !== 'true';
        toggle.setAttribute('aria-expanded', String(nextExpanded));
        uncitedList.hidden = !nextExpanded;
        onToggleUncited?.(nextExpanded);
      });

      uncitedGroup.append(toggle, uncitedList);
      body.append(uncitedGroup);
    }
  } else {
    const retrievedGroup = document.createElement('div');
    retrievedGroup.className = 'sources-group sources-group-retrieved';
    retrievedGroup.append(
      buildSourceHeading('Retrieved'),
      buildSourceListElement(sources, uncited),
    );
    body.append(retrievedGroup);
  }

  details.append(summary, body);
  extrasEl.prepend(details);
}

/**
 * Mount the Orbitarium chat drawer/sheet and streaming turn controller.
 */
export function mountChat({ ensureBackendReady } = {}) {
  loadApiModule();
  const panel = document.createElement('aside');
  panel.id = 'chat-panel';
  panel.className = 'chat-panel';
  panel.setAttribute('role', 'region');
  panel.setAttribute('aria-label', 'Observatory answers');
  panel.hidden = true;

  panel.innerHTML = `
    <button type="button" class="sheet-handle" aria-label="Resize answer panel">
      <span class="sheet-handle-bar" aria-hidden="true"></span>
    </button>
    <header class="chat-header">
      <div class="chat-header-info">
        <span class="chat-eyebrow">OBSERVATORY LOG</span>
      </div>
      <div class="chat-header-actions">
        <button id="chat-reset" class="chat-header-btn" type="button">New inquiry</button>
        <button id="chat-close" class="chat-close" type="button" aria-label="Close answers">×</button>
      </div>
    </header>
    <div id="chat-turns" class="chat-turns" tabindex="-1"></div>
    <footer class="chat-footer">
      <form id="followup-form" class="followup-form" autocomplete="off">
        <label class="sr-only" for="followup-input">Ask a follow-up question</label>
        <input
          id="followup-input"
          name="question"
          type="text"
          maxlength="500"
          placeholder="Ask a follow-up…"
        />
        <button id="followup-submit" class="followup-submit" type="submit" aria-label="Send follow-up">
          <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
            <path d="M4.75 12h14.5M13 5.75 19.25 12 13 18.25" />
          </svg>
        </button>
        <button id="followup-stop" class="followup-stop" type="button" hidden>Stop</button>
      </form>
    </footer>
  `;

  const liveRegion = document.createElement('div');
  liveRegion.id = 'chat-live';
  liveRegion.className = 'sr-only';
  liveRegion.setAttribute('role', 'status');
  liveRegion.setAttribute('aria-live', 'polite');

  document.body.append(panel, liveRegion);

  const turnsEl = panel.querySelector('#chat-turns');
  const handleBtn = panel.querySelector('.sheet-handle');
  const resetBtn = panel.querySelector('#chat-reset');
  const closeBtn = panel.querySelector('#chat-close');
  const followupForm = panel.querySelector('#followup-form');
  const followupInput = panel.querySelector('#followup-input');
  const followupSubmit = panel.querySelector('#followup-submit');
  const followupStop = panel.querySelector('#followup-stop');

  let activeAbort = null;
  let sheetHeightVh = 62;
  let hideTimer = null;
  let hoverPeekTimer = null;

  // Mount Source Card before chat Escape listener so Esc closes a pinned card first.
  const sourceCard = mountSourceCard({
    onActiveChange: ({ source, pinned }) => {
      window.dispatchEvent(
        new CustomEvent('orbitarium:pin-star', {
          detail: { chunkId: pinned && source ? source.chunk_id : null },
        }),
      );
    },
  });

  function announce(text) {
    liveRegion.textContent = '';
    window.requestAnimationFrame(() => {
      liveRegion.textContent = text;
    });
  }

  function applySheetSnap(vh, { notify = false } = {}) {
    sheetHeightVh = vh;
    if (isMobileViewport()) {
      panel.style.height = `${vh}svh`;
    } else {
      panel.style.height = '';
    }
    if (notify) {
      window.dispatchEvent(new CustomEvent('orbitarium:panel-resize'));
    }
  }

  function setStreamingControls(streaming) {
    followupSubmit.hidden = streaming;
    followupStop.hidden = !streaming;
    followupInput.disabled = streaming;
  }

  function clearGalaxyHighlights() {
    window.dispatchEvent(new CustomEvent('orbitarium:clear-highlight'));
  }

  function emitSourcesHighlight(sources) {
    const chunkIds = (sources || [])
      .map((s) => Number(s?.chunk_id))
      .filter((id) => Number.isInteger(id));
    if (chunkIds.length > 0) {
      window.dispatchEvent(
        new CustomEvent('orbitarium:sources', { detail: { chunkIds, sources } }),
      );
    } else {
      clearGalaxyHighlights();
    }
  }

  function openPanel() {
    window.clearTimeout(hideTimer);
    hideTimer = null;
    if (!panel.hidden) {
      document.documentElement.classList.add('chatting');
      return;
    }
    panel.hidden = false;
    applySheetSnap(sheetHeightVh);
    window.dispatchEvent(new CustomEvent('orbitarium:panel-opening', { detail: { panel } }));
    window.requestAnimationFrame(() => {
      document.documentElement.classList.add('chatting');
    });
  }

  function abortActiveStream() {
    if (activeAbort) {
      activeAbort.abort();
      activeAbort = null;
    }
  }

  function closeChat({ restoreFocus = true, clearHistory = false } = {}) {
    window.clearTimeout(hideTimer);
    window.clearTimeout(hoverPeekTimer);
    hoverPeekTimer = null;
    sourceCard.close({ restoreFocus: false });
    abortActiveStream();
    setStreamingControls(false);
    document.documentElement.classList.remove('chatting');
    clearGalaxyHighlights();

    if (clearHistory) {
      turnsEl.replaceChildren();
      setState({ turns: [], history: [], streaming: false, chatOpen: false });
    } else {
      setState({ streaming: false, chatOpen: false });
    }

    const hidePanel = () => {
      if (!getState().chatOpen) {
        panel.hidden = true;
      }
    };
    if (isReducedMotion()) {
      hidePanel();
    } else {
      hideTimer = window.setTimeout(hidePanel, 240);
    }

    if (restoreFocus) {
      document.querySelector('#ask-input')?.focus({ preventScroll: true });
    }
  }

  function appendStateNote(extrasEl, { variant, title, text, buttons = [] }) {
    const card = document.createElement('div');
    card.className = `turn-note is-${variant}`;

    if (title) {
      const heading = document.createElement('p');
      heading.className = 'turn-note-title';
      heading.textContent = title;
      card.append(heading);
    }

    const body = document.createElement('p');
    body.className = 'turn-note-text';
    body.textContent = text;
    card.append(body);

    if (buttons.length > 0) {
      const actions = document.createElement('div');
      actions.className = 'turn-note-actions';
      for (const spec of buttons) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = `turn-note-btn${spec.primary ? ' is-primary' : ''}`;
        btn.textContent = spec.label;
        btn.addEventListener('click', spec.onClick);
        actions.append(btn);
      }
      card.append(actions);
    }

    extrasEl.append(card);
    return card;
  }

  function scrollTurnToStart(article) {
    turnsEl.scrollTop = Math.max(0, article.offsetTop - 16);
  }

  function getTurnSource(turnEl, citeNum) {
    const turnRecord = turnEl?._turnData;
    return (
      turnRecord?.sources?.find((item) => Number(item?.id) === Number(citeNum)) ||
      turnRecord?.sources?.[Number(citeNum) - 1] ||
      null
    );
  }

  function handleCitationActivate(turnEl, citeNum, clickedCiteBtn) {
    window.clearTimeout(hoverPeekTimer);
    hoverPeekTimer = null;

    panel.querySelectorAll('.cite[aria-pressed="true"]').forEach((btn) => {
      btn.setAttribute('aria-pressed', 'false');
    });
    panel.querySelectorAll('.source-item.is-active').forEach((item) => {
      item.classList.remove('is-active');
    });

    const targetCite =
      clickedCiteBtn || turnEl.querySelector(`.cite[data-cite="${citeNum}"]`);
    if (targetCite) {
      targetCite.setAttribute('aria-pressed', 'true');
    }

    const sourceRow = turnEl.querySelector(`.source-item[data-cite="${citeNum}"]`);
    if (sourceRow) {
      const details = sourceRow.closest('details.turn-sources');
      if (details) details.open = true;
      const hiddenUncited = sourceRow.closest('.sources-list-uncited[hidden]');
      if (hiddenUncited) {
        const disclosure = hiddenUncited.previousElementSibling;
        if (disclosure?.classList.contains('sources-disclosure')) {
          disclosure.setAttribute('aria-expanded', 'true');
        }
        hiddenUncited.hidden = false;
      }
      sourceRow.classList.add('is-active');
      if (!isMobileViewport()) {
        sourceRow.scrollIntoView({
          block: 'nearest',
          behavior: isReducedMotion() ? 'auto' : 'smooth',
        });
      }
    }

    const source = getTurnSource(turnEl, citeNum);
    if (source) {
      const anchorEl =
        clickedCiteBtn || sourceRow?.querySelector('.source-badge') || sourceRow;
      window.dispatchEvent(
        new CustomEvent('orbitarium:cite', {
          detail: {
            source,
            cite: Number(citeNum),
            turnEl,
            anchorEl,
            sourceRowEl: sourceRow,
          },
        }),
      );
    }
  }

  turnsEl.addEventListener('click', (event) => {
    const citeBtn = event.target.closest('button.cite[data-cite]');
    if (citeBtn) {
      const turnEl = citeBtn.closest('.turn');
      if (turnEl) handleCitationActivate(turnEl, citeBtn.dataset.cite, citeBtn);
      return;
    }

    if (event.target.closest('a.source-link') || event.target.closest('#source-card')) return;
    const sourceItem = event.target.closest('.source-item[data-cite]');
    if (sourceItem) {
      const turnEl = sourceItem.closest('.turn');
      if (turnEl) handleCitationActivate(turnEl, sourceItem.dataset.cite, null);
    }
  });

  function startCitePeek(targetEl) {
    if (!targetEl || isMobileViewport() || sourceCard.isPinned()) return;
    const turnEl = targetEl.closest('.turn');
    const citeNum = targetEl.dataset.cite;
    const source = getTurnSource(turnEl, citeNum);
    if (!source) return;
    const sourceRowEl = turnEl.querySelector(`.source-item[data-cite="${citeNum}"]`);
    sourceCard.peek({
      source,
      cite: Number(citeNum),
      turnEl,
      anchorEl: targetEl,
      sourceRowEl,
    });
  }

  turnsEl.addEventListener('mouseover', (event) => {
    const citeBtn = event.target.closest('button.cite[data-cite]');
    if (!citeBtn || isMobileViewport()) return;
    window.clearTimeout(hoverPeekTimer);
    hoverPeekTimer = window.setTimeout(() => {
      startCitePeek(citeBtn);
    }, 250);
  });

  turnsEl.addEventListener('mouseout', (event) => {
    const citeBtn = event.target.closest('button.cite[data-cite]');
    if (!citeBtn) return;
    if (event.relatedTarget && citeBtn.contains(event.relatedTarget)) return;
    window.clearTimeout(hoverPeekTimer);
    hoverPeekTimer = null;
    sourceCard.hidePeek();
  });

  turnsEl.addEventListener('focusin', (event) => {
    const citeTarget = event.target.closest('button.cite[data-cite], button.source-badge[data-cite]');
    if (!citeTarget || isMobileViewport()) return;
    window.clearTimeout(hoverPeekTimer);
    startCitePeek(citeTarget);
  });

  turnsEl.addEventListener('focusout', (event) => {
    const citeTarget = event.target.closest('button.cite[data-cite], button.source-badge[data-cite]');
    if (!citeTarget) return;
    if (event.relatedTarget && citeTarget.contains(event.relatedTarget)) return;
    window.clearTimeout(hoverPeekTimer);
    hoverPeekTimer = null;
    sourceCard.hidePeek();
  });

  // Mobile sheet drag + tap-to-cycle resize
  let dragStartY = 0;
  let dragStartVh = sheetHeightVh;
  let dragging = false;
  let draggedDistance = 0;

  handleBtn.addEventListener('pointerdown', (event) => {
    if (!isMobileViewport()) return;
    dragging = true;
    dragStartY = event.clientY;
    dragStartVh = sheetHeightVh;
    draggedDistance = 0;
    panel.classList.add('is-dragging');
    handleBtn.setPointerCapture(event.pointerId);
  });

  handleBtn.addEventListener('pointermove', (event) => {
    if (!dragging) return;
    const deltaY = dragStartY - event.clientY;
    draggedDistance = Math.max(draggedDistance, Math.abs(deltaY));
    const deltaVh = (deltaY / Math.max(window.innerHeight, 1)) * 100;
    const clamped = Math.min(90, Math.max(24, dragStartVh + deltaVh));
    panel.style.height = `${clamped.toFixed(1)}svh`;
    sheetHeightVh = clamped;
  });

  function finishDrag() {
    if (!dragging) return;
    dragging = false;
    panel.classList.remove('is-dragging');
    if (draggedDistance < 6) {
      const idx = SNAP_HEIGHTS_VH.indexOf(nearestSnap(sheetHeightVh));
      applySheetSnap(SNAP_HEIGHTS_VH[(idx + 1) % SNAP_HEIGHTS_VH.length], { notify: true });
    } else {
      applySheetSnap(nearestSnap(sheetHeightVh), { notify: true });
    }
  }

  handleBtn.addEventListener('pointerup', finishDrag);
  handleBtn.addEventListener('pointercancel', finishDrag);

  window.addEventListener(
    'resize',
    () => {
      if (!panel.hidden) applySheetSnap(sheetHeightVh);
    },
    { passive: true },
  );

  resetBtn.addEventListener('click', () => {
    closeChat({ restoreFocus: true, clearHistory: true });
  });

  closeBtn.addEventListener('click', () => {
    closeChat({ restoreFocus: true, clearHistory: false });
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && !panel.hidden && getState().chatOpen) {
      event.preventDefault();
      closeChat({ restoreFocus: true, clearHistory: false });
    }
  });

  followupStop.addEventListener('click', () => {
    abortActiveStream();
  });

  followupForm.addEventListener('submit', (event) => {
    event.preventDefault();
    const q = followupInput.value.trim();
    if (!q || getState().streaming) return;
    followupInput.value = '';
    askQuestion(q);
  });

  async function runDemoNoMatch(turn, ui) {
    ui.statusLine.remove();
    ui.answerEl.setAttribute('aria-busy', 'false');
    turn.sources = [];
    ui.extrasEl.querySelector('.turn-sources')?.remove();
    clearGalaxyHighlights();

    let index = null;
    try {
      const api = apiModule || (await loadApiModule());
      index = await api.loadDemoIndex();
    } catch {
      index = null;
    }

    const curated = (index?.questions || []).filter((item) => item.kind === 'answer').slice(0, 5);
    const card = appendStateNote(ui.extrasEl, {
      variant: 'nomatch',
      title: 'Not in the offline demo archive',
      text: 'Demo mode replays 10 recorded observatory sessions. Select a recorded question below or connect a live backend with ?api= to query anything.',
    });

    if (curated.length > 0) {
      const list = document.createElement('div');
      list.className = 'nomatch-suggestions';
      for (const item of curated) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'nomatch-btn';
        btn.textContent = item.question;
        btn.addEventListener('click', () => askQuestion(item.question));
        list.append(btn);
      }
      card.append(list);
    }

    turn.outcome = 'nomatch';
    document.documentElement.dataset.turnState = 'nomatch';
    announce('This question is not in the offline demo archive.');
  }

  async function askQuestion(rawQuestion) {
    const question = String(rawQuestion || '').trim();
    if (!question) return;

    if (typeof ensureBackendReady === 'function') {
      await ensureBackendReady();
    }

    const api = apiModule || (await loadApiModule());

    const current = getState();
    if (current.mode === 'waking') {
      setState({ wakingFeedback: 'Still connecting…' });
      return;
    }

    sourceCard.close({ restoreFocus: false });
    abortActiveStream();
    openPanel();

    const turn = {
      id: Date.now(),
      question,
      text: '',
      sources: [],
      outcome: 'streaming',
    };

    const ui = createTurnElements(question);
    ui.article._turnData = turn;
    turnsEl.append(ui.article);
    scrollTurnToStart(ui.article);

    const controller = new AbortController();
    activeAbort = controller;

    document.documentElement.dataset.turnState = 'streaming';
    setStreamingControls(true);
    setState({
      turns: [...getState().turns, turn],
      streaming: true,
      chatOpen: true,
    });

    let rafPending = false;
    let streamDone = false;
    let doneStatus = 'success';
    let uncitedExpanded = false;
    let lastSourcesRenderKey = null;
    const uncitedListId = `sources-uncited-${++sourcesBlockCounter}`;

    const syncSourcesBlock = ({ force = false, isRefusal = false } = {}) => {
      if (isRefusal) {
        turn.sources = [];
        lastSourcesRenderKey = 'refusal';
        renderSourcesBlock(ui.extrasEl, [], { isRefusal: true });
        return;
      }
      if (turn.sources.length === 0) {
        lastSourcesRenderKey = 'empty';
        renderSourcesBlock(ui.extrasEl, [], { isRefusal: false });
        return;
      }
      const { cited } = splitCitedSources(turn.sources, turn.text);
      const nextKey = `${turn.sources.length}:${cited.map((s) => turn.sources.indexOf(s)).join(',')}`;
      if (!force && nextKey === lastSourcesRenderKey) return;
      lastSourcesRenderKey = nextKey;
      renderSourcesBlock(ui.extrasEl, turn.sources, {
        answerText: turn.text,
        isRefusal: false,
        uncitedExpanded,
        listId: uncitedListId,
        onToggleUncited: (expanded) => {
          uncitedExpanded = expanded;
        },
      });
    };

    const paintStreaming = () => {
      rafPending = false;
      if (streamDone) return;
      ui.answerEl.innerHTML = renderAnswer(turn.text, turn.sources, { streaming: true });
      if (turn.sources.length > 0) {
        syncSourcesBlock();
      }
    };

    const schedulePaint = () => {
      if (!rafPending) {
        rafPending = true;
        window.requestAnimationFrame(paintStreaming);
      }
    };

    const onStreamEvent = (eventName, data) => {
      if (eventName === 'sources') {
        const list = Array.isArray(data) ? data : [];
        turn.sources = list;
        if (list.length > 0) {
          syncSourcesBlock({ force: true });
          emitSourcesHighlight(list);
        } else {
          syncSourcesBlock({ force: true });
          clearGalaxyHighlights();
        }
        if (turn.text) schedulePaint();
        return;
      }

      if (eventName === 'status') {
        const msg = typeof data === 'string' ? data : data?.text || '';
        if (msg) ui.statusTextEl.textContent = msg;
        return;
      }

      if (eventName === 'token') {
        const chunk = typeof data === 'string' ? data : data?.text || '';
        if (!chunk) return;
        turn.text += chunk;
        if (ui.statusLine.parentNode) ui.statusLine.hidden = true;
        schedulePaint();
        return;
      }

      if (eventName === 'done') {
        streamDone = true;
        doneStatus = data?.status || 'success';
        if (REFUSAL_STATUSES.has(doneStatus)) {
          syncSourcesBlock({ force: true, isRefusal: true });
          clearGalaxyHighlights();
          return;
        }
        if (Array.isArray(data?.sources) && turn.sources.length === 0 && data.sources.length > 0) {
          turn.sources = data.sources;
          syncSourcesBlock({ force: true });
          emitSourcesHighlight(turn.sources);
        }
        return;
      }

      if (eventName === 'error') {
        throw new api.ApiError(500, data?.message || data?.detail || 'Archive stream interrupted.');
      }
    };

    try {
      const modeSnapshot = getState();
      if (modeSnapshot.mode === 'demo') {
        const index = await api.loadDemoIndex();
        const match = matchRecording(question, index);
        if (!match) {
          await runDemoNoMatch(turn, ui);
          return;
        }
        const recording = await api.loadRecording(match.id);
        await replayRecording(recording, onStreamEvent, {
          signal: controller.signal,
          reducedMotion: isReducedMotion(),
        });
      } else {
        await api.postChat(
          {
            apiBase: modeSnapshot.apiBase,
            message: question,
            history: modeSnapshot.history,
            filters: {},
            signal: controller.signal,
          },
          ({ event, data }) => onStreamEvent(event, data),
        );
      }

      if (controller.signal.aborted) {
        ui.statusLine.remove();
        ui.answerEl.setAttribute('aria-busy', 'false');
        ui.answerEl.innerHTML = renderAnswer(turn.text, turn.sources, { streaming: false });
        syncSourcesBlock({ force: true });
        turn.outcome = 'stopped';
        document.documentElement.dataset.turnState = 'stopped';
        announce('Response stopped.');
        return;
      }

      streamDone = true;
      ui.statusLine.remove();
      ui.answerEl.setAttribute('aria-busy', 'false');

      const isRefusal = REFUSAL_STATUSES.has(doneStatus);

      if (isRefusal) {
        syncSourcesBlock({ force: true, isRefusal: true });
        ui.answerEl.innerHTML = renderAnswer(turn.text, [], { streaming: false });
        clearGalaxyHighlights();
        turn.outcome = 'refused';
        document.documentElement.dataset.turnState = 'refused';
        appendStateNote(ui.extrasEl, {
          variant: 'refusal',
          text:
            doneStatus === 'refused_off_topic'
              ? 'Outside Orbitarium’s astronomy, astrophysics, and spaceflight archives.'
              : 'Not enough verified archive evidence to confirm those specifics.',
          buttons: [
            {
              label: 'Ask another question',
              onClick: () => followupInput.focus({ preventScroll: true }),
            },
          ],
        });
        announce('Observatory could not answer that question.');
      } else {
        ui.answerEl.innerHTML = renderAnswer(turn.text, turn.sources, { streaming: false });
        syncSourcesBlock({ force: true });
        const isDegraded = doneStatus === 'degraded' || doneStatus === 'degraded_offline';
        if (isDegraded) {
          appendStateNote(ui.extrasEl, {
            variant: 'degraded',
            text: 'Excerpts only (Gemini resting)',
          });
        }
        const nextHistory = [
          ...getState().history,
          { role: 'user', content: question },
          { role: 'assistant', content: turn.text },
        ].slice(-6);
        setState({ history: nextHistory });
        turn.outcome = isDegraded ? 'degraded' : 'success';
        document.documentElement.dataset.turnState = turn.outcome;
        announce(
          turn.sources.length > 0
            ? `Answer ready, ${turn.sources.length} sources.`
            : 'Answer ready.',
        );
      }
      scrollTurnToStart(ui.article);
    } catch (error) {
      if (error?.name === 'AbortError' || controller.signal.aborted) {
        ui.statusLine.remove();
        ui.answerEl.setAttribute('aria-busy', 'false');
        ui.answerEl.innerHTML = renderAnswer(turn.text, turn.sources, { streaming: false });
        syncSourcesBlock({ force: true });
        turn.outcome = 'stopped';
        document.documentElement.dataset.turnState = 'stopped';
        announce('Response stopped.');
        return;
      }

      ui.statusLine.remove();
      ui.answerEl.setAttribute('aria-busy', 'false');
      if (turn.text) {
        ui.answerEl.innerHTML = renderAnswer(turn.text, turn.sources, { streaming: false });
      }
      syncSourcesBlock({ force: true });
      clearGalaxyHighlights();

      if (error instanceof api.RateLimitError) {
        turn.outcome = 'ratelimit';
        document.documentElement.dataset.turnState = 'ratelimit';
        appendStateNote(ui.extrasEl, {
          variant: 'warn',
          title: 'Archives temporarily cooled',
          text: `Rate limit reached. Try again in about ${error.retryAfter} seconds, or switch to the demo archive.`,
          buttons: [
            {
              label: 'Switch to Demo',
              onClick: () => {
                setState({ mode: 'demo' });
                askQuestion(question);
              },
            },
          ],
        });
        announce(`Rate limit reached. Retry in ${error.retryAfter} seconds.`);
      } else {
        turn.outcome = 'error';
        document.documentElement.dataset.turnState = 'error';
        appendStateNote(ui.extrasEl, {
          variant: 'error',
          title: 'Observatory connection interrupted',
          text: error?.message || 'Unable to reach the live archive.',
          buttons: [
            { label: 'Retry', primary: true, onClick: () => askQuestion(question) },
            {
              label: 'Try Demo',
              onClick: () => {
                setState({ mode: 'demo' });
                askQuestion(question);
              },
            },
          ],
        });
        announce('Unable to reach the observatory archive.');
      }
    } finally {
      if (activeAbort === controller) activeAbort = null;
      setStreamingControls(false);
      setState({ streaming: false });
      if (!isMobileViewport() && !panel.hidden && !sourceCard.isPinned()) {
        followupInput.focus({ preventScroll: true });
      }
    }
  }

  return {
    askQuestion,
    closeChat,
    resetToLanding: () => closeChat({ restoreFocus: true, clearHistory: true }),
    destroy() {
      window.clearTimeout(hoverPeekTimer);
      sourceCard.destroy();
      abortActiveStream();
      panel.remove();
      liveRegion.remove();
    },
  };
}
