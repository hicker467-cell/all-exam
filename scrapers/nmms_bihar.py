from bs4 import BeautifulSoup
from scrapers.base import (
    fetch_html, fetch_rendered_html, is_old_bihar_archive, is_generic_bihar_nav
)

URL = "https://scert.bihar.gov.in"
SUB_URLS = (
    URL,
    f"{URL}/news",
    f"{URL}/examination-result",
    f"{URL}/examination-result/nmmss",
)


def _extract_scert_links(html: str, notices: list, seen_links: set) -> None:
    soup = BeautifulSoup(html, "html.parser")
    keywords = ["nmms", "nmmss", "राष्ट्रीय साधन", "मेधा छात्रवृत्ति", "scert notification"]
    for link in soup.find_all("a", href=True):
        text = " ".join(link.get_text().split())
        href = link["href"].strip()
        if not text or href.startswith("#") or href.lower().startswith("javascript"):
            continue

        if is_generic_bihar_nav(text) or is_old_bihar_archive(text):
            continue

        text_lower = text.lower()
        href_lower = href.lower()

        if any(k in text_lower or k in href_lower for k in keywords):
            full_url = href if href.startswith("http") else URL + (href if href.startswith("/") else "/" + href)
            if full_url in seen_links:
                continue
            seen_links.add(full_url)
            notices.append({
                "exam_id": "bihar_nmms",
                "source_name": "SCERT बिहार",
                "title": text or "SCERT Bihar NMMS Notice",
                "link": full_url,
                "snippet": text,
            })


def scrape_nmms_bihar() -> list:
    """
    Scrapes NMMS (National Means-cum-Merit Scholarship) notices from SCERT Bihar
    homepage and its NMMSS sub-page. Strictly filters out old archive years.
    """
    notices = []
    seen_links = set()
    for page_url in SUB_URLS:
        html = fetch_html(page_url, timeout=15)
        if html:
            _extract_scert_links(html, notices, seen_links)
    if not notices:
        rendered = fetch_rendered_html(SUB_URLS[-1], timeout=20000, wait_ms=2500)
        if rendered:
            _extract_scert_links(rendered, notices, seen_links)
    return notices
