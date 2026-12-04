import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { matchRecording, normalizeQuestion, replayRecording } from '../src/lib/demo.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DEMO_DIR = path.resolve(__dirname, '..', 'public', 'demo');

async function loadDemoJson(file) {
  return JSON.parse(await fs.readFile(path.join(DEMO_DIR, file), 'utf8'));
}

test('normalizeQuestion lowercases, strips punctuation, and collapses whitespace', () => {
  assert.equal(normalizeQuestion('  What did Apollo 11 accomplish?! '), 'what did apollo 11 accomplish');
});

test('matches every demo recording by exact question and lightly reworded query', async () => {
  const index = await loadDemoJson('index.json');
  assert.equal(index.questions.length, 10);

  const rewordings = {
    q01: 'how do gas giants jupiter and saturn differ in composition and atmospheric dynamics',
    q02: 'what evidence suggests europa may harbor subsurface ocean beneath its ice shell',
    q03: 'What did the Apollo 11 mission accomplish on Moon?',
    q04: 'How did Perseverance rover search for signs of ancient microbial life on Mars?',
    q05: 'how does james webb space telescope observe infrared light from the earliest galaxies',
    q06: 'what is current evidence that dark energy is accelerating the expansion of the universe',
    q07: 'why is there tension between different measurements of the hubble constant',
    q08: 'what did chandrayaan 3 mission achieve near the lunar south pole',
    r01: '  who invented the iphone??? ',
    r02: 'what did soviet luna 47 mission discover on the far side of the moon',
  };

  for (const entry of index.questions) {
    assert.equal(matchRecording(entry.question, index)?.id, entry.id, `Exact match failed for ${entry.id}`);
    assert.equal(
      matchRecording(rewordings[entry.id], index)?.id,
      entry.id,
      `Reworded match failed for ${entry.id}`,
    );
  }

  assert.equal(matchRecording('What is a quasar?', index), null);
});

test('replayRecording emits expected sequence, supports reducedMotion, and aborts cleanly', async () => {
  const q03 = await loadDemoJson('q03.json');

  // Reduced motion emits answer in a single token with zero sleep calls
  let sleepCalls = 0;
  const reducedEvents = [];
  await replayRecording(
    q03,
    (event, data) => reducedEvents.push({ event, data }),
    {
      reducedMotion: true,
      sleep: async () => {
        sleepCalls += 1;
      },
    },
  );
  assert.equal(sleepCalls, 0);
  assert.equal(reducedEvents[0].event, 'sources');
  assert.equal(reducedEvents[1].event, 'status');
  const tokenEvents = reducedEvents.filter((e) => e.event === 'token');
  assert.equal(tokenEvents.length, 1);
  assert.equal(tokenEvents[0].data.text, q03.answer);
  assert.equal(reducedEvents.at(-1).event, 'done');
  assert.equal(reducedEvents.at(-1).data.status, 'success');

  // Standard replay accumulates the full answer and handles abort
  const ac = new AbortController();
  const abortedEvents = [];
  let waits = 0;
  await replayRecording(
    q03,
    (event, data) => abortedEvents.push({ event, data }),
    {
      signal: ac.signal,
      sleep: async () => {
        waits += 1;
        if (waits === 2) ac.abort();
      },
      random: () => 0.5,
    },
  );
  assert.ok(!abortedEvents.some((e) => e.event === 'done'), 'Aborted replay must not emit done');
});
