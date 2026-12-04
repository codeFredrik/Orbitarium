const CATEGORY_COLORS = {
  solar_system: '--cat-solar_system',
  stars_galaxies: '--cat-stars_galaxies',
  cosmology: '--cat-cosmology',
  missions: '--cat-missions',
  instruments: '--cat-instruments',
  space_science: '--cat-space_science',
};

const STATIC_PLACEHOLDER = 'Ask the stars…';
const MAX_PLACEHOLDER_LENGTH = 56;
const mountedForms = new WeakMap();

function truncateAtWord(question) {
  if (question.length <= MAX_PLACEHOLDER_LENGTH) return question;
  const limit = MAX_PLACEHOLDER_LENGTH - 1;
  const boundary = question.lastIndexOf(' ', limit);
  const cutoff = boundary > 0 ? boundary : limit;
  return `${question.slice(0, cutoff).trimEnd()}…`;
}

function categoryLabels(topics) {
  const categoryFacet = topics?.facets?.find((facet) => facet.key === 'category');
  return new Map((categoryFacet?.values || []).map((value) => [value.value, value.label]));
}

function emitAsk(value) {
  const question = String(value || '').trim();
  if (!question) return;

  const detail = { question };
  window.dispatchEvent(new CustomEvent('orbitarium:ask', { detail }));
  console.debug('[Orbitarium] ask requested', detail);
}

function makeStarIcon() {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('class', 'ideas-star');
  svg.setAttribute('viewBox', '0 0 16 16');
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('focusable', 'false');
  const path = document.createElementNS(ns, 'path');
  path.setAttribute('d', 'M8 1.25 9.65 6.35 14.75 8 9.65 9.65 8 14.75 6.35 9.65 1.25 8 6.35 6.35Z');
  svg.append(path);
  return svg;
}

function makeIdeaRow(starter, label, index) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'idea-row';
  button.dataset.ideaIndex = String(index);
  button.style.setProperty('--category-color', `var(${CATEGORY_COLORS[starter.category] || '--accent-cyan'})`);
  button.setAttribute('aria-label', `${label}: ${starter.question}`);

  const rowIndex = document.createElement('span');
  rowIndex.className = 'idea-index';
  rowIndex.setAttribute('aria-hidden', 'true');
  rowIndex.textContent = String(index + 1).padStart(2, '0');

  const body = document.createElement('span');
  body.className = 'idea-body';

  const question = document.createElement('span');
  question.className = 'idea-question';
  question.textContent = starter.question;

  const category = document.createElement('span');
  category.className = 'idea-category';
  const dot = document.createElement('span');
  dot.className = 'idea-dot';
  dot.setAttribute('aria-hidden', 'true');
  const labelText = document.createElement('span');
  labelText.textContent = label;
  category.append(dot, labelText);

  body.append(question, category);
  button.append(rowIndex, body);
  return button;
}

