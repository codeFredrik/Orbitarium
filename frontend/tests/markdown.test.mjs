import test from 'node:test';
import assert from 'node:assert/strict';

import { renderAnswer } from '../src/lib/markdown.js';

const SOURCES = [
  { id: 1, title: 'Apollo 11' },
  { id: 2, title: 'Moon "Lunar" <Sample>' },
];

test('escapes raw HTML before formatting and allows only safe output tags', () => {
  const malicious = '<script>alert("xss")</script> & <img src=x onerror=alert(1)>';
  const html = renderAnswer(malicious, SOURCES);
  assert.ok(!html.includes('<script>'));
  assert.ok(!html.includes('<img'));
  assert.ok(html.includes('&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt; &amp; &lt;img'));

  // Verify every emitted HTML tag belongs strictly to the allowlist
  const tags = [...html.matchAll(/<\/?([a-z0-9]+)(?:\s|>)/gi)].map((m) => m[1].toLowerCase());
  const allowed = new Set(['p', 'ul', 'ol', 'li', 'strong', 'em', 'br', 'button', 'sub', 'sup']);
  for (const tag of tags) {
    assert.ok(allowed.has(tag), `Disallowed tag emitted: <${tag}>`);
  }
});

test('cleans LaTeX math while leaving currency dollar amounts untouched', () => {
  const input =
    'Hubble tension spans $H_0$ around $67.4 \\pm 0.5$ ($10^{-3}\\,M_\\odot$, $\\approx 2 \\times 10^{11}$, $\\sim 5 \\leq x \\geq 1 \\rightarrow y$), costing $5 and $10.';
  const html = renderAnswer(input, []);

  assert.ok(html.includes('H₀'));
  assert.ok(html.includes('67.4 ± 0.5'));
  assert.ok(html.includes('10⁻³\u2009M_☉'));
  assert.ok(html.includes('≈ 2 × 10¹¹'));
  assert.ok(html.includes('∼ 5 ≤ x ≥ 1 → y'));
  assert.ok(html.includes('costing $5 and $10.'));
  assert.ok(!html.includes('$H_0$'));
});

test('renders paragraphs, line breaks, lists, headings, bold and italic', () => {
  const md = [
    '# Lunar Orbit',
    'First line',
    'Second line with **bold** and *italic*.',
    '',
    '* Alpha point',
    '- Beta point',
    '• Gamma point',
    '',
    '1. Step one',
    '2. Step two',
  ].join('\n');

  const html = renderAnswer(md, SOURCES);
  assert.equal(
    html,
    '<p>Lunar Orbit<br>First line<br>Second line with <strong>bold</strong> and <em>italic</em>.</p>' +
      '<ul><li>Alpha point</li><li>Beta point</li><li>Gamma point</li></ul>' +
      '<ol><li>Step one</li><li>Step two</li></ol>',
  );
});

test('hides unclosed trailing bold/italic only while streaming', () => {
  assert.equal(renderAnswer('Looking at **Mars', [], { streaming: true }), '<p>Looking at Mars</p>');
  assert.equal(renderAnswer('Looking at *Mars', [], { streaming: true }), '<p>Looking at Mars</p>');
  assert.equal(renderAnswer('Looking at **Mars', [], { streaming: false }), '<p>Looking at **Mars</p>');
  assert.equal(renderAnswer('Line one\n*Mars', [], { streaming: true }), '<p>Line one<br>Mars</p>');
});

test('replaces valid citation brackets last and escapes source titles', () => {
  const html = renderAnswer('Eagle landed [1][2], unlike [3] or [0] or [1', SOURCES);
  assert.equal(
    html,
    '<p>Eagle landed ' +
      '<button type="button" class="cite" data-cite="1" aria-label="Source 1: Apollo 11">1</button>' +
      '<button type="button" class="cite" data-cite="2" aria-label="Source 2: Moon &quot;Lunar&quot; &lt;Sample&gt;">2</button>' +
      ', unlike [3] or [0] or [1</p>',
  );
  assert.equal(renderAnswer('Nothing cited [1]', []), '<p>Nothing cited [1]</p>');
});
