import re
import time
import os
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

    # 3. ALWAYS save to MongoDB database (so Antigravity/laptop can query and filter later)
    save_tech_notification(payload)
    print(f"💾 [SAVED TO DATABASE] '{payload['tool_name']}' recorded in MongoDB.", flush=True)

    # 4. Telegram Notification Filter (MAJOR / CRITICAL ONLY):
    # Only notify on Telegram for major releases, breakthrough AI tools, or critical CVEs/Zero-Days.
    # Routine minor/patch updates are saved to MongoDB silently without spamming Telegram.
    title_lower = title.lower()
    cat_lower = payload.get("category", "").lower()
    ut_lower = update_type.lower()
    ver_lower = (version_tag or "").lower()
    combined_text = f"{title_lower} {ver_lower}"

    is_prerelease = any(tag in combined_text for tag in ["beta", "alpha", "rc", "nightly", "canary", "preview", "dev"])
    # Check for minor/patch version like 1.2.3 or 0.40.19 (patch > 0, or 0.x.y where y > 0)
    patch_match = re.search(r"\bv?(\d+)\.(\d+)\.(\d+)\b", combined_text)
    is_patch_release = False
    is_major_zero_release = False
    if patch_match:
        maj, min_v, pat = int(patch_match.group(1)), int(patch_match.group(2)), int(patch_match.group(3))
        if pat > 0:
            is_patch_release = True
        elif min_v == 0 and pat == 0 and maj > 0:
            is_major_zero_release = True
    else:
        # Check X.0 format (e.g., "4.0", "v5.0")
        if re.search(r"\bv?\d+\.0\b", combined_text):
            is_major_zero_release = True

    is_critical_security = (
        "zero-day" in title_lower
        or "0-day" in title_lower
        or "rce" in title_lower
        or "remote code execution" in title_lower
        or "actively exploited" in title_lower
        or ("cve-" in title_lower and ("critical" in title_lower or "high" in title_lower or "patch" in title_lower))
        or ("critical bug" in cat_lower and not is_prerelease)
    )

    ai_major_flag = bool(ai_result.get("is_major_telegram_alert", False))

    should_notify = (
        is_critical_security
        or (not is_prerelease and not is_patch_release and (is_major_zero_release or ai_major_flag))
    )

    if should_notify:
        print(f"📌 [QUEUED FOR DIGEST] Major/Critical update queued for Telegram digest!", flush=True)
        return payload
    else:
        print(f"🤫 [QUIET MODE - DB ONLY] Minor/patch/non-urgent update saved to MongoDB only. Telegram skipped.", flush=True)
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