function initializeLanding() {
  const tagline = document.querySelector('#tagline');
  const form = document.querySelector('#ask-form');
  const input = document.querySelector('#ask-input');
  const toggle = document.querySelector('#ideas-toggle');
  const panel = document.querySelector('#ideas-panel');
  const list = document.querySelector('#ideas-list');
  const wrap = document.querySelector('.ideas-wrap');
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

  if (!toggle.querySelector('.ideas-star')) {
    toggle.querySelector('svg')?.classList.add('ideas-chevron');
    toggle.prepend(makeStarIcon());
  }

  let questions = [];
  let questionIndex = 0;
  let characterIndex = 0;
  let phase = 'typing';
  let timer = null;
  let timerDeadline = 0;
  let remainingDelay = 0;
  let pausedForInput = false;

  function schedule(delay) {
    clearTimeout(timer);
    remainingDelay = delay;
    timerDeadline = performance.now() + delay;
    timer = window.setTimeout(step, delay);
  }

  function step() {
    timer = null;
    if (reducedMotion.matches || input.value.length > 0 || questions.length === 0) return;
    const question = questions[questionIndex];

    if (phase === 'typing') {
      characterIndex = Math.min(question.length, characterIndex + 1);
      input.placeholder = question.slice(0, characterIndex);
      if (characterIndex >= question.length) {
        phase = 'hold';
        schedule(2200);
      } else {
        schedule(45);
      }
      return;
    }

    if (phase === 'hold') {
      phase = 'erasing';
      schedule(20);
      return;
    }

    if (phase === 'erasing') {
      characterIndex = Math.max(0, characterIndex - 1);
      input.placeholder = question.slice(0, characterIndex);
      if (characterIndex === 0) {
        phase = 'pause';
        schedule(400);
      } else {
        schedule(20);
      }
      return;
    }

    questionIndex = (questionIndex + 1) % questions.length;
    phase = 'typing';
    schedule(0);
  }

  function pausePlaceholder() {
    if (timer !== null) {
      remainingDelay = Math.max(0, timerDeadline - performance.now());
      clearTimeout(timer);
      timer = null;
    }
    pausedForInput = true;
  }

  function resumePlaceholder() {
    if (reducedMotion.matches || input.value.length > 0 || !questions.length) return;
    if (pausedForInput) {
      pausedForInput = false;
      schedule(remainingDelay);
    } else if (timer === null) {
      schedule(0);
    }
  }

  function updatePanelFade() {
    if (panel.hidden) {
      panel.dataset.more = 'false';
      return;
    }
    const hasMore = list.scrollHeight - list.scrollTop - list.clientHeight > 2;
    panel.dataset.more = hasMore ? 'true' : 'false';
  }

  function updatePanelBounds() {
    if (panel.hidden) return;
    const panelTop = panel.getBoundingClientRect().top;
    const available = Math.max(120, Math.floor(window.innerHeight - panelTop - 16));
    panel.style.maxHeight = `${available}px`;
    list.style.maxHeight = `${Math.max(118, available - 2)}px`;
    updatePanelFade();
  }

  function closeIdeas(restoreFocus = false) {
    if (panel.hidden) return;
    panel.hidden = true;
    panel.dataset.more = 'false';
    toggle.setAttribute('aria-expanded', 'false');
    if (restoreFocus) toggle.focus({ preventScroll: true });
  }

  function updateTopics(topics) {
    tagline.textContent = topics?.app?.tagline || 'Your window into the cosmos';
    const starters = (topics?.starter_questions || []).slice(0, 8).filter((item) => item?.question);
    const labels = categoryLabels(topics);
    questions = starters.map((item) => truncateAtWord(item.question));
    list.replaceChildren();
    starters.forEach((starter, index) => {
      const row = makeIdeaRow(starter, labels.get(starter.category) || 'Astronomy', index);
      row.addEventListener('click', () => {
        input.value = starter.question;
        input.dispatchEvent(new Event('input', { bubbles: true }));
        closeIdeas();
        form.requestSubmit();
        input.focus();
      });
      list.append(row);
    });
    toggle.hidden = starters.length === 0;

    clearTimeout(timer);
    timer = null;
    questionIndex = 0;
    characterIndex = 0;
    phase = 'typing';
    if (reducedMotion.matches || questions.length === 0) input.placeholder = STATIC_PLACEHOLDER;
    else {
      input.placeholder = '';
      if (input.value.length === 0) schedule(0);
    }
  }

  form.addEventListener('submit', (event) => {
    event.preventDefault();
    const question = input.value.trim();
    if (!question) return;
    emitAsk(question);
    input.value = '';
    input.dispatchEvent(new Event('input', { bubbles: true }));
    resumePlaceholder();
  });

  input.addEventListener('input', () => {
    if (input.value.length > 0) pausePlaceholder();
    else resumePlaceholder();
  });
  reducedMotion.addEventListener('change', (event) => {
    clearTimeout(timer);
    timer = null;
    if (event.matches) {
      input.placeholder = STATIC_PLACEHOLDER;
    } else if (input.value.length === 0) {
      pausedForInput = false;
      phase = 'typing';
      characterIndex = 0;
      input.placeholder = questions.length > 0 ? '' : STATIC_PLACEHOLDER;
      if (questions.length > 0) schedule(0);
    }
  });

  toggle.addEventListener('click', () => {
    if (!panel.hidden) {
      closeIdeas();
      return;
    }
    panel.hidden = false;
    toggle.setAttribute('aria-expanded', 'true');
    list.scrollTop = 0;
    updatePanelBounds();
    list.querySelector('.idea-row')?.focus({ preventScroll: true });
    updatePanelFade();
  });

  list.addEventListener('scroll', updatePanelFade, { passive: true });
  window.addEventListener('resize', updatePanelBounds, { passive: true });

  list.addEventListener('keydown', (event) => {
    const rows = [...list.querySelectorAll('.idea-row')];
    if (!rows.length) return;
    if (event.key === 'Home') {
      event.preventDefault();
      rows[0].focus();
      return;
    }
    if (event.key === 'End') {
      event.preventDefault();
      rows[rows.length - 1].focus();
      return;
    }
    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
    event.preventDefault();
    const current = rows.indexOf(document.activeElement);
    const direction = event.key === 'ArrowDown' ? 1 : -1;
    const next = current < 0 ? 0 : (current + direction + rows.length) % rows.length;
    rows[next].focus();
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && !panel.hidden) {
      event.preventDefault();
      closeIdeas(true);
    }
  });
  document.addEventListener('click', (event) => {
    if (!panel.hidden && !wrap.contains(event.target)) closeIdeas(false);
  });

  return updateTopics;
}

export function mountLanding(topics) {
  const form = document.querySelector('#ask-form');
  let updateTopics = mountedForms.get(form);
  if (!updateTopics) {
    updateTopics = initializeLanding();
    mountedForms.set(form, updateTopics);
  }
  updateTopics(topics);
}
