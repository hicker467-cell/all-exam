import re
from bs4 import BeautifulSoup
from scrapers.base import fetch_html

URL = "https://scert.bihar.gov.in"
SUB_URL = "https://scert.bihar.gov.in/examination-result/nmmss"


def _extract_scert_links(html: str, notices: list, seen_links: set) -> None:
    soup = BeautifulSoup(html, "html.parser")
    keywords = ["nmms", "nmmss", "राष्ट्रीय साधन", "मेधा छात्रवृत्ति", "scert notification"]
    for link in soup.find_all("a", href=True):
        text = " ".join(link.get_text().split())
        href = link["href"].strip()
        if not text or href.startswith("#") or href.lower().startswith("javascript"):
            continue

        text_lower = text.lower()
        href_lower = href.lower()

        # Skip bare nav button "NMMSS" / "NMMS"
        if text_lower in {"nmms", "nmmss", "nmmss result"}:
            continue

        # Skip old year archives
        if re.search(r'\b(202[0-5]|2025[-_ ]?26|2024[-_ ]?25|2023[-_ ]?24)\b', text_lower):
            continue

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
    for page_url in (URL, SUB_URL):
        html = fetch_html(page_url, timeout=15)
        if html:
            _extract_scert_links(html, notices, seen_links)
    return notices
