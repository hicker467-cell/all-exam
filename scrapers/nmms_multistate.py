import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from scrapers.base import fetch_html

STATE_PORTALS = [
    {
        "exam_id": "up_nmms",
        "source_name": "NMMS उत्तर प्रदेश (ENTDATA)",
        "url": "https://entdata.co.in",
        "keywords": ["राष्ट्रीय आय एवं योग्यता", "nmms", "nmmss", "कक्षा 8 छात्रवृत्ति"]
    },
    {
        "exam_id": "mp_nmms",
        "source_name": "NMMS मध्य प्रदेश (RSK MP)",
        "url": "https://www.rskmp.in",
        "keywords": ["राष्ट्रीय मीन्स कम मेरिट", "nmms", "nmmss"]
    },
    {
        "exam_id": "rj_nmms",
        "source_name": "NMMS राजस्थान (शाला दर्पण)",
        "url": "https://rajshaladarpan.rajasthan.gov.in/SD1/NMMS/circulars.aspx",
        "keywords": ["nmms", "nmmss", "राष्ट्रीय साधन सह मेधा", "परीक्षा", "admit"]
    },
    {
        "exam_id": "jh_nmms_akanksha",
        "source_name": "NMMS व आकांक्षा-40 (JAC झारखंड)",
        "url": "https://jac.jharkhand.gov.in/jac/notice.html",
        "keywords": ["nmms", "nmmss", "akanksha", "आकांक्षा", "मेधा", "merit scholarship"]
    },
    {
        "exam_id": "cg_nmms",
        "source_name": "NMMS छत्तीसगढ़ (SCERT)",
        "url": "https://scert.cg.gov.in/pdf/exams/exams.htm",
        "keywords": ["nmms", "nmmse", "nmmss", "राष्ट्रीय साधन"]
    },
    {
        "exam_id": "hr_nmms",
        "source_name": "NMMS हरियाणा (SCERT)",
        "url": "https://scertharyana.gov.in",
        "keywords": ["nmms", "nmmss", "national means"]
    },
    {
        "exam_id": "mh_nmms",
        "source_name": "NMMS महाराष्ट्र (MSCE पुणे)",
        "url": "https://www.mscepune.in",
        "keywords": ["nmms", "nmmss", "mscenmms", "national means", "आर्थिक दुर्बल"]
    },
    {
        "exam_id": "wb_nmms",
        "source_name": "NMMS पश्चिम बंगाल (WBSED)",
        "url": "https://scholarships.wbsed.gov.in",
        "keywords": ["nmms", "nmmss", "nmmse", "means-cum-merit"]
    },
    {
        "exam_id": "tn_nmms",
        "source_name": "NMMS तमिलनाडु (DGE TN)",
        "url": "https://dge.tn.gov.in",
        "keywords": ["nmms", "nmmss", "national means", "national means cum merit"]
    },
    {
        "exam_id": "ka_nmms",
        "source_name": "NMMS कर्नाटक (KSEAB)",
        "url": "https://kseab.karnataka.gov.in",
        "keywords": ["nmms", "nmmss", "ntsenmms", "national means"]
    },
    {
        "exam_id": "gj_nmms",
        "source_name": "NMMS गुजरात (SEB)",
        "url": "https://www.sebexam.org",
        "keywords": ["nmms", "nmmss", "national means"]
    },
    {
        "exam_id": "ap_nmms",
        "source_name": "NMMS आंध्र प्रदेश (BSE AP)",
        "url": "https://www.bse.ap.gov.in",
        "keywords": ["nmms", "nmmss", "national means"]
    },
    {
        "exam_id": "kl_nmms",
        "source_name": "NMMS केरल (Pareeksha Bhavan)",
        "url": "https://nmmse.kerala.gov.in/index.php/notifications",
        "fallback_url": "https://pareekshabhavan.kerala.gov.in",
        "keywords": ["nmms", "nmmse", "nmmss"]
    },
    {
        "exam_id": "od_nmms",
        "source_name": "NMMS ओडिशा (SCERT Odisha)",
        "url": "https://nmms.odisha.gov.in",
        "keywords": ["nmms", "nmmss", "national means"]
    }
]

GENERIC_NAV_WORDS = [
    "scholarship portal", "portal", "home", "login", "contact", "about us",
    "dashboard", "registration portal", "student login", "school login",
    "nodal officer", "school headmaster", "notifications", "how to apply"
]

def _scrape_portal(portal: dict) -> dict | None:
    html = fetch_html(portal["url"], timeout=10, retries=1)
    if not html and portal.get("fallback_url"):
        html = fetch_html(portal["fallback_url"], timeout=10, retries=1)
    if not html:
        return None

    soup = BeautifulSoup(html, "html.parser")
    for a in soup.find_all("a", href=True):
        text = " ".join(a.get_text().split())
        href = a["href"].strip()
        text_lower = text.lower()
        href_lower = href.lower()

        if href.startswith("#") or href_lower.startswith("javascript"):
            continue

        # Skip generic navbar / login items
        if any(text_lower == g for g in GENERIC_NAV_WORDS) or "login" in href_lower or "लॉगिन" in text or "ಲಾಗಿನ್" in text:
            continue

        # Skip old years (2020-2025) in title or href
        if re.search(r'\b(202[0-5]|2025[-_ ]?26|2024[-_ ]?25|2023[-_ ]?24)\b', text_lower):
            continue
        if re.search(r'(202[0-5][-_ ]?2[1-6]|nmms202[0-5]|nmmse[-_ ]?202[0-5])', href_lower):
            continue

        if any(k in text_lower or k in href_lower for k in portal["keywords"]):
            if len(text) > 12:
                return {
                    "exam_id": portal["exam_id"],
                    "source_name": portal["source_name"],
                    "title": text,
                    "link": urljoin(portal["url"], href),
                    "snippet": text
                }
    return None


def scrape_nmms_multistate() -> list:
    """
    Scrapes NMMS scholarships across 14 major states (plus Bihar in nmms_bihar.py = 15 states total).
    Strictly filters out old archive years (2020-2025, 2025-26, 2024-25) and generic menu/login buttons.
    """
    notices = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = [pool.submit(_scrape_portal, portal) for portal in STATE_PORTALS]
        for fut in as_completed(futures):
            item = fut.result()
            if item:
                notices.append(item)

    # Check Rajasthan Shala Darpan NMMS Admit Card page directly
    rj_admit_url = "https://rajshaladarpan.rajasthan.gov.in/SD1/NMMS/admitcard.aspx"
    rj_admit_html = fetch_html(rj_admit_url, timeout=10, retries=1)
    if rj_admit_html and "Admit Card" in rj_admit_html:
        date_m = re.search(r"(\d{2}-\d{2}-202[6-9])", rj_admit_html)
        exam_dt = date_m.group(1) if date_m else "2026"
        notices.append({
            "exam_id": "rj_nmms",
            "source_name": "NMMS राजस्थान (शाला दर्पण)",
            "title": f"Rajasthan NMMS Admit Card Live (Exam Date: {exam_dt})",
            "link": rj_admit_url,
            "snippet": f"Shala Darpan Rajasthan NMMS Admit Card is live on admitcard.aspx for exam date {exam_dt}."
        })

    return notices
