#!/usr/bin/env python3
"""Capture the Orbitarium landing page and chat states across viewports."""

from __future__ import annotations

import argparse
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

VIEWPORTS = [
    (360, 740, 2, True),
    (768, 1024, 1, False),
    (1280, 800, 1, False),
    (1920, 1080, 1, False),
]
CHROMIUM_ARGS = [
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-unsafe-swiftshader",
    "--ignore-gpu-blocklist",
]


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
    bare: bool = False,
    azimuth_deg: float | None = None,
    messages: list[str],
) -> None:
    context = browser.new_context(
        viewport={"width": width, "height": height},
        device_scale_factor=device_scale_factor,
        is_mobile=mobile,
        has_touch=mobile,
        reduced_motion="reduce" if reduced_motion else "no-preference",
    )
    page = context.new_page()
    tag = output.name

    def on_console(message) -> None:
        if message.type in ("error", "warning"):
            messages.append(f"[{tag}] console.{message.type}: {message.text}")

    def on_page_error(error) -> None:
        messages.append(f"[{tag}] console.error (page exception): {error}")

    page.on("console", on_console)
    page.on("pageerror", on_page_error)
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

    print(
        f"[capture] {output.name}: {width}x{height}, dpr={device_scale_factor}, "
        f"reduced_motion={reduced_motion}, webgl_disabled={disable_webgl}, bare={bare}, azimuth={azimuth_deg}"
    )
    target_url = build_url(url, bare=bare, api_base=api_base)
    try:
        page.goto(target_url, wait_until="domcontentloaded", timeout=30000)
    except PlaywrightError as error:
        print(f"[capture] navigation warning for {output.name}: {error}")

    try:
        page.wait_for_function(
            "() => ['ready', 'fallback'].includes(document.documentElement.dataset.galaxy)",
            polling=100,
            timeout=15000,
        )
        galaxy_state = page.locator("html").get_attribute("data-galaxy")
        print(f"[capture] galaxy state: {galaxy_state}")
    except PlaywrightError:
        galaxy_state = page.locator("html").get_attribute("data-galaxy")
        print(f"[capture] galaxy readiness timeout after 15s (state={galaxy_state!r}); continuing")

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

    if open_ideas or ask_idea_match:
        page.wait_for_function(
            "() => !document.querySelector('#ideas-toggle')?.hidden",
            polling=100,
            timeout=10000,
        )
        page.locator("#ideas-toggle").click()
        page.wait_for_function(
            "() => !document.querySelector('#ideas-panel')?.hidden",
            polling=100,
            timeout=5000,
        )
        if open_ideas and not ask_idea_match:
            box_info = page.evaluate(
                """() => {
                  const panel = document.querySelector('#ideas-panel');
                  const r = panel.getBoundingClientRect();
                  return {
                    open: !panel.hidden,
                    left: r.left,
                    top: r.top,
                    right: r.right,
                    bottom: r.bottom,
                    width: r.width,
                    height: r.height,
                    vw: window.innerWidth,
                    vh: window.innerHeight,
                    scrollW: document.documentElement.scrollWidth,
                    scrollH: document.documentElement.scrollHeight,
                  };
                }"""
            )
            print(f"[capture] ideas panel box: {box_info}")

    if ask_idea_match:
        page.locator(".idea-row", has_text=ask_idea_match).first.click()
        page.wait_for_function(
            "() => document.documentElement.dataset.chat === 'done'",
            polling=100,
            timeout=20000,
        )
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
        page.wait_for_function(
            "() => !document.querySelector('#status-note')?.hidden",
            polling=100,
            timeout=5000,
        )

    if wait_for_chat and not ask_question and not ask_idea_match:
        page.wait_for_function(
            "(target) => document.documentElement.dataset.chat === target",
            arg=wait_for_chat,
            polling=100,
            timeout=15000,
        )

    chat_state = page.evaluate("() => document.documentElement.dataset.chat || ''")
    turn_state = page.evaluate("() => document.documentElement.dataset.turnState || ''")
    print(f"[capture] chat state: {chat_state!r}, turnState={turn_state!r}")

    azimuth_rad = None if azimuth_deg is None else azimuth_deg * 3.141592653589793 / 180.0
    rendered = page.evaluate(
        """({ bare, azimuthRad }) => new Promise((resolve) => {
          if (!window.__galaxy) { resolve(false); return; }
          if (bare) window.__galaxy.setAutoRotate(false);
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
    page.screenshot(path=str(output), full_page=True, animations="disabled", timeout=90000)
    print(f"[capture] wrote {output}")
    page.evaluate("() => window.__galaxy?.dispose?.()")
    context.close()


def main() -> int:
    args = parse_args()
    output_dir = Path(args.out)
    written: list[Path] = []
    messages: list[str] = []

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, args=CHROMIUM_ARGS)
        for width, height, dpr, mobile in VIEWPORTS:
            output = output_dir / f"landing-{width}.png"
            capture_page(
                browser,
                url=args.url,
                output=output,
                width=width,
                height=height,
                device_scale_factor=dpr,
                mobile=mobile,
                messages=messages,
            )
            written.append(output)

        for name, kwargs in [
            ("landing-reduced-1280.png", dict(width=1280, height=800, reduced_motion=True)),
            ("landing-nowebgl-1280.png", dict(width=1280, height=800, disable_webgl=True)),
            ("landing-ideas-1280.png", dict(width=1280, height=800, open_ideas=True)),
            (
                "landing-ideas-360.png",
                dict(width=360, height=740, device_scale_factor=2, mobile=True, open_ideas=True),
            ),
            ("bare-1280.png", dict(width=1280, height=800, bare=True, azimuth_deg=0)),
            (
                "bare-360.png",
                dict(width=360, height=740, device_scale_factor=2, mobile=True, bare=True, azimuth_deg=0),
            ),
            (
                "chat-demo-1280.png",
                dict(width=1280, height=800, ask_idea_match="Apollo 11", wait_for_chat="done"),
            ),
            (
                "chat-demo-360.png",
                dict(
                    width=360,
                    height=740,
                    device_scale_factor=2,
                    mobile=True,
                    ask_idea_match="Apollo 11",
                    wait_for_chat="done",
                ),
            ),
            (
                "chat-refusal-1280.png",
                dict(width=1280, height=800, ask_question="Who invented the iPhone?", wait_for_chat="done"),
            ),
            (
                "chat-nomatch-1280.png",
                dict(width=1280, height=800, ask_question="What is a quasar?", wait_for_chat="done"),
            ),
            (
                "chat-waking-1280.png",
                dict(
                    width=1280,
                    height=800,
                    api_base="https://example.trycloudflare.com",
                    wait_for_chat="waking",
                ),
            ),
            ("chat-pill-1280.png", dict(width=1280, height=800, open_pill=True)),
        ]:
            output = output_dir / name
            capture_page(browser, url=args.url, output=output, messages=messages, **kwargs)
            written.append(output)

        for deg in (90, 180, 270):
            rotated = output_dir / f"bare-1280-az{deg}.png"
            capture_page(
                browser,
                url=args.url,
                output=rotated,
                width=1280,
                height=800,
                bare=True,
                azimuth_deg=deg,
                messages=messages,
            )
            written.append(rotated)

        browser.close()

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
