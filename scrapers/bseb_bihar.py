from bs4 import BeautifulSoup
from scrapers.base import fetch_html, fetch_rendered_html, is_old_bihar_archive, is_generic_bihar_nav

BSEB_URLS = [
    ("https://biharboardonline.com", "बिहार बोर्ड (BSEB पटना)"),
    ("https://exam.biharboardonline.org", "बिहार बोर्ड परीक्षा पोर्टल (BSEB)")
]
_SKIP_URL_PARTS = ("login", "teachdirinter", "intermediate.biharboardonline.com")

def scrape_bseb_bihar() -> list:
    """
    Scrapes Bihar School Examination Board (BSEB):
    - Matric (Class 10th Date Sheet, Dummy Admit Card, Routine)
    - Intermediate (Class 12th Date Sheet, Admit Card, Routine)
    - Simultala Awasiya Vidyalaya (SAV Class 6)
    - Model Papers & Olympiad
    """
    notices = []
    keywords = [
        "matric", "inter", "routine", "time table", "date sheet", "admit",
        "model paper", "simultala", "sav", "विज्ञप्ति", "परीक्षा कार्यक्रम"
    ]
    
    for base_url, source_label in BSEB_URLS:
        html = fetch_html(base_url, timeout=12)
        if html and "trying to run javascript" in html.lower():
            html = fetch_rendered_html(base_url, timeout=20000, wait_ms=2500)
        if not html:
            continue
            
        soup = BeautifulSoup(html, "html.parser")
        for a in soup.find_all("a", href=True):
            text = " ".join(a.get_text().split())
            href = a["href"].strip()
            text_lower = text.lower()
            href_lower = href.lower()
            
            if is_generic_bihar_nav(text) or is_old_bihar_archive(text):
                continue
            if any(p in href_lower for p in _SKIP_URL_PARTS) or "teacher directory" in text_lower or text_lower == "senior secondary":
                continue
                
            if any(k in text_lower or k in href_lower for k in keywords):
                if len(text) > 8 and not href.startswith("javascript:"):
                    full_url = href if href.startswith("http") else base_url.rstrip("/") + "/" + href.lstrip("/")
                    if full_url not in [n["link"] for n in notices]:
                        notices.append({
                            "exam_id": "bseb_bihar_board",
                            "source_name": source_label,
                            "title": text,
                            "link": full_url,
                            "snippet": text
                        })
                        if len(notices) >= 3:
                            break
                            
    return notices
