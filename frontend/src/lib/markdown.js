const SUBSCRIPT_MAP = {
  0: '₀',
  1: '₁',
  2: '₂',
  3: '₃',
  4: '₄',
  5: '₅',
  6: '₆',
  7: '₇',
  8: '₈',
  9: '₉',
};

const SUPERSCRIPT_MAP = {
  0: '⁰',
  1: '¹',
  2: '²',
  3: '³',
  4: '⁴',
  5: '⁵',
  6: '⁶',
  7: '⁷',
  8: '⁸',
  9: '⁹',
  '+': '⁺',
  '-': '⁻',
};

const LATEX_SYMBOLS = [
  [/\\approx(?![a-zA-Z])/g, '≈'],
  [/\\sim(?![a-zA-Z])/g, '∼'],
  [/\\times(?![a-zA-Z])/g, '×'],
  [/\\pm(?![a-zA-Z])/g, '±'],
  [/\\leq(?![a-zA-Z])/g, '≤'],
  [/\\geq(?![a-zA-Z])/g, '≥'],
  [/\\rightarrow(?![a-zA-Z])/g, '→'],
  [/\\odot(?![a-zA-Z])/g, '☉'],
  [/\\,/g, '\u2009'],
];

export function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function toSubscript(digits) {
  return [...digits].map((ch) => SUBSCRIPT_MAP[ch] || ch).join('');
}

function toSuperscript(chars) {
  return [...chars].map((ch) => SUPERSCRIPT_MAP[ch] || ch).join('');
}

function cleanMathSegment(inner) {
  if (!/[\\_^]/.test(inner)) return null;
  let out = inner;
  for (const [pattern, replacement] of LATEX_SYMBOLS) {
    out = out.replace(pattern, replacement);
  }
  out = out.replace(/[{}]/g, '');
  out = out.replace(/_([0-9]+)/g, (_, digits) => toSubscript(digits));
  out = out.replace(/\^([0-9+-]+)/g, (_, chars) => toSuperscript(chars));
  return out;
}

function cleanMath(escapedText) {
  return escapedText.replace(/\$([^$\n]+?)\$/g, (full, inner) => {
    const cleaned = cleanMathSegment(inner);
    return cleaned === null ? full : cleaned;
  });
}

function formatInline(segment, { hideUnclosed = false } = {}) {
  let out = segment.replace(/\*\*((?:(?!\*\*).)+?)\*\*/g, '<strong>$1</strong>');
  if (hideUnclosed) {
    out = out.replace(/\*\*([^*\n]*)$/, '$1');
  }

  out = out.replace(/(^|[^*])\*([^\s*\n](?:[^*\n]*?[^\s*\n])?)\*(?!\*)/g, '$1<em>$2</em>');
  if (hideUnclosed) {
    out = out.replace(/(^|\s|<br>)\*([^\s*\n][^*\n]*)$/, '$1$2');
    out = out.replace(/(^|\s|<br>)\*$/, '$1');
  }
  return out;
}

function renderBlocks(text, { streaming = false } = {}) {
  const blocks = text.split(/\n{2,}/);
  const parts = [];

  blocks.forEach((rawBlock, blockIndex) => {
    const block = rawBlock.trim();
    if (!block) return;

    const lines = block.split('\n');
    const isLastBlock = blockIndex === blocks.length - 1;
    let listType = null;
    let listItems = [];
    let paraLines = [];

    const flushList = () => {
      if (!listType) return;
      const itemsHtml = listItems.map((item, idx) => {
        const hide = streaming && isLastBlock && idx === listItems.length - 1 && paraLines.length === 0;
        return `<li>${formatInline(item, { hideUnclosed: hide })}</li>`;
      }).join('');
      parts.push(`<${listType}>${itemsHtml}</${listType}>`);
      listType = null;
      listItems = [];
    };

    const flushPara = ({ isTail = false } = {}) => {
      if (!paraLines.length) return;
      const joined = paraLines.join('<br>');
      parts.push(`<p>${formatInline(joined, { hideUnclosed: streaming && isLastBlock && isTail })}</p>`);
      paraLines = [];
    };

    lines.forEach((rawLine, lineIndex) => {
      const trimmed = rawLine.trimEnd();
      const ulMatch = trimmed.match(/^\s*(?:\*|-|•)\s+(.*)$/);
      const olMatch = trimmed.match(/^\s*\d+\.\s+(.*)$/);

      if (ulMatch) {
        flushPara();
        if (listType === 'ol') flushList();
        listType = 'ul';
        listItems.push(ulMatch[1]);
        return;
      }

      if (olMatch) {
        flushPara();
        if (listType === 'ul') flushList();
        listType = 'ol';
        listItems.push(olMatch[1]);
        return;
      }

      flushList();
      const stripped = trimmed.replace(/^\s*#{1,6}\s*/, '');
      if (stripped.length > 0 || paraLines.length > 0) {
        paraLines.push(stripped);
      }

      if (lineIndex === lines.length - 1) {
        flushPara({ isTail: true });
      }
    });

    flushPara({ isTail: true });
    flushList();
  });

  return parts.join('');
}

function replaceCitations(html, sources) {
  if (!Array.isArray(sources) || sources.length === 0) return html;
  return html.replace(/\[(\d{1,2})\]/g, (full, digits) => {
    const num = Number(digits);
    if (!Number.isInteger(num) || num < 1 || num > sources.length) {
      return full;
    }
    const source = sources.find((item) => Number(item?.id) === num) || sources[num - 1];
    const title = escapeHtml(source?.title || `Source ${num}`);
    return `<button type="button" class="cite" data-cite="${num}" aria-label="Source ${num}: ${title}">${num}</button>`;
  });
}

/**
 * Render model answer text into sanitized HTML with math cleanup, blocks,
 * inline formatting, and interactive citation buttons.
 */
export function renderAnswer(text, sources = [], { streaming = false } = {}) {
  const normalized = String(text ?? '').replace(/\r\n?/g, '\n');
  if (!normalized.trim()) return '';

  const escaped = escapeHtml(normalized);
  const mathCleaned = cleanMath(escaped);
  const html = renderBlocks(mathCleaned, { streaming });
  return replaceCitations(html, sources);
}
