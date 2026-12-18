import re
from urllib.parse import urljoin
from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup
from scrapers.base import is_old_bihar_archive

URL = "https://www.navodaya.gov.in/nvs/en/Home1/"
_RECRUITMENT_WORDS = ("भर्ती", "recruitment", "teacher", "principal", "tgt", "pgt", "प्रधानाचार्य", "शिक्षक")
_NAV_PATHS = ("/contact-us", "/committees/", "/about", "/rti", "/tender")

def scrape_navodaya() -> list:
    """
    Uses Playwright to render Navodaya's React SPA and extracts active admission notices.
    """
    notices = []
    seen_links = set()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                viewport={"width": 1280, "height": 800}
            )
            page = context.new_page()
            page.goto(URL, wait_until="load", timeout=25000)
            page.wait_for_timeout(2000)
            
            html = page.content()
            browser.close()
            
            soup = BeautifulSoup(html, "html.parser")
            keywords = ["jnvst", "class vi", "class ix", "class xi", "admission", "selection test", "प्रवेश"]
            for link in soup.find_all("a", href=True):
                text = " ".join(link.get_text().split())
                href = link["href"].strip()
                t_lower = text.lower()
                h_lower = href.lower()

                if not href or href.startswith("#") or h_lower.startswith("javascript:") or h_lower in ("/", "/nvs/en/home1/"):
                    continue
                if any(p in h_lower for p in _NAV_PATHS) or len(text) <= 10 or len(text) > 220:
                    continue
                if is_old_bihar_archive(text) or is_old_bihar_archive(href):
                    continue
                if any(w in t_lower for w in _RECRUITMENT_WORDS):
                    continue

                if any(k in t_lower or k in h_lower for k in keywords):
                    full_url = urljoin("https://www.navodaya.gov.in/", href)
                    if full_url in seen_links:
                        continue
                    seen_links.add(full_url)
                    notices.append({
                        "exam_id": "navodaya_jnvst",
                        "source_name": "नवोदय विद्यालय समिति (NVS)",
                        "title": text,
                        "link": full_url,
                        "snippet": text
                    })
    except Exception as e:
        print(f"Navodaya scraping error: {e}")
        
    return notices
