# Orbitarium Frontend Design Specification

## 1. Design Tokens (CSS Custom Properties)

### 1.1 Palette (colorblind-safe, contrast ratios for text on panels)

```css
:root {
  /* Base */
  --bg-deep:       #05070D;   /* page background */
  --bg-panel:      #0A0E17;   /* panel surface */
  --bg-elevated:   #111722;   /* raised card / drawer */
  --text-primary:  #E8EBF0;   /* 16.15:1 on --bg-panel */
  --text-muted:    #7A8494;   /* 5.11:1 */
  --text-dim:      #778393;   /* 5.01:1 (4.66:1 on --bg-elevated) */

  /* Accents */
  --accent-amber:  #D4A843;   /* citations, highlights (8.71:1) */
  --accent-cyan:   #3DBFC6;   /* data lines, links (8.70:1) */
  --accent-amber-dim:  rgba(212,168,67,0.25);
  --accent-cyan-dim:   rgba(61,191,198,0.25);

  /* Category colors (6) — Okabe-Ito, CVD-safe */
  --cat-solar_system:   #E69F00;  /* orange */
  --cat-stars_galaxies: #56B4E9;  /* sky blue */
  --cat-cosmology:      #CC79A7;  /* reddish purple */
  --cat-missions:       #009E73;  /* bluish green */
  --cat-instruments:    #F0E442;  /* yellow */
  --cat-space_science:  #D55E00;  /* vermillion */

  /* Status */
  --status-error: #E85D5D;   /* 5.66:1 */
  --status-warn:  #E8C000;   /* 11.00:1 */
  --status-ok:    #3DBFC6;   /* 8.70:1 */
}
```

