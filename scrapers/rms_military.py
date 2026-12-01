import re
from bs4 import BeautifulSoup
from scrapers.base import fetch_html

def scrape_rms_military() -> list:
    """
    Scrapes Rashtriya Military Schools Common Entrance Test (RMS CET 2026/2027)
    from official conducting portals:
    1. NTA Dedicated RMS Portal: https://exams.nta.nic.in/rmscet/
    2. Rashtriya Military Schools Main: https://www.rashtriyamilitaryschools.edu.in/
    
    Target:
    - Common Entrance Test (RMS CET) Class 6 & Class 9
    - Exam Date Notice, Advance City Intimation, Admit Card, Answer Key
    """
    notices = []
    
    # 1. NTA RMS Dedicated Portal (Public Notices & News sections only, skipping static top menus)
    url_nta = "https://exams.nta.nic.in/rmscet/"
    html_nta = fetch_html(url_nta, timeout=15)
    if html_nta:
        soup = BeautifulSoup(html_nta, "html.parser")
        notice_section = soup.find(id="whats-new") or soup.find(id="forms") or soup
        for a in notice_section.find_all("a", href=True):
            text = a.get_text().strip()
            href = a["href"].strip()
            t_lower = text.lower()
            h_lower = href.lower()

            if href.startswith("#") or href.startswith("javascript:"):
                continue

            # Skip old archived academic years and static application/correction menu links
            if re.search(r'\b(202[0-4]|2024[-_ ]?25|2023[-_ ]?24)\b', t_lower):
                continue
            if "inviting online application" in t_lower or "correction in particulars" in t_lower:
                continue

            keywords = [
                "admit card", "city intimation", "examination city", "rms cet",
                "rashtriya military school", "public notice", "examination to be held",
                "answer key", "result", "score card"
            ]

            if any(k in t_lower for k in keywords):
                if len(text) > 15:
                    full_url = href if href.startswith("http") else "https://exams.nta.nic.in" + (href if href.startswith("/") else "/" + href)
                    if full_url not in [n["link"] for n in notices]:
                        notices.append({
                            "exam_id": "rashtriya_military_school_cet",
                            "source_name": "राष्ट्रीय मिलिट्री स्कूल (RMS CET - NTA)",
                            "title": text,
                            "link": full_url,
                            "snippet": text
                        })
                        if len(notices) >= 2:
                            break
                            
    # 2. Main Rashtriya Military Schools Portal
    if len(notices) < 2:
        url_main = "https://www.rashtriyamilitaryschools.edu.in/"
        html_main = fetch_html(url_main, timeout=15)
        if html_main:
            soup = BeautifulSoup(html_main, "html.parser")
            for a in soup.find_all("a", href=True):
                text = a.get_text().strip()
                href = a["href"].strip()
                t_lower = text.lower()
                h_lower = href.lower()
                
                if any(x in t_lower for x in ["teacher", "master", "recruitment", "tailor", "contractual"]):
                    continue
                if re.search(r'\b(202[0-4]|2024[-_ ]?25|2023[-_ ]?24)\b', t_lower) or re.search(r'(202[0-4]|2024[-_ ]?25|2023[-_ ]?24)', h_lower):
                    continue
                    
                if any(k in t_lower for k in ["admission", "cet", "class vi", "class ix", "admit card"]):
                    if len(text) > 15:
                        full_url = href if href.startswith("http") else "https://www.rashtriyamilitaryschools.edu.in/" + href.lstrip("/")
                        if full_url not in [n["link"] for n in notices]:
                            notices.append({
                                "exam_id": "rashtriya_military_school_cet",
                                "source_name": "राष्ट्रीय मिलिट्री स्कूल (RMS CET)",
                                "title": text,
                                "link": full_url,
                                "snippet": text
                            })
                            if len(notices) >= 2:
                                break
                                
    return notices
