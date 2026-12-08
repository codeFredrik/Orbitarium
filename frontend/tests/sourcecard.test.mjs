import test from 'node:test';
import assert from 'node:assert/strict';

import {
  isAllowedImageUrl,
  isWikipediaArticleUrl,
  placeCard,
} from '../src/lib/sourcecard.js';

test('placeCard keeps card inside viewport with 16px margin for anchors at all four edges', () => {
  const viewport = { width: 1280, height: 800 };
  const cardSize = { width: 320, height: 280 };
  const anchors = [
    { left: 4, top: 200, width: 40, height: 24 },    // left edge
    { left: 1240, top: 200, width: 40, height: 24 }, // right edge
    { left: 600, top: 2, width: 40, height: 24 },    // top edge
    { left: 600, top: 785, width: 40, height: 24 },  // bottom edge
  ];

  for (const anchor of anchors) {
    const pos = placeCard(anchor, cardSize, viewport);
    assert.ok(pos.left >= 16, `left=${pos.left} violated 16px margin`);
    assert.ok(pos.left + cardSize.width <= viewport.width - 16, `right=${pos.left + cardSize.width} clipped`);
    assert.ok(pos.top >= 16, `top=${pos.top} violated 16px margin`);
    assert.ok(pos.top + cardSize.height <= viewport.height - 16, `bottom=${pos.top + cardSize.height} clipped`);
  }

  // With panelLeft at 824, card renders left of chat panel
  const besidePanel = placeCard({ left: 840, top: 300, width: 380, height: 48 }, cardSize, viewport, { panelLeft: 824 });
  assert.ok(besidePanel.left + cardSize.width <= 824 - 12);
});

test('isAllowedImageUrl accepts only https *.wikimedia.org hosts', () => {
  assert.equal(isAllowedImageUrl('https://upload.wikimedia.org/wikipedia/commons/a/a9/Example.jpg'), true);
  assert.equal(isAllowedImageUrl('https://thumb.wikimedia.org/wikipedia/commons/thumb/1/Example.png'), true);
  assert.equal(isAllowedImageUrl('https://evil-wikimedia.org.example.com/x.png'), false);
  assert.equal(isAllowedImageUrl('https://evilwikimedia.org/x.png'), false);
  assert.equal(isAllowedImageUrl('http://upload.wikimedia.org/wikipedia/commons/x.png'), false);
  assert.equal(isAllowedImageUrl('not a url'), false);
});

test('isWikipediaArticleUrl accepts only https://en.wikipedia.org/ URLs', () => {
  assert.equal(isWikipediaArticleUrl('https://en.wikipedia.org/wiki/Apollo_11'), true);
  assert.equal(isWikipediaArticleUrl('http://en.wikipedia.org/wiki/Apollo_11'), false);
  assert.equal(isWikipediaArticleUrl('https://fr.wikipedia.org/wiki/Apollo_11'), false);
  assert.equal(isWikipediaArticleUrl('https://evil.example.com/https://en.wikipedia.org/'), false);
});
