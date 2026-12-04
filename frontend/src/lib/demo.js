const MAX_REPLAY_MS = 6000;

export function normalizeQuestion(question) {
  return String(question || '')
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s]/gu, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function letterTokens(question) {
  const normalized = normalizeQuestion(question);
  if (!normalized) return new Set();
  return new Set(
    normalized
      .split(' ')
      .filter((token) => token.length >= 3 && /[\p{L}\p{N}]/u.test(token)),
  );
}

function jaccard(a, b) {
  if (a.size === 0 || b.size === 0) return 0;
  let intersection = 0;
  for (const token of a) {
    if (b.has(token)) intersection += 1;
  }
  const union = a.size + b.size - intersection;
  return union > 0 ? intersection / union : 0;
}

export function matchRecording(question, index) {
  const entries = Array.isArray(index) ? index : index?.questions || [];
  const targetNorm = normalizeQuestion(question);
  if (!targetNorm || entries.length === 0) return null;

  for (const entry of entries) {
    if (normalizeQuestion(entry?.question) === targetNorm) {
      return entry;
    }
  }

  const targetTokens = letterTokens(question);
  let bestEntry = null;
  let bestScore = 0;
  for (const entry of entries) {
    const score = jaccard(targetTokens, letterTokens(entry?.question));
    if (score >= 0.8 && score > bestScore) {
      bestScore = score;
      bestEntry = entry;
    }
  }
  return bestEntry;
}

function defaultSleep(ms, signal) {
  if (ms <= 0) return Promise.resolve();
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException('Aborted', 'AbortError'));
      return;
    }
    const timer = setTimeout(() => {
      signal?.removeEventListener('abort', onAbort);
      resolve();
    }, ms);
    function onAbort() {
      clearTimeout(timer);
      reject(new DOMException('Aborted', 'AbortError'));
    }
    signal?.addEventListener('abort', onAbort, { once: true });
  });
}

function chunkAnswer(text) {
  const parts = String(text || '').match(/\S+\s*|\s+/g) || [];
  const chunks = [];
  for (let index = 0; index < parts.length; index += 3) {
    chunks.push(parts.slice(index, index + 3).join(''));
  }
  return chunks;
}

function recordingText(recording) {
  if (typeof recording?.answer === 'string' && recording.answer.length > 0) {
    return recording.answer;
  }
  return (recording?.events || [])
    .filter((item) => item?.event === 'token')
    .map((item) => item?.data?.text || '')
    .join('');
}

function recordingStatusText(recording) {
  const statusEvent = (recording?.events || []).find((item) => item?.event === 'status');
  if (statusEvent?.data?.text) return statusEvent.data.text;
  return recording?.sources?.length
    ? 'Consulting the observatory archives...'
    : 'Sweeping the sky for verified observations...';
}

export async function replayRecording(
  recording,
  emit,
  { signal, reducedMotion = false, sleep = defaultSleep, random = Math.random } = {},
) {
  if (!recording || signal?.aborted) return;

  const wait = async (ms) => {
    if (reducedMotion || ms <= 0) return;
    await sleep(ms, signal);
  };

  try {
    await wait(500);
    if (signal?.aborted) return;

    if (Array.isArray(recording.sources) && recording.sources.length > 0) {
      emit('sources', recording.sources);
    }
    emit('status', { text: recordingStatusText(recording) });

    const text = recordingText(recording);
    if (reducedMotion) {
      if (text.length > 0) emit('token', { text });
    } else if (text.length > 0) {
      const chunks = chunkAnswer(text);
      const charsPerSec = Math.max(380, text.length / (MAX_REPLAY_MS / 1000));
      let elapsedMs = 0;

      for (const chunk of chunks) {
        if (signal?.aborted) return;
        const baseMs = (chunk.length / charsPerSec) * 1000;
        const jitter = 0.7 + random() * 0.6;
        const stepMs = Math.min(Math.max(0, MAX_REPLAY_MS - elapsedMs), baseMs * jitter);
        if (stepMs > 0) {
          await wait(stepMs);
          elapsedMs += stepMs;
        }
        if (signal?.aborted) return;
        emit('token', { text: chunk });
      }
    }

    if (signal?.aborted) return;
    emit('done', {
      status: recording.status || 'success',
      model: recording.model || 'orbitarium-demo',
      sources: recording.sources || [],
    });
  } catch (error) {
    if (error?.name === 'AbortError' || signal?.aborted) return;
    throw error;
  }
}
