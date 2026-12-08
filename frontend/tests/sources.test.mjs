import test from 'node:test';
import assert from 'node:assert/strict';

import { splitCitedSources } from '../src/ui/chat.js';

test('splitCitedSources separates cited sources from uncited sources while keeping returned order', () => {
  const sources = [
    { id: 1, title: 'Jupiter' },
    { id: 2, title: 'Saturn' },
    { id: 3, title: 'Uranus' },
    { id: 4, title: 'Neptune' },
  ];

  const { cited, uncited } = splitCitedSources(
    sources,
    'Neptune [4] and Jupiter [1] are giant planets; Jupiter [1] has bands.',
  );

  assert.deepEqual(
    cited.map((s) => s.id),
    [1, 4],
  );
  assert.deepEqual(
    uncited.map((s) => s.id),
    [2, 3],
  );
});

test('splitCitedSources puts all sources in uncited when answer cites none', () => {
  const sources = [
    { id: 1, title: 'Apollo 11' },
    { id: 2, title: 'Saturn V' },
  ];

  assert.deepEqual(splitCitedSources(sources, 'General summary without brackets.'), {
    cited: [],
    uncited: sources,
  });
  assert.deepEqual(splitCitedSources(sources, ''), {
    cited: [],
    uncited: sources,
  });
});

test('splitCitedSources ignores invalid or out-of-range bracket numbers and supports missing ids', () => {
  const withIds = [
    { id: 1, title: 'Voyager 1' },
    { id: 2, title: 'Voyager 2' },
  ];
  const ignored = splitCitedSources(withIds, 'Cost [0] and unknown [99] and array [12].');
  assert.deepEqual(ignored, { cited: [], uncited: withIds });

  const withoutIds = [{ title: 'Mars' }, { title: 'Phobos' }, { title: 'Deimos' }];
  const positional = splitCitedSources(withoutIds, 'Phobos orbits Mars [2].');
  assert.deepEqual(
    positional.cited.map((s) => s.title),
    ['Phobos'],
  );
  assert.deepEqual(
    positional.uncited.map((s) => s.title),
    ['Mars', 'Deimos'],
  );
});

test('splitCitedSources handles empty or non-array sources safely', () => {
  assert.deepEqual(splitCitedSources([], 'Text [1]'), { cited: [], uncited: [] });
  assert.deepEqual(splitCitedSources(null, 'Text [1]'), { cited: [], uncited: [] });
  assert.deepEqual(splitCitedSources(undefined, null), { cited: [], uncited: [] });
});
