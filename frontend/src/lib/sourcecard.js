/**
 * Pure URL and placement helpers for Source Card rendering.
 */

export function isAllowedImageUrl(url) {
  if (typeof url !== 'string' || !url.trim()) return false;
  try {
    const parsed = new URL(url);
    return (
      parsed.protocol === 'https:' &&
      parsed.hostname.toLowerCase().endsWith('.wikimedia.org')
    );
  } catch {
    return false;
  }
}

export function isWikipediaArticleUrl(url) {
  return typeof url === 'string' && url.startsWith('https://en.wikipedia.org/');
}

function clamp(value, min, max) {
  if (max < min) return min;
  return Math.min(max, Math.max(min, value));
}

/**
 * Place a floating Source Card to the left of an anchor (or panel) clamped within
 * the viewport with `margin` pixels on all sides.
 */
export function placeCard(
  anchorRect,
  cardSize,
  viewport,
  { margin = 16, gap = 12, panelLeft = null } = {},
) {
  const vw = Math.max(1, Number(viewport?.width) || 1280);
  const vh = Math.max(1, Number(viewport?.height) || 800);
  const cw = Math.max(1, Number(cardSize?.width) || 320);
  const ch = Math.max(1, Number(cardSize?.height) || 260);

  const rightBound =
    panelLeft !== null && Number.isFinite(Number(panelLeft))
      ? Math.min(vw - margin, Number(panelLeft) - gap)
      : vw - margin;

  const anchorLeft = Number(anchorRect?.left ?? rightBound);
  const idealLeft =
    panelLeft !== null && Number.isFinite(Number(panelLeft))
      ? Number(panelLeft) - gap - cw
      : anchorLeft - gap - cw;

  const left = clamp(idealLeft, margin, rightBound - cw);
  const anchorTop = Number(anchorRect?.top ?? margin);
  const top = clamp(anchorTop - 8, margin, vh - margin - ch);

  return { left, top };
}
