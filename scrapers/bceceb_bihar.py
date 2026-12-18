import re
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from scrapers.base import fetch_html, is_old_bihar_archive, is_generic_bihar_nav

URL = "https://bceceboard.bihar.gov.in"
_KEYWORD_RE = re.compile(r'\b(dcece|pe|pmm|pm|iticat|iti|polytechnic|nursing|counselling|admit card|allotment)\b', re.I)

def scrape_bceceb_bihar() -> list:
    """
    Scrapes Bihar Combined Entrance Competitive Examination Board (BCECEB):
    - DCECE (Polytechnic Engineering PE / Paramedical PMM & PM)
    - ITICAT (ITI Entrance)
    - BCECE (B.Sc Nursing / Agriculture / Pharmacy)
    Strictly filters out old archive years (2024, 2023, etc.).
    """
    html = fetch_html(URL, timeout=18)
    if not html:
        return []
        
    soup = BeautifulSoup(html, "html.parser")
    notices = []
    
    for a in soup.find_all("a", href=True):
        text = " ".join(a.get_text().split())
        href = a["href"].strip()
        href_lower = href.lower()

        if not href or href.startswith("#") or href_lower.startswith("javascript:") or "login" in href_lower or href_lower in ("/", "/index.php"):
            continue
        if is_generic_bihar_nav(text) or is_old_bihar_archive(text):
            continue
            
        if _KEYWORD_RE.search(text) or _KEYWORD_RE.search(href):
            if len(text) > 15:
                full_url = urljoin(URL + "/", href)
                notices.append({
                    "exam_id": "bceceb_technical_bihar",
                    "source_name": "बिहार संयुक्त प्रवेश पर्षद (BCECEB)",
                    "title": text,
                    "link": full_url,
                    "snippet": text
                })
                if len(notices) >= 3:
                    break
                    
    return notices
