const CATEGORY_TOKENS = {
  solar_system: '--cat-solar_system',
  stars_galaxies: '--cat-stars_galaxies',
  cosmology: '--cat-cosmology',
  missions: '--cat-missions',
  instruments: '--cat-instruments',
  space_science: '--cat-space_science',
};

export function readSceneColors() {
  const styles = getComputedStyle(document.documentElement);
  const read = (token, fallback) => styles.getPropertyValue(token).trim() || fallback;
  const categoryColors = Object.fromEntries(
    Object.entries(CATEGORY_TOKENS).map(([category, token]) => [category, read(token, '#7A8494')]),
  );

  return {
    categoryColors,
    textMuted: read('--text-muted', '#7A8494'),
    textPrimary: read('--text-primary', '#E8EBF0'),
    accentAmber: read('--accent-amber', '#D4A843'),
  };
}

export function categoryColor(category, colors) {
  return colors.categoryColors[category] || colors.textMuted;
}