Contrast ratios below use WCAG relative luminance and are computed against `--bg-panel` (#0A0E17); `--text-dim` also passes on `--bg-elevated` at 4.66:1. **Agencies are never encoded by color** — show the agency label or a two-letter monogram in text. A star highlight is a white core plus an amber ring; hovering it names the category in text.

| Token | Color | Contrast on `--bg-panel` |
|---|---|---:|
| `--text-primary` | `#E8EBF0` | 16.15:1 |
| `--text-muted` | `#7A8494` | 5.11:1 |
| `--text-dim` | `#778393` | 5.01:1 |
| `--accent-amber` | `#D4A843` | 8.71:1 |
| `--accent-cyan` | `#3DBFC6` | 8.70:1 |
| `--status-error` | `#E85D5D` | 5.66:1 |
| `--status-warn` | `#E8C000` | 11.00:1 |
| `--status-ok` | `#3DBFC6` | 8.70:1 |
| `--cat-solar_system` | `#E69F00` | 8.57:1 |
| `--cat-stars_galaxies` | `#56B4E9` | 8.36:1 |
| `--cat-cosmology` | `#CC79A7` | 6.30:1 |
| `--cat-missions` | `#009E73` | 5.64:1 |
| `--cat-instruments` | `#F0E442` | 14.60:1 |
| `--cat-space_science` | `#D55E00` | 4.99:1 |

### 1.2 Typography (via @fontsource packages)

| Role | Font | Package | Scale (clamp) | Line-height |
|------|------|---------|---------------|-------------|
| Display | **DM Serif Display** | `@fontsource/dm-serif-display` | `clamp(2rem, 5vw, 3.5rem)` | 1.1 |
| Body | **IBM Plex Sans** | `@fontsource/ibm-plex-sans` | `clamp(0.9rem, 1.5vw, 1rem)` | 1.6 |
| Mono / HUD | **JetBrains Mono** | `@fontsource/jetbrains-mono` | `0.85rem` | 1.4 |

```css
:root {
  --font-display: "DM Serif Display", Georgia, serif;
  --font-body:    "IBM Plex Sans", system-ui, sans-serif;
  --font-mono:    "JetBrains Mono", monospace;
}
```

### 1.3 Spacing, Radii, Borders, Elevation, Motion

```css
:root {
  /* Spacing scale (4px base) */
  --space-1: 0.25rem;  --space-2: 0.5rem;  --space-3: 0.75rem;
  --space-4: 1rem;     --space-5: 1.5rem;  --space-6: 2rem;
  --space-8: 3rem;     --space-10: 4rem;

  /* Radii */
  --radius-sm: 4px;  --radius-md: 8px;  --radius-lg: 12px;  --radius-full: 9999px;

  /* Borders */
  --border-hair: 1px solid rgba(232,235,240,0.08);
  --border-soft: 1px solid rgba(232,235,240,0.16);

  /* Elevation (box-shadow) */
  --elev-1: 0 2px 8px -2px rgba(0,0,0,0.4);
  --elev-2: 0 8px 24px -4px rgba(0,0,0,0.5);
  --elev-3: 0 16px 48px -8px rgba(0,0,0,0.6);

  /* Motion */
  --dur-fast:    120ms;  --ease-out:  cubic-bezier(0.2, 0.8, 0.2, 1);
  --dur-normal:  240ms;  --ease-in:   cubic-bezier(0.4, 0, 1, 1);
  --dur-slow:    400ms;  --ease-spring: cubic-bezier(0.34, 1.56, 0.64, 1);
  --dur-glide:   900ms;  --ease-glide: cubic-bezier(0.25, 0.46, 0.45, 0.94);

}

@media (prefers-reduced-motion: reduce) {
  :root {
    --dur-fast: 0ms; --dur-normal: 0ms; --dur-slow: 0ms; --dur-glide: 0ms;
  }
}
```

---

## 2. Layout Per Breakpoint

| Breakpoint | Answer Panel | Top Bar | Bottom Timeline | Filters |
|------------|--------------|---------|-----------------|---------|
| **1920** (desktop XL) | Docked right, 480px | Full width | Full width, 72px | Inline chips in top bar |
| **1280** (desktop) | Docked right, 440px | Full width | Full width, 72px | Inline chips in top bar |
| **768** (tablet) | Docked right, 380px | Full width | Full width, 64px | Collapsible drawer |
| **360** (mobile) | Draggable bottom sheet (max 85vh) | Compact (hamburger + title) | Compact bar, 48px | Collapsible drawer |

### 2.1 ASCII Wireframes

**Desktop — Landing**
```
+----------------------------------------------------------+
|  [≡] Orbitarium                         [Ask] [Orrery]  |
|                                                          |
|                                                          |
|                     .  *  .  *  .                        |
|                  *  .  *   .   *  .      (galaxy drift)  |
|                     .   *  .    *                        |
|                                                          |
|                                                          |
|                    ┌──────────────────┐                   |
|                    │  Ask the stars   │  ← centered input |
|                    └──────────────────┘                   |
|                                                          |
|     [Sputnik 1] [Apollo 11] [JWST] [Europa] [Chandrayaan-3] |
|     [Voyager 1] [Perseverance] [CMB]                       |
|                                                          |
|  [category ▼] [agency ▼]  timeline ──────────────────►   |
+----------------------------------------------------------+
```

**Desktop — Answering**
```
+----------------------------------------------------------+
|  [≡] Orbitarium                         [Ask] [Orrery]  |
|                                                          |
|  GALAXY (70%)                          ANSWER PANEL (30%)|
|  . * camera eases * .           ┌────────────────────┐   |
|    retrieved stars brighten     │ ◄ streaming text  │   |
|    lines to citations [1][2]    │                    │   |
|                                 │  Sources:          │   |
|                                 │  [1] Sputnik 1     │   |
|                                 │  [2] Vostok 1      │   |
|                                 └────────────────────┘   |
|                                                          |
|  [category ▼] [agency ▼]  timeline ──────────────────►   |
+----------------------------------------------------------+
```

**Mobile — Landing**
```
+------------------+
| ☰ Orbitarium     |
|                  |
|   *  .  *  .     |
|  .     *   .     |  ← galaxy fills viewport
|   *  .     *     |
|                  |
| ┌──────────────┐ |
| │ Ask the stars│ |  ← input
| └──────────────┘ |
|                  |
| [Sputnik 1] [JWST] ...  ← horizontal scroll chips
|                  |
| [Filters ▼]  timeline ──► |
+------------------+
```

**Mobile — Answering (bottom sheet)**
```
+------------------+
|  GALAXY (dimmed) |
|                  |
|  +------------+  |  ← bottom sheet handle
|  │ Streaming  │  |
|  │ answer...  │  |
|  │ [1] [2]    │  |  ← swipe up for full, down to dismiss
|  +------------+  |
+------------------+
```

**Orrery (desktop)**
```
+----------------------------------------------------------+
|  [≡] Orbitarium                         [Ask] [Orrery]  |
|                                                          |
|                    SUN  ●                                |
|                Mercury  ○                                 |
|              Venus    ○                                   |
|            Earth ● Moon ○                                 |
|              Mars  ○ Phobos Deimos                        |
|            Jupiter ○ Io Europa Ganymede                  |
|              Saturn ○ Titan Enceladus                     |
|              Uranus ○ Titania                             |
|              Neptune ○ Triton                             |
|                                                          |
|  [Click body → asks question → flies to Ask mode]        |
|                                                          |
|  [category ▼] [agency ▼]  timeline ──────────────────►   |
+----------------------------------------------------------+
```

---

## 3. Component List with States

| Component | States | Notes |
|-----------|--------|-------|
| **Ask Input** | idle, hover, focus (amber ring), active (typing), loading (spinner), error (red border), disabled (rate-limited) | Auto-grows height up to 4 lines; Enter submits, Shift+Enter newline |
| **Starter Chip** | idle, hover (amber bg), focus, active (pressed), disabled (no chunks) | 8 chips from `/api/topics`; click → fills input + submits |
| **Filter Chip (category/agency)** | idle, selected (amber border + bg), hover, focus, disabled (count=0) | Single-select per facet; UI prepends an `All` option (omitted from request); chips show count badge |
| **Answer Panel** | empty, streaming (quill indicator), complete, error, refused, degraded_offline | Tokens append; re-parse the accumulated text after each token so split citations render; `aria-live="polite"` |
| **Quill Indicator** | orbiting dot (3 dots, 120° phase) | CSS animation; `prefers-reduced-motion` → static dot |
| **Citation Marker** | idle, hover (star highlights, card peeks), focus (amber ring), active | `[1]` rendered as `<button data-cite="1">[1]</button>` |
| **Source Card** | hidden, peek (hover citation), pinned (focus/click), loading (image) | Title, section, agency, year, image_url, Wikipedia link; ESC closes |
| **Timeline Scrubber** | idle, dragging, hover (tooltip year), focus | Dual-thumb range; sends `year_min/year_max`. Null-year toggle dims null-year stars client-side only; retrieval always includes null-year chunks |
| **Mode Tab** | idle, active (amber underline), hover, focus | Two: Ask / Orrery |
| **Error Banner** | visible, dismissible | Top of panel; `role="alert"`; observatory voice |
| **Refusal State** | off-topic, ungrounded, entity-check | Full panel text; no citations; "Ask again" button |
| **Service Resting** | visible | Degraded note + extractive answer; status `degraded_offline` |

---

## 4. Motion Spec

| Animation | Duration | Easing | Reduced-Motion Alternative |
|-----------|----------|--------|----------------------------|
| Landing intro (title fade + input rise + chips stagger) | 700ms | `--ease-out` | Instant, no stagger |
| Camera glide to retrieved stars (Ask mode) | 900ms | `--ease-glide` | Jump cut |
| Star highlight pulse (citation hover) | 400ms loop | `ease-in-out` | Static brighten |
| Citation line draw (star ↔ panel) | 300ms | `--ease-out` | Instant |
| Answer panel slide-in (desktop) / sheet-up (mobile) | 300ms | `--ease-spring` | Fade only |
| Orrery fly-to (body click → Ask) | 1200ms | `--ease-glide` | Jump + camera set |
| Timeline thumb drag | 0ms (frame-synced) | — | — |
| Filter chip select ripple | 150ms | `--ease-out` | Instant |
| Quill orbit (streaming) | 1200ms infinite | `linear` | Static single dot |

**Implementation**: all durations/easings via CSS custom properties. A single `@media (prefers-reduced-motion: reduce)` ruleset zeros `--dur-*` and disables `@keyframes`; the galaxy becomes a static starfield and all camera moves become jump cuts, while the text UI stays fully interactive.

---

## 5. Performance & Responsiveness Budgets

| Metric | Target | Strategy |
|--------|--------|----------|
| **DPR cap** | 2× desktop, 1.5× mobile | `renderer.setPixelRatio(Math.min(window.devicePixelRatio, cap))` |
| **Point count** | 3,486 (all chunks) | On mobile: stride-subsample only non-highlighted points; retrieved/highlighted points and centroids always render |
| **Tab hidden** | Pause render loop | `document.hidden` → `cancelAnimationFrame` |
| **Initial JS (gzip)** | ≤ 400 KB | Vite code-split: Three.js lazy, Orrery lazy, GSAP only for scroll |
| **FPS** | 60 desktop / 30+ mid-mobile | `requestAnimationFrame`; fixed timestep for drift |
| **Lighthouse Mobile** | Perf ≥ 85, A11y ≥ 95 | Preload fonts, defer WebGL init until after LCP |
| **LCP** | < 2.5 s | Paint title + input + chips **before** `initGalaxy()` |
| **WebGL init** | After first paint | `requestIdleCallback(() => initGalaxy())` |

**Mobile point budget**: 3,486 → ~1,200 non-highlighted points (stride 3). Every retrieved/highlighted point and all 326 centroids always render as larger labeled sprites.

---

## 6. Accessibility

| Requirement | Implementation |
|-------------|----------------|
| **Keyboard path** | Tab order: mode tabs → input → starter chips → filter drawer → timeline → panel → citations → source card → close |
| **Visible focus** | 2px solid `--accent-amber` outline, offset 2px |
| **Streaming answer** | `aria-live="polite"` on answer container; tokens appended to text node |
| **Citations as buttons** | `<button data-cite="n" aria-label="Open source n">[n]</button>`; citation markers are re-parsed from the accumulated answer after every token, so `[1][` + `3]` becomes `[1][3]` |
| **Text-only fallback** | `#no-webgl` overlay (HTML panel with full chat, filters, timeline); auto-shown **only** when `WebGLRenderingContext` is unavailable. `prefers-reduced-motion` keeps WebGL and uses a static galaxy |
| **Contrast** | Text on panels ≥ 4.5:1 (AA); large text and UI graphics ≥ 3:1; focus ring 3:1 against adjacent |
| **Screen reader** | Galaxy has `aria-hidden="true"`; orrery bodies have `role="button" aria-label="Jupiter, click to ask"` |
| **Motion** | All animation respects `prefers-reduced-motion`; no auto-play video/audio |

---

## 7. Frontend Architecture

### 7.1 Folder Tree

```
frontend/
├── index.html
├── package.json
├── vite.config.js
├── public/
│   └── favicon.svg
├── src/
│   ├── main.js                 # App bootstrap, router, WebGL guard
│   ├── api.js                  # SSE parser, fetch wrappers
│   ├── state.js                # Tiny store (signals or Proxy)
│   ├── styles/
│   │   ├── tokens.css          # Design tokens (Section 1)
│   │   ├── base.css            # Reset, typography, focus
│   │   └── components.css      # Component styles
│   ├── scene/
│   │   ├── camera.js           # CameraController (glide, lookAt, fit)
│   │   ├── galaxy.js           # GalaxyPoints (Points + ShaderMaterial)
│   │   └── orrery.js           # OrreryScene (Sun, planets, moons)
│   ├── ui/
│   │   ├── AskInput.js
│   │   ├── StarterChips.js
│   │   ├── FilterChips.js
│   │   ├── AnswerPanel.js
│   │   ├── CitationMarker.js
│   │   ├── SourceCard.js
│   │   ├── TimelineScrubber.js
│   │   ├── ModeTabs.js
│   │   └── ErrorBanner.js
│   └── utils/
│       ├── color.js            # Category → token mapping
│       ├── format.js           # Year, number formatting
│       └── a11y.js             # Focus trap, live region helpers
```

### 7.2 Responsibilities & Data Flow

| File | Responsibility | Talks to |
|------|----------------|----------|
| `main.js` | Mounts UI, creates `SceneManager`, handles WebGL fallback | all |
| `api.js` | `postChat()`, `getTopics()`, `getMap()`, `parseSSE()` | `state.js` |
| `state.js` | Reactive store: `query`, `history`, `answer`, `sources`, `filters`, `yearRange`, `mode`, `status` | UI + Scene |
| `scene/camera.js` | `glideTo(points[])`, `lookAt(centroid)`, `fitAll()` | `galaxy.js` |
| `scene/galaxy.js` | `Points` cloud; `highlight(ids[])`, `dimExcept(ids[])`, `setFilters(filters)`, `setYearRange(min,max)` | `camera.js` |
| `scene/orrery.js` | Planet meshes, orbits, click → `state.ask(bodyQuestion)` | `state.js` |
| `ui/*.js` | Read/write `state`, emit DOM events | `state.js` |

**Data flow**: User types → `AskInput` → `state.query` → `api.postChat()` → SSE → `state.sources` + `state.answer` → `AnswerPanel` streams + `Galaxy.highlight(sourceChunkIds)` → citation hover → `Galaxy.highlight(single)` + `SourceCard.show()`. `AnswerPanel` concatenates every `token` and re-parses the full accumulated string after each event, so citations split across tokens still become buttons. Plain JavaScript modules only — no TypeScript, no `tsc`.

---

## 8. API Contract (captured fixtures)

The `frontend/fixtures/` directory contains the exact captured JSON and raw SSE
response bodies. Keep the frontend parser aligned with those files.

### `GET /api/topics` and `GET /healthz`

`topics.json` has `eras`, `regions`, `starter_questions`, `app`, `facets`,
`year_range`, `total_chunks`, `is_space`, and `offline_dev_mode`. In this capture,
`eras` and `regions` are `['All']`; there are 8 starter questions, category and
agency facets, a year range of `[964, 2024]`, and 3,486 chunks. A facet is
`{key, metadata_field, label, values}`; each value is
`{value, label, count}`. `healthz.json` has `status`, `app`, `total_chunks`,
`map`, `embedding_model`, `reranker_model`, `gemini_model`,
`gemini_fallback_model`, `gemini_configured`, `is_space`, and
`offline_dev_mode`. Use the fixture for exact captured values.

### `GET /api/map`

The full response is columnar; `map_meta.json` intentionally stores only
`version: 1`, `n: 3486`, the sorted response `keys`, and 3 sample rows. Each row
has `index`, `x`, `y`, `z`, `title_idx`, `title`, `category`, `agency`, and
nullable `year`. Do not use this metadata fixture as the full map payload.

### `POST /api/chat`

Requests use `message`, optional `history`, `filters` (a string-to-string
object), `year_min`, and `year_max`. A captured filtered request uses
`filters: {"category":"missions"}`, `year_min: 1950`, and `year_max: 1960`.

The four captured `.sse` files contain raw `event: name` / `data: JSON` records.
Observed event data shapes:

| Event | Exact captured data shape |
|---|---|
| `sources` | Array of `{id: integer, chunk_id: integer, title: string, section: string, url: string, category: string, agency: string, year: integer, image_url: string, score: float}` |
| `status` | `{text: string}` |
| `token` | `{text: string}`; append fragments in order |
| `done` | `{sources: array, model: string, status: string}`; each legacy source is `{citation_id: integer, title: string, section: string, url: string, era: string, region: string, approx_years: string, score: float}` |

Captured `done.status` values are `success`, `refused_off_topic`, and
`ungrounded_rejected`. The `sources` event and `done.sources` are distinct
payload shapes. `image_url` is a string in the captured source objects. Event
presence and order are recorded per fixture in `frontend/fixtures/README.md`.

---
## 9. Orrery Scene Units & Data

**Scene units and motion**: Sun display radius is `0.9`. Planet orbit radius is
`3 * sqrt(AU)`; planet display radius is
`0.15 * (R_planet / R_earth)^0.45`. Moon orbit radius is the parent planet's
display radius times `(2.5 + 1.2 * moon_index)` (index starts at 0 per parent);
moon display radii are in `[0.03, 0.06]`. Periods are real days. Angular speed
uses one global multiplier: `ω = 2.0 / sqrt(period_days)` radians/second.

For collision clearance, planet orbit planes occupy separate `z` lanes 4 scene
units apart; each moon ring is in a parent-local vertical plane containing the
Sun-parent radial axis. Moon rings have 0.01-unit stroke width. This keeps the
nested diagram readable while retaining the specified radii. The table's
Wikipedia title is **only** for source lookup; clicking a body asks
`Tell me about {display name}` (for example, `Tell me about Europa`).

The values and title lookups were computed and checked against
`data/orbitarium/metadata.json`. The verification checks body clearances against
other bodies and orbit paths (excluding a body's own path, which it necessarily
lies on); it reports zero collisions and zero missing titles.

| Display name | Type | Parent | Orbit radius | Display radius | Period (days) | ω (rad/s) | Metadata title (source lookup) |
|---|---|---|---:|---:|---:|---:|---|
| Sun | star | — | — | 0.900 | — | — | Sun |
| Mercury | planet | Sun | 1.866 | 0.097 | 87.97 | 0.2132 | Mercury (planet) |
| Venus | planet | Sun | 2.551 | 0.147 | 224.7 | 0.1334 | Venus |
| Earth | planet | Sun | 3.000 | 0.150 | 365.25 | 0.1046 | Earth |
| Moon | moon | Earth | 0.375 | 0.050 | 27.32 | 0.3826 | Moon |
| Mars | planet | Sun | 3.704 | 0.113 | 686.98 | 0.0763 | Mars |
| Phobos | moon | Mars | 0.282 | 0.030 | 0.3189 | 3.5416 | Phobos (moon) |
| Deimos | moon | Mars | 0.418 | 0.030 | 1.2624 | 1.7800 | Deimos (moon) |
| Jupiter | planet | Sun | 6.844 | 0.445 | 4332.59 | 0.0304 | Jupiter |
| Io | moon | Jupiter | 1.113 | 0.040 | 1.769 | 1.5037 | Io (moon) |
| Europa | moon | Jupiter | 1.647 | 0.040 | 3.551 | 1.0613 | Europa (moon) |
| Ganymede | moon | Jupiter | 2.181 | 0.060 | 7.155 | 0.7477 | Ganymede (moon) |
| Saturn | planet | Sun | 9.287 | 0.412 | 10759.2 | 0.0193 | Saturn |
| Enceladus | moon | Saturn | 1.030 | 0.030 | 1.37 | 1.7087 | Enceladus |
| Titan | moon | Saturn | 1.525 | 0.060 | 15.945 | 0.5009 | Titan (moon) |
| Uranus | planet | Sun | 13.142 | 0.280 | 30688.5 | 0.0114 | Uranus |
| Titania | moon | Uranus | 0.700 | 0.040 | 8.706 | 0.6778 | Titania (moon) |
| Neptune | planet | Sun | 16.451 | 0.276 | 60182 | 0.0082 | Neptune |
| Triton | moon | Neptune | 0.690 | 0.040 | 5.877 | 0.8250 | Triton (moon) |

---
## 10. Build Slices

| Slice | Scope | Files / acceptance criteria | Model |
|---|---|---|---|
| **7. Scaffold + Design System + Serving** | Plain JavaScript (`.js`) + Vite + Three.js; no TypeScript or `tsc`. Multi-stage Docker build: `node:20-alpine` builds `frontend/dist`, then copies it into the Python image; Hugging Face Space serves on port 7860. | `frontend/package.json`, `vite.config.js`, `.js` app modules, CSS tokens/base, `Dockerfile`; `npm run build` produces `frontend/dist`, FastAPI serves `/`, no console errors. | Plain wiring |
| **8. Landing + Galaxy Renderer** | Full-viewport WebGL; `/api/map`; category color, size attenuation, centroid labels. | 3,486 points at 60 fps desktop; hover names category in text; reduced motion is static (no drift/twinkle/glide); LCP < 2.5s. | Hard visuals |
| **9. Chat Panel + SSE Wiring** | Input, starters, answer panel, SSE parser, state, errors/refusals. Cold-start screen reads **“Waking the observatory”**, polls `/healthz`, shows progress text, and proceeds automatically when healthy. | Ask Sputnik → captured event sequence works; refusal and rate-limit states work; accumulated answer is re-parsed after every token so split `[n]` citations render. | Plain wiring |
| **10. Sources, Citations, Star Highlighting** | Citation buttons; source card with title, section, agency, year, image, and **“Wikipedia (CC BY-SA 4.0)”** attribution linked to the article URL. | Hover/focus highlights star (white core, amber ring), draws line, and opens card; category is named in text; keyboard and ESC behavior work. | Hard visuals |
| **11. Orrery** | 19 bodies, calculated scene units and parent-child motion; click transitions to Ask mode. | Clicking Europa submits `Tell me about Europa`; Ask/Orrery are the only modes; reduced-motion mode uses jump cuts. | Hard visuals |
| **12. Filters + Timeline** | Single-select facets, each with `All`; dual-thumb year range; null-year display toggle. | `filters` is a string-to-string dictionary; null-year toggle dims stars client-side only and retrieval always includes null-year chunks. | Plain wiring |
| **13. Mobile + A11y + Fallback + Perf** | Bottom sheet, filter drawer, compact timeline, reduced-motion handling, WebGL fallback, DPR cap, hidden-tab pause, code splitting. | Mobile stride-subsamples only non-highlighted points; retrieved/highlighted points always render. Static galaxy for reduced motion; `#no-webgl` text fallback only when WebGL is unavailable. | Hard visuals |
| **14. Playwright Screenshots + Critique Loop** | Python Playwright script run inside `.venv`; screenshots for 360, 768, and 1280 widths in landing/answering/orrery states. No `playwright.config.ts` and no CI step. | Screenshots captured; no layout shift > 5px; all states reviewed and critique notes generated. | Plain wiring |

---
## 11. Out of Scope

- User accounts / authentication / history persistence
- Theme switcher (dark-only by design)
- Analytics / telemetry
- Multi-language / i18n
- Collaborative features
- Offline PWA / service worker
- Custom shader editor

---

## Section Headings & Line Count

1. Design Tokens
2. Layout Per Breakpoint
3. Component List with States
4. Motion Spec
5. Performance & Responsiveness Budgets
6. Accessibility
7. Frontend Architecture
8. API Contract
9. Orrery Scene Units & Data
10. Build Slices
11. Out of Scope

**Total lines: 471** (including tables, code blocks, wireframes)
