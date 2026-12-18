import os
import sys
import time
import re
from datetime import datetime, timezone, timedelta
from database import generate_dedup_hash, is_duplicate, save_notification, get_db
from ai_parser import analyze_notice
from screenshot import capture_screenshot
from notifier import send_telegram_alert, send_date_reminder
from content_extractor import extract_content_from_link

# Import all active exam scrapers
from scrapers.cv_raman import scrape_cv_raman
from scrapers.nmms_bihar import scrape_nmms_bihar
from scrapers.navodaya import scrape_navodaya
from scrapers.atal_awasiya import scrape_atal_awasiya
from scrapers.nta_exams import scrape_nta_exams
from scrapers.nmms_multistate import scrape_nmms_multistate
from scrapers.bseb_bihar import scrape_bseb_bihar
from scrapers.bceceb_bihar import scrape_bceceb_bihar
from scrapers.medhasoft import scrape_medhasoft
from scrapers.up_exams import scrape_up_exams
from scrapers.rms_military import scrape_rms_military
from scrapers.kanya_awasiya import scrape_kanya_awasiya
from scrapers.newspapers import scrape_newspapers

# Tech & AI radar for Coding with Sudhir
from tech_radar_runner import run_tech_radar

GENERIC_NAV_TITLES = [
    "scholarship portal", "portal", "examination result", "citizen home",
    "competitive examinations", "home", "contact us", "about us", "download",
    "important links", "latest updates", "notice board", "nmmss", "nmms",
    "science technology and technical education department"
]

def is_valid_date_format(d_str: str) -> bool:
    try:
        datetime.strptime(d_str.strip(), "%Y-%m-%d")
        return True
    except (ValueError, TypeError, AttributeError):
        return False


def _sanitize_dates(raw_dates) -> dict:
    if not isinstance(raw_dates, dict):
        return {}
    allowed_keys = ("form_start_date", "form_last_date", "admit_card_date", "exam_date")
    cleaned = {}
    for k in allowed_keys:
        val = raw_dates.get(k)
        if isinstance(val, str) and is_valid_date_format(val):
            cleaned[k] = val.strip()
    return cleaned


_EXAM_SIGNAL_WORDS = {
    "result", "admit", "card", "exam", "form", "notice", "merit", "list",
    "scholarship", "nmms", "jnvst", "navodaya", "sainik", "aissee", "bseb",
    "upmsp", "jeecup", "iti", "iticat", "polytechnic", "dcece", "medhasoft",
    "raman", "ramanujan", "atal", "simultala", "syllabus", "date", "schedule",
    "answer", "key", "cutoff", "admission", "matric", "inter", "rms", "rimc",
    "परिणाम", "प्रवेश", "पत्र", "परीक्षा", "आवेदन", "सूचना", "छात्रवृत्ति", "मेरिट", "तिथि"
}


def validate_date_and_relevance(item: dict, ai_data: dict) -> tuple[bool, str]:
    title = item.get("title", "")
    t_lower = title.lower()
    
    # 1. Clean title check against generic menu/nav buttons
    clean_t = re.sub(r'[^\w\s]', '', t_lower, flags=re.UNICODE).strip()
    if clean_t in GENERIC_NAV_TITLES:
        return False, f"Generic website navigation link ({title[:50]})"

    words = [w for w in re.split(r'\s+', clean_t) if w]
    has_year = bool(re.search(r'\b20\d{2}\b', t_lower))
    has_exam_signal = any(w in _EXAM_SIGNAL_WORDS for w in words)
    if len(words) <= 1 and not has_year:
        return False, f"Non-descriptive short navigation text ({title[:50]})"
    if len(words) == 2 and not has_year and not has_exam_signal:
        return False, f"Non-descriptive short navigation text ({title[:50]})"
        
    # 2. Check Blacklisted Irrelevant topics (UPSC, adult jobs, police, clickbait)
    blacklisted = [
        "upsc", "bpsc", "constable", "कांस्टेबल", "police", "दरोगा", 
        "ड्राइवर", "कहानी", "interview schedule", "इंटरव्यू", "aibe", "bar council",
        "civil judge", "ugc net", "neet pg"
    ]
    if any(b in t_lower for b in blacklisted):
        return False, f"Irrelevant non-school topic ({title[:50]})"
        
    # 3. Let Groq AI decide target relevance and freshness/active status (fail-closed)
    if not ai_data.get("is_target_exam", False):
        reason = ai_data.get("rejection_reason", "Not relevant to Class 1-12 coaching")
        return False, f"AI Target Filter: {reason}"
        
    if not ai_data.get("is_active_future_event", False):
        reason = ai_data.get("rejection_reason", "Old/expired notice")
        return False, f"AI Freshness Filter: {reason}"
        
    return True, "AI verified active notice"

