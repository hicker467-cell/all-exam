import time
import os
import re
import sys

# Ensure current directory is on sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database import generate_tech_dedup_hash, is_tech_duplicate, save_tech_notification, is_video_already_on_channel
from ai_tech_parser import analyze_tech_update
from tech_notifier import send_tech_telegram_alert, send_tech_telegram_digest
from scrapers.tech_radar import scrape_all_tech
from content_extractor import extract_content_from_link

def process_tech_item(item: dict, dry_run: bool = False):
    tool_id = item.get("tool_id", "")
    version_tag = item.get("version_tag", "")
    title = item.get("title", "")
    link = item.get("link", "")
    content = item.get("content_snippet", "")
    update_type = item.get("update_type", "Software Release")
    
    print(f"\n🔎 [TECH SCAN] Checking: {title} ({version_tag})", flush=True)

    # Deduplication Check (Only skip if the exact same link/update was already sent to Telegram)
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

    # 3. Telegram Notification Filter (ONLY very important major updates / critical exploits):
    # Everything else is saved silently to MongoDB without spamming Telegram.
    text_blob = f"{title} {version_tag} {content[:600]}".lower()
    is_critical_exploit = any(
        kw in text_blob
        for kw in ["zero-day", "0-day", "actively exploited", "remote code execution", "rce", "critical vulnerability", "emergency patch"]
    )
    is_major_semver = bool(re.search(r'\bv?\d+\.0(?:\.0)?\b', f"{version_tag} {title}"))
    is_minor_patch = bool(re.search(r'\bv?\d+\.(?:[1-9]\d*\.\d+|\d+\.[1-9]\d*)\b', f"{version_tag} {title}")) and not is_major_semver
    ai_major_urgent = bool(ai_result.get("is_major_urgent", False))

    should_notify = is_critical_exploit or (
        (is_major_semver or ai_major_urgent) and not is_minor_patch
    )

    payload["notified_telegram"] = should_notify
    payload["is_major_urgent"] = should_notify

    # 4. ALWAYS save to MongoDB database (so Antigravity/laptop can query and filter later)
    save_tech_notification(payload)
    print(f"💾 [SAVED TO DATABASE] '{payload['tool_name']}' recorded in MongoDB (Telegram={should_notify}).", flush=True)

    if should_notify:
        print(f"🚨 [QUEUED FOR TELEGRAM] Major Update / Critical Exploit queued for digest!", flush=True)
        return payload
    else:
        print(f"🤫 [DB ONLY - NO TELEGRAM] Minor/routine update saved to DB quietly.", flush=True)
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
    digest_items = []
    
    for item in items:
        # Don't overwhelm Groq API or scan loop, process up to 10 items per run
        if saved_to_db >= 10:
            break
        try:
            status = process_tech_item(item, dry_run=dry_run)
            if isinstance(status, dict):
                saved_to_db += 1
                digest_items.append(status)
                title_lower = item.get("title", "").lower()
                cat_lower = item.get("update_type", "").lower()
                if "critical bug" in cat_lower or "security" in cat_lower or "cve-" in title_lower:
                    urgent_sent += 1
                time.sleep(1)
            elif status is True:
                saved_to_db += 1
                time.sleep(1)
        except Exception as e:
            print(f"Error processing {item.get('title')}: {e}", flush=True)

    if digest_items and not dry_run:
        print(f"\n📨 [SENDING SINGLE-FRAME DIGEST] Combining {len(digest_items)} notifications into 1 message...", flush=True)
        send_tech_telegram_digest(digest_items)
            
    print("\n" + "=" * 65, flush=True)
    print(f"🎉 Radar Scan Complete! Saved {saved_to_db} items to DB. Sent {len(digest_items)} alerts in 1 digest ({urgent_sent} urgent).", flush=True)
    print("=" * 65, flush=True)

if __name__ == "__main__":
    is_dry = "--dry-run" in sys.argv
    run_tech_radar(dry_run=is_dry, max_alerts=1)
