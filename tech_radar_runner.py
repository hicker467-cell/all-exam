import time
import os
import sys

# Ensure current directory is on sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database import generate_tech_dedup_hash, is_tech_duplicate, save_tech_notification
from ai_tech_parser import analyze_tech_update
from tech_notifier import send_tech_telegram_alert
from scrapers.tech_radar import scrape_all_tech
from content_extractor import extract_content_from_link

# Master Channel Blacklist - Topics already recorded and live on @CodingWithSudhir
ALREADY_PRODUCED_KEYWORDS = [
    "python is not recognized", "pip is not recognized", "java is not recognized",
    "npm is not recognized", "psql is not recognized", "gcc is not recognized",
    "irm is not recognized", "running scripts is disabled", "mysql root password",
    "mysql error 1045", "access denied for user root", "port 3306 in use",
    "java4shell", "cve-2026-114938", "cve-2026-111760", "cve-2026-125396",
    "typing master", "winrar", "7-zip", "virtualbox",
    "bun on windows", "ruby on windows", "php on windows", "go on windows",
    "postgresql 19", "node.js on windows 11", "setup c and c++",
    "download and install mysql"
]

def is_already_produced_on_channel(title: str, tool_name: str) -> bool:
    combined = f"{title.lower()} {tool_name.lower()}"
    return any(kw in combined for kw in ALREADY_PRODUCED_KEYWORDS)

def process_tech_item(item: dict, dry_run: bool = False):
    tool_id = item.get("tool_id", "")
    version_tag = item.get("version_tag", "")
    title = item.get("title", "")
    link = item.get("link", "")
    content = item.get("content_snippet", "")
    update_type = item.get("update_type", "Software Release")
    
    print(f"\n🔎 [TECH SCAN] Checking: {title} ({version_tag})", flush=True)

    # 0. Skip topics already produced on the channel
    if is_already_produced_on_channel(title, tool_id):
        print(f"⏭️ [ALREADY ON CHANNEL] '{title}' has already been produced and uploaded. Skipping.", flush=True)
        return False
    
    # 1. Deduplication Check
    dedup_hash = generate_tech_dedup_hash(tool_id, version_tag, link=link, title=title)
    if is_tech_duplicate(dedup_hash, link=link, title=title):
        print(f"⏩ [ALREADY SENT] {title} previously notified. Skipping.", flush=True)
        return False
        
    # Lazy content extraction if snippet is empty
    if not content and link:
        print(f"📥 [EXTRACTING ARTICLE] Fetching article content from {link[:50]}...", flush=True)
        content = extract_content_from_link(link, timeout=8)
        
    # 2. AI Analysis using Groq
    print(f"🤖 [AI EVALUATING] Analyzing with Groq AI for 'Coding with Sudhir' blueprint...", flush=True)
    ai_result = analyze_tech_update(title, content, link, update_type)
    
    if not ai_result.get("is_worthy_for_video", True):
        print(f"🛑 [LOW PRIORITY] AI decided this is not worth a video right now.", flush=True)
        return False
        
    payload = {
        "tool_id": tool_id,
        "version_tag": version_tag,
        "dedup_hash": dedup_hash,
        "title": title,
        "tool_name": ai_result.get("tool_name", title),
        "category": ai_result.get("category", update_type),
        "release_badge": item.get("release_badge", "🟢 FRESH"),
        "why_viral": ai_result.get("why_viral", ""),
        "youtube_title": ai_result.get("youtube_title", f"How to Install {title} on Windows 11"),
        "target_duration": ai_result.get("target_duration", "2.5 Minutes"),
        "screen_recording_blueprint": ai_result.get("screen_recording_blueprint", []),
        "hindi_tip_for_sudhir": ai_result.get("hindi_tip_for_sudhir", ""),
        "youtube_tags": ai_result.get("youtube_tags", []),
        "link": link
    }
    
    if dry_run:
        print("\n" + "=" * 50, flush=True)
        print("🎯 [DRY RUN PREVIEW - CODING WITH SUDHIR]", flush=True)
        print("=" * 50, flush=True)
        print(f"📦 Tool Name:    {payload['tool_name']}", flush=True)
        print(f"🎬 YouTube Title: {payload['youtube_title']}", flush=True)
        print(f"⏱️ Duration:     {payload['target_duration']}", flush=True)
        print(f"🔥 Why Viral:    {payload['why_viral']}", flush=True)
        print(f"📋 Blueprint:", flush=True)
        for i, step in enumerate(payload['screen_recording_blueprint'], 1):
            print(f"   {i}. {step}", flush=True)
        print(f"💡 Hindi Tip:    {payload['hindi_tip_for_sudhir']}", flush=True)
        print(f"🔗 Link:         {payload['link']}", flush=True)
        print("=" * 50 + "\n", flush=True)
        return True

    # 3. ALWAYS save to MongoDB database (so Antigravity/laptop can query and filter later)
    save_tech_notification(payload)
    print(f"💾 [SAVED TO DATABASE] '{payload['tool_name']}' recorded in MongoDB.", flush=True)

    # 4. Strict Urgent-Only Telegram Filter:
    # Only send a Telegram alert if a video is URGENTLY REQUIRED TODAY:
    # - Critical security bug / Day-0 CVE / RCE exploit in the wild
    # - Breaking viral Day-0 AI model launch (priority score >= 95)
    title_lower = title.lower()
    cat_lower = payload.get("category", "").lower()
    score = item.get("priority_score", 0)

    is_urgent = (
        "critical bug" in cat_lower
        or "security patch" in cat_lower
        or "cve-" in title_lower
        or "zero-day" in title_lower
        or "vulnerability" in title_lower
        or "remote code execution" in title_lower
        or score >= 95
    )

    if is_urgent:
        print(f"🚨 [URGENT ALERT DETECTED] Dispatching to Telegram immediately!", flush=True)
        send_tech_telegram_alert(payload)
        return True
    else:
        print(f"🤫 [QUIET MODE] Routine release saved to DB only. Telegram notification NOT sent.", flush=True)
        return True

