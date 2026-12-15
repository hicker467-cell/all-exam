import re
import time
import requests
import urllib3
from playwright.sync_api import sync_playwright
from config import BROWSER_HEADERS

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

GENERIC_BIHAR_NAV = {
    "bcst", "nmms", "nmmss", "nmmss result", "home", "result",
    "notice", "download", "login", "student login", "about us", "contact us"
}


def is_old_bihar_archive(text: str) -> bool:
    """Returns True if text references past academic years (2020-2025 / 2025-26)."""
    return bool(re.search(r'\b(202[0-5]|2025[-_ ]?26|2024[-_ ]?25|2023[-_ ]?24)\b', (text or "").lower()))


def is_generic_bihar_nav(text: str) -> bool:
    """Returns True if text is a bare navigation label rather than a notice."""
    return " ".join((text or "").lower().split()) in GENERIC_BIHAR_NAV


def fetch_html(url: str, timeout: int = 15, retries: int = 2) -> str:
    """
    Polite HTTP fetcher with browser-like headers, automatic redirect handling,
    retry on transient timeouts, and SSL error suppression for government sites.
    """
    attempts = max(1, retries)
    for attempt in range(1, attempts + 1):
        try:
            resp = requests.get(
                url,
                headers=BROWSER_HEADERS,
                timeout=timeout,
                verify=False,
                allow_redirects=True,
            )
            if resp.status_code == 200:
                if not resp.encoding or resp.encoding.lower() == "iso-8859-1":
                    resp.encoding = resp.apparent_encoding or "utf-8"
                return resp.text
            print(f"HTTP {resp.status_code} on {url}")
            return ""
        except Exception as e:
            if attempt < attempts:
                time.sleep(1)
                continue
            print(f"Fetch failed on {url}: {e}")
            return ""
    return ""


def fetch_rendered_html(url: str, timeout: int = 25000, wait_ms: int = 3000) -> str:
    """
    Headless Chromium fallback for JS-rendered Bihar government portals.
    Uses --disable-http2 to avoid NIC/state.bihar.gov.in HTTP/2 stalls.
    """
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--disable-blink-features=AutomationControlled", "--disable-http2"],
            )
            context = browser.new_context(
                user_agent=USER_AGENT,
                viewport={"width": 1280, "height": 800},
                ignore_https_errors=True,
            )
            page = context.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=timeout)
            page.wait_for_timeout(wait_ms)
            html = page.content()
            browser.close()
            return html
    except Exception as e:
        print(f"Playwright render failed on {url}: {e}")
        return ""
