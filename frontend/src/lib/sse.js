/**
 * Incremental Server-Sent Events parser with chunk-boundary safety.
 */
export function createSSEParser(onEvent) {
  let buffer = '';
  let eventName = null;
  let dataLines = [];

  function dispatchBlock() {
    if (eventName === null && dataLines.length === 0) return;
    const raw = dataLines.join('\n');
    let data = raw;
    if (raw.length > 0) {
      try {
        data = JSON.parse(raw);
      } catch {
        data = raw;
      }
    }
    onEvent({ event: eventName || 'message', data });
    eventName = null;
    dataLines = [];
  }

  function processLine(line) {
    if (line === '') {
      dispatchBlock();
      return;
    }
    if (line.startsWith(':')) return;

    const colonIndex = line.indexOf(':');
    const field = colonIndex === -1 ? line : line.slice(0, colonIndex);
    let value = colonIndex === -1 ? '' : line.slice(colonIndex + 1);
    if (value.startsWith(' ')) value = value.slice(1);

    if (field === 'event') eventName = value;
    else if (field === 'data') dataLines.push(value);
  }

  function push(text) {
    if (!text) return;
    buffer += text;

    let start = 0;
    for (let index = 0; index < buffer.length; index += 1) {
      const code = buffer.charCodeAt(index);
      if (code === 10) {
        processLine(buffer.slice(start, index));
        start = index + 1;
      } else if (code === 13) {
        if (index + 1 >= buffer.length) {
          // Hold trailing '\r' in case '\n' arrives at the start of the next chunk.
          break;
        }
        processLine(buffer.slice(start, index));
        if (buffer.charCodeAt(index + 1) === 10) index += 1;
        start = index + 1;
      }
    }
    buffer = buffer.slice(start);
  }

  function end() {
    if (buffer.length > 0) {
      const line = buffer.endsWith('\r') ? buffer.slice(0, -1) : buffer;
      buffer = '';
      processLine(line);
    }
    dispatchBlock();
  }

  return { push, end };
}

/**
 * Stream and parse an SSE fetch Response body using TextDecoder.
 */
export async function parseSSEResponse(response, onEvent, signal) {
  const parser = createSSEParser(onEvent);

  if (!response?.body || typeof response.body.getReader !== 'function') {
    if (signal?.aborted) return;
    const text = await response.text();
    if (signal?.aborted) return;
    parser.push(text);
    parser.end();
    return;
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder('utf-8');
  const onAbort = () => {
    reader.cancel().catch(() => {});
  };
  signal?.addEventListener('abort', onAbort, { once: true });

  try {
    while (true) {
      if (signal?.aborted) return;
      const { value, done } = await reader.read();
      if (signal?.aborted) return;
      if (done) break;
      if (value) {
        parser.push(decoder.decode(value, { stream: true }));
      }
    }
    if (signal?.aborted) return;
    const tail = decoder.decode();
    if (tail) parser.push(tail);
    parser.end();
  } finally {
    signal?.removeEventListener('abort', onAbort);
  }
}