def run_tech_radar(dry_run: bool = False, max_alerts: int = 2):
    print("=" * 65, flush=True)
    print("🚀 Coding with Sudhir - Tech & AI Release Radar Engine", flush=True)
    print("=" * 65, flush=True)
    
    items = scrape_all_tech()
    print(f"Found {len(items)} total candidate tech updates.", flush=True)

    # 3-Tier Smart Priority Sorting Engine
    def priority_rank(it):
        score = it.get("priority_score", 0)
        ut = it.get("update_type", "")
        age = it.get("age_days", 99)
        
        if score <= 0:
            if ut == "Software Version Release":
                if age <= 2:
                    score = 96 - (age * 2)
                elif age <= 7:
                    score = 86 - age
                else:
                    score = 65
            elif ut == "Universal Laptop / Windows Issue":
                score = 88
            elif ut == "Critical Bug / Security Patch":
                score = 92 if age <= 3 else 75
            elif ut == "High Search Error Fix":
                score = 72
            else:
                score = 60
            it["priority_score"] = score
            
        return -score

    items.sort(key=priority_rank)
    
    urgent_sent = 0
    saved_to_db = 0
    
    for item in items:
        # Don't overwhelm Groq API or scan loop, process up to 10 items per run
        if saved_to_db >= 10 or urgent_sent >= max_alerts:
            break
        try:
            status = process_tech_item(item, dry_run=dry_run)
            if status is True:
                saved_to_db += 1
                # If urgent alert was sent, track it
                title_lower = item.get("title", "").lower()
                cat_lower = item.get("update_type", "").lower()
                if "critical bug" in cat_lower or "security" in cat_lower or "cve-" in title_lower:
                    urgent_sent += 1
                time.sleep(1)
        except Exception as e:
            print(f"Error processing {item.get('title')}: {e}", flush=True)
            
    print("\n" + "=" * 65, flush=True)
    print(f"🎉 Radar Scan Complete! Saved {saved_to_db} items to DB. Sent {urgent_sent} urgent alerts.", flush=True)
    print("=" * 65, flush=True)

if __name__ == "__main__":
    is_dry = "--dry-run" in sys.argv
    run_tech_radar(dry_run=is_dry, max_alerts=1)
