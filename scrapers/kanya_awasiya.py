import re
from bs4 import BeautifulSoup
from scrapers.base import fetch_html, is_old_bihar_archive, is_generic_bihar_nav

URL = "https://bcebconline.bihar.gov.in/"

_SKIP_URL_PARTS = ("login", "paymentstatus", "studentlogin", "school_terms")

def scrape_kanya_awasiya() -> list:
    """
    Scrapes Bihar OBC/EBC Kanya Awasiya Vidyalaya (520-bed Free Residential School)
    notices from bcebconline.bihar.gov.in (/schoolmis/).
    """
    html = fetch_html(URL, timeout=18)
    if not html:
        return []

    soup = BeautifulSoup(html, "html.parser")
    notices = []

    keywords = [
        "application", "extended", "merit list", "spot admission", "score card",
        "admit card", "advertisement", "register", "awasiya", "kanya",
        "आवेदन", "मेरिट", "प्रवेश", "कन्या", "आवासीय"
    ]

    for a in soup.find_all("a", href=True):
        text = " ".join(a.get_text().split())
        href = a["href"].strip()
        t_lower = text.lower()
        h_lower = href.lower()

        if href.startswith("#") or h_lower.startswith("javascript"):
            continue
        if any(p in h_lower for p in _SKIP_URL_PARTS):
            continue
        if is_generic_bihar_nav(text) or is_old_bihar_archive(text):
            continue
        if re.search(r'202[0-5]\d{4}', h_lower):
            continue

        # Focus on SchoolMIS residential school admission links
        is_school_link = ("schoolmis" in h_lower) or any(k in t_lower for k in ["awasiya", "kanya"])
        if is_school_link and any(k in t_lower or k in h_lower for k in keywords):
            if len(text) > 6:
                full_url = href if href.startswith("http") else URL.rstrip("/") + "/" + href.lstrip("/")
                if full_url not in [n["link"] for n in notices]:
                    clean_title = re.sub(r'NEW$', '', text).strip()
                    notices.append({
                        "exam_id": "bihar_kanya_awasiya",
                        "source_name": "OBC/EBC कन्या आवासीय विद्यालय (बिहार)",
                        "title": f"कन्या आवासीय विद्यालय (बिहार): {clean_title}",
                        "link": full_url,
                        "snippet": clean_title
                    })
                    if len(notices) >= 3:
                        break

    return notices
