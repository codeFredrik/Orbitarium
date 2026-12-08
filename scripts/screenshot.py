#!/usr/bin/env python3
"""Capture the Orbitarium landing page, chat states, and Slice 10 star-highlight/card states."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
VIEWPORTS = [
    (360, 740, 2, True),
    (768, 1024, 1, False),
    (1280, 800, 1, False),
    (1920, 1080, 1, False),
]
CHROMIUM_ARGS = (
    []
    if sys.platform == "win32"
    else [
        "--use-gl=angle",
        "--use-angle=swiftshader",
        "--enable-unsafe-swiftshader",
        "--ignore-gpu-blocklist",
    ]
)


def build_url(url: str, *, bare: bool = False, api_base: str | None = None) -> str:
    parts = urlsplit(url)
    params = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if k not in ("debug", "bare", "api")
    ]
    tokens = [f"{urlencode({k: v})}" if v else k for k, v in params]
    if api_base:
        tokens.append(urlencode({"api": api_base}))
    if bare:
        tokens.append("bare")
    tokens.append("debug")
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "&".join(tokens), parts.fragment))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:4173/")
    parser.add_argument("--out", default="shots")
    return parser.parse_args()


def wait_camera_settled(page, timeout_ms: int = 3000) -> None:
    page.wait_for_function(
        "() => !window.__galaxy || window.__galaxy.getCameraVelocity?.() === 0",
        polling=50,
        timeout=timeout_ms,
    )


def wait_card_media_settled(page, timeout_ms: int = 4000) -> None:
    try:
        page.wait_for_function(
            """() => {
              const media = document.querySelector('#source-card .source-card-media');
              if (!media || media.hidden) return true;
              const img = media.querySelector('img');
              return Boolean(img && img.complete);
            }""",
            polling=100,
            timeout=timeout_ms,
        )
        page.evaluate(
            """async () => {
              const media = document.querySelector('#source-card .source-card-media');
              const img = media?.querySelector('img');
              if (!media || media.hidden || !img) return;
              if (img.naturalWidth === 0) {
                media.hidden = true;
                return;
              }
              if (typeof img.decode === 'function') {
                await img.decode().catch(() => {});
              }
            }"""
        )
    except PlaywrightError:
        pass


def measure_readout_bounds(page, *, width: int, height: int) -> dict:
    return page.evaluate(
        """({ width, height }) => {
          const reticle = document.querySelector('.star-reticle');
          const readout = document.querySelector('.reticle-readout');
          if (!reticle || reticle.hidden || !readout) {
            return { visible: false, pass: false };
          }
          const r = readout.getBoundingClientRect();
          const pass = r.left >= 8 && r.right <= width - 8 && r.top >= 8 && r.bottom <= height - 8;
          return {
            visible: true,
            left: Number(r.left.toFixed(1)),
            top: Number(r.top.toFixed(1)),
            right: Number(r.right.toFixed(1)),
            bottom: Number(r.bottom.toFixed(1)),
            text: readout.textContent.trim(),
            pass,
          };
        }""",
        {"width": width, "height": height},
    )


def finish_and_screenshot(
    page,
    output: Path,
    *,
    bare: bool = False,
    azimuth_deg: float | None = None,
) -> None:
    azimuth_rad = None if azimuth_deg is None else azimuth_deg * 3.141592653589793 / 180.0
    rendered = page.evaluate(
        """({ bare, azimuthRad }) => new Promise((resolve) => {
          if (!window.__galaxy) { resolve(false); return; }
          window.__galaxy.setAutoRotate(false);
          if (azimuthRad !== null) window.__galaxy.setAzimuth(azimuthRad);
          window.__galaxy.stop();
          window.__galaxy.renderOnce();
          requestAnimationFrame(() => requestAnimationFrame(() => resolve(true)));
        })""",
        {"bare": bare, "azimuthRad": azimuth_rad},
    )
    if rendered:
        print("[capture] WebGL render loop paused after renderOnce() + 2 animation frames")
    output.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(output), full_page=False, timeout=30000)
    print(f"[capture] wrote {output}")


def attach_console(page, tag: str, messages: list[str]) -> None:
    def on_console(message) -> None:
        if message.type in ("error", "warning"):
            messages.append(f"[{tag}] console.{message.type}: {message.text}")

    def on_page_error(error) -> None:
        messages.append(f"[{tag}] console.error (page exception): {error}")

    page.on("console", on_console)
    page.on("pageerror", on_page_error)


def open_ready_page(
    browser,
    *,
    url: str,
    width: int,
    height: int,
    device_scale_factor: int = 1,
    mobile: bool = False,
    reduced_motion: bool = False,
    disable_webgl: bool = False,
    bare: bool = False,
    api_base: str | None = None,
    wait_for_chat: str | None = None,
    tag: str,
    messages: list[str],
):
    context = browser.new_context(
        viewport={"width": width, "height": height},
        device_scale_factor=device_scale_factor,
        is_mobile=mobile,
        has_touch=mobile,
        reduced_motion="reduce" if reduced_motion else "no-preference",
    )
    page = context.new_page()
    attach_console(page, tag, messages)

    if disable_webgl:
        page.add_init_script(
            """(() => {
              const original = HTMLCanvasElement.prototype.getContext;
              HTMLCanvasElement.prototype.getContext = function(type, ...args) {
                if (type === 'webgl' || type === 'webgl2' || type === 'experimental-webgl') return null;
                return original.call(this, type, ...args);
              };
            })();"""
        )

    target_url = build_url(url, bare=bare, api_base=api_base)
    try:
        page.goto(target_url, wait_until="domcontentloaded", timeout=30000)
    except PlaywrightError as error:
        print(f"[capture] navigation warning for {tag}: {error}")

    page.wait_for_function(
        "() => ['ready', 'fallback'].includes(document.documentElement.dataset.galaxy)",
        polling=100,
        timeout=15000,
    )
    if wait_for_chat == "waking":
        page.wait_for_function(
            "() => document.documentElement.dataset.chat === 'waking'",
            polling=100,
            timeout=15000,
        )
    else:
        page.wait_for_function(
            "() => !!document.documentElement.dataset.chat && document.documentElement.dataset.chat !== 'probing'",
            polling=100,
            timeout=15000,
        )
    return context, page


def capture_page(
    browser,
    *,
    url: str,
    output: Path,
    width: int,
    height: int,
    device_scale_factor: int = 1,
    mobile: bool = False,
    reduced_motion: bool = False,
    disable_webgl: bool = False,
    open_ideas: bool = False,
    open_pill: bool = False,
    ask_idea_match: str | None = None,
    ask_question: str | None = None,
    api_base: str | None = None,
    wait_for_chat: str | None = None,
    wait_glide: bool = False,
    bare: bool = False,
    azimuth_deg: float | None = None,
    messages: list[str],
) -> None:
    tag = output.name
    print(
        f"[capture] {tag}: {width}x{height}, dpr={device_scale_factor}, "
        f"reduced_motion={reduced_motion}, webgl_disabled={disable_webgl}, bare={bare}, azimuth={azimuth_deg}"
    )
    context, page = open_ready_page(
        browser,
        url=url,
        width=width,
        height=height,
        device_scale_factor=device_scale_factor,
        mobile=mobile,
        reduced_motion=reduced_motion,
        disable_webgl=disable_webgl,
        bare=bare,
        api_base=api_base,
        wait_for_chat=wait_for_chat,
        tag=tag,
        messages=messages,
    )

    if open_ideas or ask_idea_match:
        page.wait_for_function("() => !document.querySelector('#ideas-toggle')?.hidden", polling=100, timeout=10000)
        page.locator("#ideas-toggle").click()
        page.wait_for_function("() => !document.querySelector('#ideas-panel')?.hidden", polling=100, timeout=5000)
        if open_ideas and not ask_idea_match:
            box_info = page.evaluate(
                """() => {
                  const r = document.querySelector('#ideas-panel').getBoundingClientRect();
                  return {
                    left: r.left, top: r.top, right: r.right, bottom: r.bottom,
                    width: r.width, height: r.height,
                    vw: window.innerWidth, vh: window.innerHeight,
                  };
                }"""
            )
            print(f"[capture] ideas panel box: {box_info}")

    if ask_idea_match:
        page.locator(".idea-row", has_text=ask_idea_match).first.click()
        try:
            page.wait_for_function("() => document.documentElement.dataset.chat === 'done'", polling=100, timeout=20000)
        except PlaywrightError:
            diag = page.evaluate("() => ({ chat: document.documentElement.dataset.chat, turnState: document.documentElement.dataset.turnState, turns: document.querySelectorAll('.turn').length, text: document.querySelector('.turn-answer')?.textContent?.slice(0, 80) })")
            print(f"[capture] TIMEOUT diag for {tag}: {diag}, console={messages[-5:]}")
            raise
        page.wait_for_function(
            "() => document.documentElement.classList.contains('chatting') && !document.querySelector('#chat-panel')?.hidden",
            polling=100,
            timeout=5000,
        )

    if ask_question:
        ask_input = page.locator("#ask-input")
        ask_input.fill(ask_question)
        ask_input.press("Enter")
        expected = wait_for_chat or "done"
        page.wait_for_function(
            "(target) => document.documentElement.dataset.chat === target",
            arg=expected,
            polling=100,
            timeout=20000,
        )
        page.wait_for_function(
            "() => document.documentElement.classList.contains('chatting') && !document.querySelector('#chat-panel')?.hidden",
            polling=100,
            timeout=5000,
        )

    if open_pill:
        page.locator("#status-pill").click()
        page.wait_for_function("() => !document.querySelector('#status-note')?.hidden", polling=100, timeout=5000)

    if wait_glide:
        wait_camera_settled(page, timeout_ms=3000)

    finish_and_screenshot(page, output, bare=bare, azimuth_deg=azimuth_deg)
    page.evaluate("() => window.__galaxy?.dispose?.()")
    context.close()


def measure_framing_bounds(page, *, width: int, height: int) -> dict:
    return page.evaluate(
        """({ width, height }) => {
          const pts = window.__galaxy?.getHighlightScreenPositions?.() || [];
          const panel = document.querySelector('#chat-panel');
          const panelRect = panel ? panel.getBoundingClientRect() : null;
          const panelWidth = width > 768 && panelRect ? (width - panelRect.left) : 0;
          const xs = pts.map((p) => p.x);
          const ys = pts.map((p) => p.y);
          const minX = xs.length ? Math.min(...xs) : null;
          const maxX = xs.length ? Math.max(...xs) : null;
          const minY = ys.length ? Math.min(...ys) : null;
          const maxY = ys.length ? Math.max(...ys) : null;
          const ok = width > 768
            ? (pts.length > 0 && minX >= width * 0.05 && maxX <= (width - panelWidth - 24) && minY >= height * 0.08 && maxY <= height * 0.92)
            : (pts.length > 0 && minY >= height * 0.06 && maxY <= height * 0.36);
          return {
            count: pts.length,
            panelWidth,
            minX: minX !== null ? Number(minX.toFixed(1)) : null,
            maxX: maxX !== null ? Number(maxX.toFixed(1)) : null,
            minY: minY !== null ? Number(minY.toFixed(1)) : null,
            maxY: maxY !== null ? Number(maxY.toFixed(1)) : null,
            minPctX: minX !== null ? Number(((minX / width) * 100).toFixed(1)) : null,
            maxPctX: maxX !== null ? Number(((maxX / width) * 100).toFixed(1)) : null,
            minPctY: minY !== null ? Number(((minY / height) * 100).toFixed(1)) : null,
            maxPctY: maxY !== null ? Number(((maxY / height) * 100).toFixed(1)) : null,
            pass: ok,
          };
        }""",
        {"width": width, "height": height},
    )


def measure_card_bounds(page, *, width: int, height: int) -> dict:
    return page.evaluate(
        """({ width, height }) => {
          const card = document.querySelector('#source-card');
          const panel = document.querySelector('#chat-panel');
          const cr = card ? card.getBoundingClientRect() : null;
          const pr = panel ? panel.getBoundingClientRect() : null;
          const marginOk = Boolean(
            cr && !card.hidden &&
            cr.left >= 12 && cr.right <= width - 12 &&
            cr.top >= 12 && cr.bottom <= height - 12
          );
          const overlapOk = width <= 768 ? true : Boolean(cr && pr && cr.right <= pr.left);
          return {
            left: cr ? Number(cr.left.toFixed(1)) : null,
            top: cr ? Number(cr.top.toFixed(1)) : null,
            right: cr ? Number(cr.right.toFixed(1)) : null,
            bottom: cr ? Number(cr.bottom.toFixed(1)) : null,
            panelLeft: pr ? Number(pr.left.toFixed(1)) : null,
            marginPass: marginOk,
            noOverlapDesktopPass: overlapOk,
          };
        }""",
        {"width": width, "height": height},
    )


def run_slice10_captures_and_acceptance(browser, *, url: str, output_dir: Path, written: list[Path], messages: list[str]) -> dict:
    acceptance: dict = {"framing": {}, "cards": {}, "readout": {}}

    # 1. Desktop 1280x800: glide -> hover -> pinned for Apollo 11
    ctx, page = open_ready_page(browser, url=url, width=1280, height=800, tag="cite-1280", messages=messages)
    page.locator("#ideas-toggle").click()
    page.locator(".idea-row", has_text="Apollo 11").first.click()
    page.wait_for_function("() => document.documentElement.dataset.chat === 'done'", polling=100, timeout=20000)
    wait_camera_settled(page, timeout_ms=3000)
    acceptance["framing"]["apollo_1280"] = measure_framing_bounds(page, width=1280, height=800)

    out_glide_1280 = output_dir / "cite-glide-1280.png"
    finish_and_screenshot(page, out_glide_1280)
    written.append(out_glide_1280)

    # Restart rAF briefly so hover/connector transitions run smoothly before freezing frame
    page.evaluate("() => window.__galaxy?.start?.()")
    page.locator(".cite[data-cite='1']").first.hover()
    page.wait_for_function(
        "() => !document.querySelector('#source-card')?.hidden && !document.querySelector('.star-reticle')?.hidden && !document.querySelector('.star-connector')?.hidden",
        polling=50,
        timeout=5000,
    )
    page.wait_for_function(
        "() => getComputedStyle(document.querySelector('#source-card')).opacity === '1' && getComputedStyle(document.querySelector('.star-connector')).strokeDashoffset === '0px'",
        polling=50,
        timeout=3000,
    )
    wait_card_media_settled(page)
    acceptance["readout"]["hover_1280"] = measure_readout_bounds(page, width=1280, height=800)
    out_hover_1280 = output_dir / "cite-hover-1280.png"
    finish_and_screenshot(page, out_hover_1280)
    written.append(out_hover_1280)

    page.evaluate("() => window.__galaxy?.start?.()")
    page.locator(".cite[data-cite='1']").first.click()
    page.wait_for_function(
        "() => document.querySelector('#source-card')?.getAttribute('role') === 'dialog' && getComputedStyle(document.querySelector('#source-card')).opacity === '1'",
        polling=50,
        timeout=3000,
    )
    wait_card_media_settled(page)
    acceptance["cards"]["pinned_1280"] = measure_card_bounds(page, width=1280, height=800)
    out_pinned_1280 = output_dir / "cite-pinned-1280.png"
    finish_and_screenshot(page, out_pinned_1280)
    written.append(out_pinned_1280)
    page.evaluate("() => window.__galaxy?.dispose?.()")
    ctx.close()

    # 2. Mobile 360x740: Apollo 11 glide framing + inline pinned card
    ctx, page = open_ready_page(
        browser, url=url, width=360, height=740, device_scale_factor=2, mobile=True, tag="cite-360", messages=messages
    )
    page.locator("#ideas-toggle").click()
    page.locator(".idea-row", has_text="Apollo 11").first.click()
    page.wait_for_function("() => document.documentElement.dataset.chat === 'done'", polling=100, timeout=20000)
    wait_camera_settled(page, timeout_ms=3000)
    acceptance["framing"]["apollo_360"] = measure_framing_bounds(page, width=360, height=740)

    page.locator(".cite[data-cite='1']").first.click()
    page.wait_for_function(
        "() => document.querySelector('#source-card')?.getAttribute('role') === 'dialog' && !document.querySelector('#source-card').hidden",
        polling=50,
        timeout=3000,
    )
    page.wait_for_function("() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => r(true))))", polling=50)
    wait_card_media_settled(page)
    acceptance["cards"]["pinned_360"] = measure_card_bounds(page, width=360, height=740)
    acceptance["readout"]["pinned_360"] = measure_readout_bounds(page, width=360, height=740)
    out_pinned_360 = output_dir / "cite-pinned-360.png"
    finish_and_screenshot(page, out_pinned_360)
    written.append(out_pinned_360)
    page.evaluate("() => window.__galaxy?.dispose?.()")
    ctx.close()

    # 3. Europa (q02) framing bounds check on both desktop & mobile
    for label, vw, vh, dpr, mob in [("europa_1280", 1280, 800, 1, False), ("europa_360", 360, 740, 2, True)]:
        ctx, page = open_ready_page(
            browser, url=url, width=vw, height=vh, device_scale_factor=dpr, mobile=mob, tag=label, messages=messages
        )
        page.locator("#ideas-toggle").click()
        page.locator(".idea-row", has_text="Europa").first.click()
        page.wait_for_function("() => document.documentElement.dataset.chat === 'done'", polling=100, timeout=20000)
        wait_camera_settled(page, timeout_ms=3000)
        acceptance["framing"][label] = measure_framing_bounds(page, width=vw, height=vh)
        page.evaluate("() => window.__galaxy?.dispose?.()")
        ctx.close()

    # 4. Hover a non-cited star on landing 1280x800
    ctx, page = open_ready_page(browser, url=url, width=1280, height=800, tag="hover-star-1280.png", messages=messages)
    star_pt = page.evaluate(
        """() => {
          const skipTitles = new Set(['Solar System', 'Stars & Galaxies', 'Cosmology', 'Space Missions', 'Instruments', 'Space Science']);
          for (let i = 0; i < 3479; i += 7) {
            const proj = window.__galaxy.projectChunk(i);
            if (!proj || !proj.onScreen || skipTitles.has(proj.title)) continue;
            if (proj.x < 160 || proj.x > 1100 || proj.y < 100 || proj.y > 700) continue;
            const clear = [
              [proj.x, proj.y],
              [proj.x - 24, proj.y],
              [proj.x + 24, proj.y],
              [proj.x, proj.y - 24],
              [proj.x, proj.y + 24],
            ].every(([px, py]) => {
              const el = document.elementFromPoint(px, py);
              return el && el.id === 'galaxy-canvas';
            });
            if (clear) return { x: proj.x, y: proj.y, title: proj.title };
          }
          return null;
        }"""
    )
    if star_pt:
        page.mouse.move(star_pt["x"], star_pt["y"])
        page.wait_for_function(
            "() => !document.querySelector('.star-reticle')?.hidden && document.querySelector('.reticle-hover-line') !== null",
            polling=50,
            timeout=3000,
        )
        acceptance["readout"]["hover_star_1280"] = measure_readout_bounds(page, width=1280, height=800)
    out_hover_star = output_dir / "hover-star-1280.png"
    finish_and_screenshot(page, out_hover_star)
    written.append(out_hover_star)
    page.evaluate("() => window.__galaxy?.dispose?.()")
    ctx.close()

    return acceptance


def main() -> int:
    args = parse_args()
    output_dir = Path(args.out)
    written: list[Path] = []
    messages: list[str] = []

    specs: list[tuple[str, dict]] = [
        (f"landing-{width}.png", dict(width=width, height=height, device_scale_factor=dpr, mobile=mobile))
        for width, height, dpr, mobile in VIEWPORTS
    ] + [
        ("landing-reduced-1280.png", dict(width=1280, height=800, reduced_motion=True)),
        ("landing-nowebgl-1280.png", dict(width=1280, height=800, disable_webgl=True)),
        ("landing-ideas-1280.png", dict(width=1280, height=800, open_ideas=True)),
        ("landing-ideas-360.png", dict(width=360, height=740, device_scale_factor=2, mobile=True, open_ideas=True)),
        ("bare-360.png", dict(width=360, height=740, device_scale_factor=2, mobile=True, bare=True, azimuth_deg=0)),
        ("chat-demo-1280.png", dict(width=1280, height=800, ask_idea_match="Apollo 11", wait_for_chat="done", wait_glide=True)),
        ("chat-demo-360.png", dict(width=360, height=740, device_scale_factor=2, mobile=True, ask_idea_match="Apollo 11", wait_for_chat="done", wait_glide=True)),
        ("chat-refusal-1280.png", dict(width=1280, height=800, ask_question="Who invented the iPhone?", wait_for_chat="done")),
        ("chat-nomatch-1280.png", dict(width=1280, height=800, ask_question="What is a quasar?", wait_for_chat="done")),
        ("chat-pill-1280.png", dict(width=1280, height=800, open_pill=True)),
    ]

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, args=CHROMIUM_ARGS)
        for name, kwargs in specs[:8]:
            output = output_dir / name
            capture_page(browser, url=args.url, output=output, messages=messages, **kwargs)
            written.append(output)
        browser.close()

        browser = playwright.chromium.launch(headless=True, args=CHROMIUM_ARGS)
        for name, kwargs in specs[8:]:
            output = output_dir / name
            capture_page(browser, url=args.url, output=output, messages=messages, **kwargs)
            written.append(output)

        # Reuse one bare-1280 page for azimuth rotations (0, 90, 180, 270)
        ctx, page = open_ready_page(
            browser, url=args.url, width=1280, height=800, bare=True, tag="bare-1280", messages=messages
        )
        for deg, fname in [(0, "bare-1280.png"), (90, "bare-1280-az90.png"), (180, "bare-1280-az180.png"), (270, "bare-1280-az270.png")]:
            out_bare = output_dir / fname
            finish_and_screenshot(page, out_bare, bare=True, azimuth_deg=deg)
            written.append(out_bare)
        page.evaluate("() => window.__galaxy?.dispose?.()")
        ctx.close()
        browser.close()

        browser = playwright.chromium.launch(headless=True, args=CHROMIUM_ARGS)
        acceptance = run_slice10_captures_and_acceptance(
            browser, url=args.url, output_dir=output_dir, written=written, messages=messages
        )
        browser.close()

    stats_proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "shot_stats.py"), str(output_dir / "bare-1280.png")],
        capture_output=True,
        text=True,
        check=False,
    )
    if stats_proc.stdout.strip():
        acceptance["bare_1280_stats"] = json.loads(stats_proc.stdout)

    print("\n=== SLICE 10 ACCEPTANCE METRICS ===")
    print(json.dumps(acceptance, indent=2))

    print("\nConsole warnings and errors:")
    if messages:
        for message in messages:
            print(message)
    else:
        print("(none)")

    print("\nPNG files written:")
    for path in written:
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
