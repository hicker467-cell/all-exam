import re
from urllib.parse import quote
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
from scrapers.base import fetch_html

URL = "https://state.bihar.gov.in/dst/CitizenHome.html"
BASE_DOMAIN = "https://state.bihar.gov.in"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
KEYWORDS = [
    "raman", "ramanujan", "srinivas", "talent",
    "विज्ञान प्रतिभा", "रमन", "रामानुजन", "bcst", "olympiad"
]


def _resolve_notice_link(href: str, onclick: str) -> tuple[str, str]:
    """
    Resolves either a direct href or a JS downloadFile('...', ...) call into
    (link_url, extra_date_hint).
    """
    combined = f"{href} {onclick}"
    m = re.search(r"downloadFile\(\s*['\"]([^'\"]+)['\"]", combined)
    if m:
        file_path = m.group(1).strip()
        # Path format on state.bihar.gov.in/dst: 28/14-Dec-26/EIP/.../file.pdf
        date_match = re.search(r"/(\d{1,2}-[A-Za-z]{3}-\d{2,4})/", file_path)
        date_hint = date_match.group(1) if date_match else ""
        return f"{URL}#file={quote(file_path, safe='/')}", date_hint

    if not href or href.startswith("#") or href.lower().startswith("javascript:"):
        return "", ""

    full_url = (
        href if href.startswith("http")
        else BASE_DOMAIN + (href if href.startswith("/") else "/" + href)
    )
    return full_url, ""


def _extract_notices_from_html(html: str) -> list:
    """Parses rendered DST Bihar HTML for CV Raman / Ramanujan notices."""
    soup = BeautifulSoup(html, "html.parser")
    notices = []
    seen_titles = set()

    for link in soup.find_all("a"):
        text = " ".join(link.get_text().split())
        href = (link.get("href") or "").strip()
        onclick = (link.get("onclick") or "").strip()
        if not text:
            continue

        text_lower = text.lower()
        # Skip old archive years (2020-2025)
        if re.search(r'\b(202[0-5]|2025[-_ ]?26|2024[-_ ]?25|2023[-_ ]?24)\b', text_lower):
            continue

        haystack = f"{text_lower} {href.lower()} {onclick.lower()}"
        if not any(k in haystack for k in KEYWORDS):
            continue

        full_url, date_hint = _resolve_notice_link(href, onclick)
        if not full_url:
            continue

        dedup_key = (text_lower, full_url)
        if dedup_key in seen_titles:
            continue
        seen_titles.add(dedup_key)

        snippet = f"{text} (Uploaded: {date_hint})" if date_hint else text
        notices.append({
            "exam_id": "bihar_cv_raman",
            "source_name": "BCST / विज्ञान एवं प्रावैधिकी विभाग, बिहार",
            "title": text or "Sir CV Raman / Ramanujan Talent Search Notice",
            "link": full_url,
            "snippet": snippet,
        })

    return notices


def scrape_cv_raman() -> list:
    """
    Scrapes Sir CV Raman Science Talent Search & Srinivasa Ramanujan Maths
    Talent Search notices from Department of Science, Technology and Technical
    Education, Bihar (JS-rendered portal via Playwright with HTTP fallback).
    """
    html = ""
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
            page.goto(URL, wait_until="domcontentloaded", timeout=25000)
            page.wait_for_timeout(3000)

            # If generic Bihar portal loaded, select DST department (#selectedOrg) & click GO! (#submitMunci)
            try:
                body_text = page.inner_text("body")
                if "Latest News" not in body_text:
                    clicked = page.evaluate("""() => {
                        const sel = document.getElementById('selectedOrg');
                        if (!sel) return false;
                        for (const opt of sel.options) {
                            if (opt.text.includes('Science') && opt.text.includes('Technology')) {
                                sel.value = opt.value;
                                const btn = document.getElementById('submitMunci')
                                    || sel.closest('.row')?.querySelector('button, input[type=submit], input[type=button]');
                                if (btn) { btn.click(); return true; }
                            }
                        }
                        return false;
                    }""")
                    if clicked:
                        page.wait_for_timeout(5000)
            except Exception:
                pass

            html = page.content()
            browser.close()
    except Exception as e:
        print(f"CV Raman / DST Bihar Playwright error: {e}")

    if not html or "This page is trying to run JavaScript" in html and "Latest News" not in html:
        fallback_html = fetch_html(URL, timeout=20)
        if fallback_html:
            html = fallback_html

    if not html:
        return []

    return _extract_notices_from_html(html)
