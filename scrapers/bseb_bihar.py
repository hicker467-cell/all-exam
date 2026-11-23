import re
from bs4 import BeautifulSoup
from scrapers.base import fetch_html

BSEB_URLS = [
    ("https://biharboardonline.com", "बिहार बोर्ड (BSEB पटना)"),
    ("https://secondary.biharboardonline.com", "बिहार बोर्ड मैट्रिक/सिमुलतला (BSEB)")
]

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
        if not html:
            continue
            
        soup = BeautifulSoup(html, "html.parser")
        for a in soup.find_all("a", href=True):
            text = a.get_text().strip()
            href = a["href"].strip()
            text_lower = text.lower()
            href_lower = href.lower()
            
            # Skip old archive years
            if re.search(r'\b(202[0-4]|2024[-_ ]?25|2023[-_ ]?24)\b', text_lower):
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