def process_notice(item: dict):
    exam_id = item.get("exam_id", "general_exam")
    title = item.get("title", "")
    link = item.get("link", "")
    source_name = item.get("source_name", "Official Board")
    
    if not title or not link:
        return False
        
    print(f"\n[FOUND] {title[:70]}... ({source_name})")
    
    # 1. Quick Deduplication Check (Layer 1)
    temp_hash = generate_dedup_hash(exam_id, title, link)
    if is_duplicate(temp_hash):
        print(f"⏩ [DUPLICATE] Already in MongoDB. Skipping.")
        return False
        
    # 2. Extract Deep Content (PDF / HTML Article)
    print(f"📥 [EXTRACTING CONTENT] Reading circular/article body...")
    body_text = extract_content_from_link(link)
    snippet = (item.get("snippet") or "").strip()
    if len(body_text) > 100:
        content_to_analyze = f"{snippet}\n{body_text}" if snippet and snippet not in body_text else body_text
    else:
        content_to_analyze = snippet or title
    
    # 3. Analyze with Groq AI (Dates & Summary)
    print(f"🤖 [AI PARSING] Analyzing with Groq AI for dates & summary...")
    ai_data = analyze_notice(title, content_to_analyze, source_name)
    
    # 4. Strict Date & Relevance Filter
    is_valid, reason = validate_date_and_relevance(item, ai_data)
    if not is_valid:
        print(f"🛑 [FILTER REJECTED] {reason}. Skipping alert!")
        return False
        
    dates = _sanitize_dates(ai_data.get("dates"))
    print(f"📅 Verified Active Dates: {dates}")
    
    # 5. Final Deduplication Hash with Key Date
    final_hash = generate_dedup_hash(exam_id, title, link, dates)
    if is_duplicate(final_hash):
        print(f"⏩ [DUPLICATE] Final hash match in MongoDB. Skipping.")
        return False
        
    # 6. Capture Live Screenshot
    print(f"📸 [SCREENSHOT] Capturing headless browser snapshot...")
    screenshot_path = capture_screenshot(link, f"{exam_id}_{int(time.time())}")
    if screenshot_path:
        print(f"✅ Screenshot saved: {screenshot_path}")
    else:
        print(f"⚠️ Screenshot skipped (direct file or timeout).")
        
    # 7. Prepare Document & Broadcast to Telegram First
    doc = {
        "exam_id": exam_id,
        "source_name": source_name,
        "title": title,
        "link": link,
        "dedup_hash": final_hash,
        "base_hash": temp_hash,
        "alert_type": ai_data.get("alert_type", "LIVE_UPDATE"),
        "has_full_details": ai_data.get("has_full_details", False),
        "academic_year": ai_data.get("academic_year", "2026-2027"),
        "dates": dates,
        "summary_hindi": ai_data.get("summary_hindi", ""),
        "youtube_metadata": ai_data.get("youtube_metadata", {}),
        "screenshot_path": screenshot_path
    }

    print(f"🚀 [TELEGRAM] Sending verified active alert to personal chat...")
    sent = send_telegram_alert(doc, screenshot_path)
    if not sent:
        print(f"⚠️ Telegram send failed. Skipping MongoDB save so notice is retried next run.")
        return False

    # 8. Save to MongoDB only after Telegram delivery succeeds
    saved = save_notification(doc)
    if saved:
        print(f"💾 [SAVED] Document inserted into MongoDB 'notifications' collection.")
    else:
        print(f"⚠️ Telegram sent, but failed saving to MongoDB.")
    return True

