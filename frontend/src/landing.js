const CATEGORY_COLORS = {
  solar_system: '--cat-solar_system',
  stars_galaxies: '--cat-stars_galaxies',
  cosmology: '--cat-cosmology',
  missions: '--cat-missions',
  instruments: '--cat-instruments',
  space_science: '--cat-space_science',
};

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

function makeChip(starter, label, index) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'starter-chip';
  button.style.setProperty('--chip-delay', `${index * 35}ms`);
  button.style.setProperty('--category-color', `var(${CATEGORY_COLORS[starter.category] || '--accent-cyan'})`);
  button.setAttribute('aria-label', `${label}: ${starter.question}`);

  const category = document.createElement('span');
  category.className = 'chip-category';
  category.textContent = label;

  const dot = document.createElement('span');
  dot.className = 'chip-dot';
  dot.setAttribute('aria-hidden', 'true');

  const question = document.createElement('span');
  question.className = 'chip-question';
  question.textContent = starter.question;

  button.append(category, dot, question);
  button.addEventListener('click', () => emitAsk(starter.question));
  return button;
}

export function mountLanding(topics) {
  const tagline = document.querySelector('#tagline');
  const chips = document.querySelector('#starter-chips');
  const form = document.querySelector('#ask-form');
  const input = document.querySelector('#ask-input');

  tagline.textContent = topics?.app?.tagline || 'Your window into the cosmos';
  chips.replaceChildren();

  const labels = categoryLabels(topics);
  (topics?.starter_questions || []).slice(0, 8).forEach((starter, index) => {
    if (!starter?.question) return;
    chips.append(makeChip(starter, labels.get(starter.category) || 'Astronomy', index));
  });

  if (!form.dataset.askBound) {
    form.dataset.askBound = 'true';
    form.addEventListener('submit', (event) => {
      event.preventDefault();
      const question = input.value.trim();
      if (!question) return;
      emitAsk(question);
      input.value = '';
    });
  }
}
