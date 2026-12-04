import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createSSEParser, parseSSEResponse } from '../src/lib/sse.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const FIXTURES_DIR = path.resolve(__dirname, '..', 'fixtures');

function collect(feedFn) {
  const events = [];
  const parser = createSSEParser((evt) => events.push(evt));
  feedFn(parser);
  parser.end();
  return events;
}

test('parses LF, CRLF, comments, multi-line data, raw fallback, and unterminated final block', () => {
  const payload =
    ': keepalive comment\r\n' +
    'event: status\r\n' +
    'data: {"text": "Scanning..."}\r\n' +
    '\r\n' +
    'event: note\n' +
    'data: line one\n' +
    'data: line two\n\n' +
    'event: done\n' +
    'data: {"status":"success"}'; // no trailing newline

  const events = collect((parser) => parser.push(payload));
  assert.deepEqual(events, [
    { event: 'status', data: { text: 'Scanning...' } },
    { event: 'note', data: 'line one\nline two' },
    { event: 'done', data: { status: 'success' } },
  ]);
});

test('handles chunk boundaries split at 1-char, CR/LF seam, and arbitrary offsets', () => {
  const payload =
    ':ping\r\n\r\n' +
    'event: token\r\n' +
    'data: {"text":"Hello"}\r\n\r\n' +
    'event: done\n' +
    'data: {"status":"success"}\n\n';

  const expected = collect((p) => p.push(payload));

  // Feed 1 char at a time (hits \r|\n seam directly)
  const oneChar = collect((p) => {
    for (const ch of payload) {
      p.push(ch);
    }
  });
  assert.deepEqual(oneChar, expected);

  // Feed 3 chars at a time
  const threeChar = collect((p) => {
    for (let i = 0; i < payload.length; i += 3) {
      p.push(payload.slice(i, i + 3));
    }
  });
  assert.deepEqual(threeChar, expected);
});

test('parses all four SSE fixtures identically across whole, 1-char, and pseudo-random chunks', async () => {
  const fixtureFiles = [
    'chat_sputnik.sse',
    'chat_refusal_offtopic.sse',
    'chat_refusal_invented.sse',
    'chat_filtered.sse',
  ];

  // Simple deterministic PRNG for repeatable random chunk tests
  let seed = 42;
  const nextChunkSize = () => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return 1 + (seed % 17);
  };

  for (const filename of fixtureFiles) {
    const raw = await fs.readFile(path.join(FIXTURES_DIR, filename), 'utf8');
    const whole = collect((p) => p.push(raw));
    assert.ok(whole.length >= 3, `${filename} should emit multiple events`);

    const byChar = collect((p) => {
      for (let i = 0; i < raw.length; i += 1) {
        p.push(raw[i]);
      }
    });
    assert.deepEqual(byChar, whole, `${filename} 1-char parse mismatch`);

    const byRandom = collect((p) => {
      let idx = 0;
      while (idx < raw.length) {
        const size = nextChunkSize();
        p.push(raw.slice(idx, idx + size));
        idx += size;
      }
    });
    assert.deepEqual(byRandom, whole, `${filename} random-chunk parse mismatch`);
  }
});

test('parseSSEResponse decodes multi-byte UTF-8 across stream boundaries and respects abort', async () => {
  const sseText = 'event: token\ndata: {"text":"3\\u2009×\\u200910⁸ — ☉"}\n\nevent: done\ndata: {"status":"success"}\n\n';
  const bytes = new TextEncoder().encode(sseText.replace(/\\u2009/g, '\u2009'));

  // Split every 2 bytes so multi-byte UTF-8 sequences are broken mid-character
  const stream = new ReadableStream({
    start(controller) {
      for (let i = 0; i < bytes.length; i += 2) {
        controller.enqueue(bytes.slice(i, i + 2));
      }
      controller.close();
    },
  });

  const response = new Response(stream);
  const received = [];
  await parseSSEResponse(response, (evt) => received.push(evt));
  assert.deepEqual(received, [
    { event: 'token', data: { text: '3\u2009×\u200910⁸ — ☉' } },
    { event: 'done', data: { status: 'success' } },
  ]);

  // Pre-aborted signal emits nothing
  const ac = new AbortController();
  ac.abort();
  const abortedEvents = [];
  await parseSSEResponse(new Response('event: done\ndata: {}\n\n'), (e) => abortedEvents.push(e), ac.signal);
  assert.equal(abortedEvents.length, 0);
});