def check_due_date_reminders() -> int:
    """
    Checks MongoDB notifications for any upcoming date (form_start_date,
    form_last_date, admit_card_date, exam_date) that matches today's IST date.
    Sends a one-time confirmation reminder on that exact day.
    """
    ist_now = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
    today_ist = ist_now.strftime("%Y-%m-%d")

    date_labels = {
        "form_start_date": "आज से ऑनलाइन आवेदन (Form) शुरू हो गया है!",
        "form_last_date": "आज आवेदन करने की अंतिम तिथि (Last Date) है!",
        "admit_card_date": "आज एडमिट कार्ड जारी होने की तारीख है!",
        "exam_date": "आज परीक्षा (Exam) की तारीख है!",
    }

    db = get_db()
    sent_count = 0
    for date_key, label in date_labels.items():
        query = {f"dates.{date_key}": today_ist}
        for doc in db.notifications.find(query):
            reminder_tag = f"{date_key}:{today_ist}"
            if reminder_tag in doc.get("reminders_sent", []):
                continue
            print(f"🔔 [REMINDER] Sending {date_key} reminder for: {doc.get('title', '')[:60]}")
            if send_date_reminder(doc, label, today_ist):
                db.notifications.update_one(
                    {"_id": doc["_id"]},
                    {"$addToSet": {"reminders_sent": reminder_tag}}
                )
                sent_count += 1
    return sent_count


def run_all_scrapers():
    print("=" * 70)
    print("🌟 Sagar Coaching Centre - Full 100+ Exam Notification Engine")
    print(f"📅 System Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)
    
    # All Active Scraper Suites Covering 100+ Exams
    scrapers = [
        ("सर सी.वी. रमन टैलेंट सर्च (BCST)", scrape_cv_raman),
        ("NMMS बिहार (SCERT)", scrape_nmms_bihar),
        ("नवोदय विद्यालय प्रवेश (JNVST)", scrape_navodaya),
        ("अटल आवासीय विद्यालय (AVS / UPBOCW)", scrape_atal_awasiya),
        ("सैनिक स्कूल व PM यशस्वी (NTA)", scrape_nta_exams),
        ("NMMS मल्टी-स्टेट (16 बड़े राज्य)", scrape_nmms_multistate),
        ("बिहार बोर्ड 10th/12th व सिमुलतला (BSEB)", scrape_bseb_bihar),
        ("बिहार पॉलिटेक्निक व ITI (BCECEB)", scrape_bceceb_bihar),
        ("मेधासॉफ्ट छात्रवृत्ति (शिक्षा विभाग)", scrape_medhasoft),
        ("UP Board, JEECUP व विद्याज्ञान (UP)", scrape_up_exams),
        ("राष्ट्रीय मिलिट्री स्कूल (RMS CET)", scrape_rms_military),
        ("कन्या आवासीय विद्यालय बिहार (BCEBC)", scrape_kanya_awasiya),
        ("ई-पेपर शिक्षा समाचार (हिन्दुस्तान व प्रभात खबर)", scrape_newspapers)
    ]
    
    bihar_scrapers = {
        scrape_cv_raman, scrape_nmms_bihar, scrape_bseb_bihar,
        scrape_bceceb_bihar, scrape_medhasoft, scrape_kanya_awasiya
    }
    bihar_health = []
    total_processed = 0
    for name, scraper_fn in scrapers:
        print(f"\n🔎 Checking Source: {name}...")
        try:
            items = scraper_fn()
            print(f"Found {len(items)} items from {name}")
            if scraper_fn in bihar_scrapers:
                status = f"OK ({len(items)})" if items else "EMPTY (0)"
                bihar_health.append(f"{name}: {status}")
            for item in items[:30]: # check up to 30 items so multi-state NMMS & multi-portal scrapers never drop portals
                processed = process_notice(item)
                if processed:
                    total_processed += 1
                time.sleep(1) # polite gap
        except Exception as e:
            print(f"Error running scraper {name}: {e}")
            if scraper_fn in bihar_scrapers:
                bihar_health.append(f"{name}: ERROR ({e})")

    print("\n📊 [BIHAR HEALTH CHECK]")
    for line in bihar_health:
        print(f"  - {line}")

    print("\n🔔 Checking today's IST due-date confirmation reminders...")
    try:
        reminders_sent = check_due_date_reminders()
        print(f"🔔 Date Reminders Sent: {reminders_sent}")
    except Exception as e:
        print(f"Error checking date reminders: {e}")
            
    print("\n" + "=" * 70)
    print(f"🎉 Exam Run Complete! New Verified Active Notices Broadcasted: {total_processed}")
    print("=" * 70)
    
    # Run Tech & AI Release Radar for 'Coding with Sudhir'
    print("\n" + "=" * 70)
    print("🚀 Launching Coding with Sudhir - Tech & AI Release Radar")
    print("=" * 70)
    try:
        run_tech_radar(max_alerts=3)
    except Exception as e:
        print(f"Error running Tech Radar: {e}")

if __name__ == "__main__":
    run_all_scrapers()
