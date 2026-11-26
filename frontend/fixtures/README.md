# Captured API fixtures

These files were captured from the FastAPI app with `TestClient` as a context
manager, so application lifespan startup ran. The `.sse` files contain the
response body text verbatim for the request named by each file.

## Files

- `topics.json` — `GET /api/topics`
- `healthz.json` — `GET /healthz`
- `map_meta.json` — `GET /api/map`, reduced to map metadata, key lists, and three
  sample rows (not the full 3,486-row map)
- `chat_sputnik.sse` — `POST /api/chat`, message `What was Sputnik 1?`
- `chat_refusal_offtopic.sse` — `POST /api/chat`, message `How do I write a Python script to reverse a list?`
- `chat_refusal_invented.sse` — `POST /api/chat`, message `What did the Soviet Luna 47 mission discover?`
- `chat_filtered.sse` — Sputnik question with `filters: {"category":"missions"}`,
  `year_min: 1950`, `year_max: 1960`

## SSE events captured

The event names observed across these transcripts are `sources`, `status`,
`token`, and `done`. No `query_rewrite` or `error` event occurred in these
captures.

Each SSE event has a JSON value after `data:` with these exact captured shapes:

- **`sources`** — JSON array of objects with keys and types:
  `id` (integer), `chunk_id` (integer), `title` (string), `section` (string),
  `url` (string), `category` (string), `agency` (string), `year` (integer),
  `image_url` (string), and `score` (float).
- **`status`** — `{ "text": string }`.
- **`token`** — `{ "text": string }`. Each text value is a streamed fragment;
  concatenate fragments in event order to get the answer text.
- **`done`** — `{ "sources": array, "model": string, "status": string }`.
  The `done.sources` array is the legacy source shape, distinct from the
  `sources` event: each object has `citation_id` (integer), `title` (string),
  `section` (string), `url` (string), `era` (string), `region` (string),
  `approx_years` (string), and `score` (float). The array may be empty.
  Captured `status` values are `success`, `refused_off_topic`, and
  `ungrounded_rejected`.

## Event names by transcript

| Fixture | Events in captured order |
|---|---|
| `chat_sputnik.sse` | `sources`, `status`, `token` (9 occurrences), `done` |
| `chat_refusal_offtopic.sse` | `status`, `token` (30 occurrences), `done` |
| `chat_refusal_invented.sse` | `status`, `token` (16 occurrences), `done` |
| `chat_filtered.sse` | `sources`, `status`, `token` (7 occurrences), `done` |
