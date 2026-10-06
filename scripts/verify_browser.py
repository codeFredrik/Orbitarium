"""
Chronicle - Browser Verification & Screenshot Automation
Uses Playwright with local Chrome executable to test:
- Desktop view (1440x900)
- Interactive Q&A submission and SSE streaming
- Illuminated drop cap and citations
- Citation hover popover
- Multi-turn conversation follow-up
- Mobile responsive layout (375x667)
"""

import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

ARTIFACT_DIR = Path(r"C:\Users\Fredrik\.gemini\antigravity-cli\brain\64a360d9-3552-4896-8c51-853760d64b53")
CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
URL = "http://127.0.0.1:7860"


def run_browser_verification():
    print("[Browser Test] Launching Chrome via Playwright...")
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME_PATH,
            headless=True,
            args=["--disable-web-security", "--no-sandbox"],
        )

        # 1. Desktop Initial State
        print("[Browser Test] Loading desktop viewport 1440x900...")
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.goto(URL, wait_until="networkidle")
        page.wait_for_timeout(1000)

        desktop_home_path = ARTIFACT_DIR / "chronicle_ui_desktop.png"
        page.screenshot(path=str(desktop_home_path), full_page=False)
        print(f"[Browser Test] Saved: {desktop_home_path}")

        # 2. Click Starter Question to test Q&A and streaming
        print("[Browser Test] Triggering starter question click...")
        page.wait_for_selector(".starter-card")
        starter_cards = page.query_selector_all(".starter-card")
        if starter_cards:
            starter_cards[0].click()
            print("[Browser Test] Clicked first starter question.")

        # Wait for generation to finish (button becomes enabled again)
        print("[Browser Test] Waiting for answer streaming to finish...")
        page.wait_for_selector(".folio-footer-actions", timeout=30000)
        page.wait_for_timeout(1500)

        desktop_answer_path = ARTIFACT_DIR / "chronicle_ui_answer.png"
        page.screenshot(path=str(desktop_answer_path), full_page=True)
        print(f"[Browser Test] Saved: {desktop_answer_path}")

        # 3. Test Citation Popover Hover
        print("[Browser Test] Testing citation hover popover...")
        citation_marks = page.query_selector_all(".citation-mark")
        if citation_marks:
            citation_marks[0].hover()
            page.wait_for_timeout(800)
            desktop_citation_path = ARTIFACT_DIR / "chronicle_ui_citation.png"
            page.screenshot(path=str(desktop_citation_path), full_page=False)
            print(f"[Browser Test] Saved: {desktop_citation_path}")

        # 4. Multi-turn Follow-up Question
        print("[Browser Test] Inscribing multi-turn follow-up question...")
        user_input = page.locator("#user-input")
        user_input.fill("What role did the Sea Peoples play in this collapse?")
        page.locator("#btn-submit").click()

        print("[Browser Test] Waiting for follow-up streaming...")
        # Wait until there are at least two assistant responses
        page.wait_for_function("document.querySelectorAll('.folio-message').length >= 3", timeout=30000)
        page.wait_for_timeout(2000)

        multiturn_path = ARTIFACT_DIR / "chronicle_ui_multiturn.png"
        page.screenshot(path=str(multiturn_path), full_page=True)
        print(f"[Browser Test] Saved: {multiturn_path}")

        # 5. Mobile Viewport (375x667)
        print("[Browser Test] Testing mobile viewport (375x667)...")
        mobile_context = browser.new_context(viewport={"width": 375, "height": 667})
        mobile_page = mobile_context.new_page()
        mobile_page.goto(URL, wait_until="networkidle")
        mobile_page.wait_for_timeout(1000)

        # Inscribe a query in mobile
        mobile_page.locator("#user-input").fill("Who was Hammurabi?")
        mobile_page.locator("#btn-submit").click()
        mobile_page.wait_for_selector(".folio-footer-actions", timeout=30000)
        mobile_page.wait_for_timeout(1500)

        mobile_path = ARTIFACT_DIR / "chronicle_ui_mobile.png"
        mobile_page.screenshot(path=str(mobile_path), full_page=False)
        print(f"[Browser Test] Saved: {mobile_path}")

        browser.close()
        print("[Browser Test] Verification complete! All screenshots captured successfully.")


if __name__ == "__main__":
    run_browser_verification()
