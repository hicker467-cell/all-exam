import os
import json
import urllib.request
import urllib.parse
import requests
from datetime import datetime, timezone, timedelta
from database import get_db
from ai_parser import get_ai_client
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, COACHING_YOUTUBE, AI_MODEL

IST = timezone(timedelta(hours=5, minutes=30))

# Core coaching search seeds for Hindi Belt (Bihar, UP, etc.)
SEARCH_SEEDS = [
    ("बिहार बोर्ड (BSEB 10th/12th)", ["Bihar Board 10th time table ", "BSEB 10th model paper 2027 ", "Bihar Board 12th exam date "]),
    ("UP Board (UPMSP 10th/12th)", ["UP Board 10th time table 2027 ", "UPMSP centre list 2027 ", "UP Board practical exam "]),
    ("NMMS छात्रवृत्ति (कक्षा 8)", ["NMMS exam 2026 class 8 ", "Bihar NMMS 2027 ", "NMMS answer key 2026 "]),
    ("नवोदय व सैनिक स्कूल", ["Navodaya form 2027 class 6 ", "Sainik School AISSEE 2027 "]),
    ("अटल आवासीय विद्यालय", ["Atal Awasiya Vidyalaya form 2027 ", "अटल आवासीय विद्यालय प्रवेश परीक्षा "])
]

def fetch_top_youtube_searches(query: str, limit: int = 2) -> list:
    """
    Fetches real-time trending search queries from Google/YouTube Autocomplete API for India.
    """
    try:
        q = urllib.parse.quote(query)
        url = f"https://suggestqueries.google.com/complete/search?client=firefox&ds=yt&q={q}&hl=hi&gl=IN"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        resp = urllib.request.urlopen(req, timeout=6)
        data = json.loads(resp.read().decode("utf-8"))
        if len(data) > 1 and isinstance(data[1], list):
            return [s.strip() for s in data[1][:limit] if len(s.strip()) > 5]
    except Exception as e:
        print(f"Error fetching suggestions for '{query}': {e}")
    return []

def collect_trending_searches() -> dict:
    """
    Collects top trending student searches across core categories.
    """
    trends = {}
    for category, queries in SEARCH_SEEDS:
        collected = []
        for q in queries:
            results = fetch_top_youtube_searches(q, limit=2)
            for r in results:
                if r not in collected:
                    collected.append(r)
        trends[category] = collected[:3]
    return trends

def generate_trends_ai_summary(trends_data: dict) -> list:
    """
    Uses Groq AI to turn raw search queries into viral YouTube video suggestions for Sagar Sir.
    """
    client = get_ai_client()
    today_str = datetime.now(IST).strftime("%d %B %Y")
    
    prompt = f"""
You are the Chief YouTube Strategist for Sagar Coaching Centre, Bhagwanpur.
Today's Date: {today_str}
Target Audience: Class 1 to 12 students and parents in Bihar, UP, and Hindi belt.

Here are the real-time top searches currently trending on YouTube & Google:
{json.dumps(trends_data, ensure_ascii=False, indent=2)}

Create 3 to 4 High-Impact YouTube Video Ideas for Sagar Sir to record today.
For each video, return in strict JSON format:
{{
  "recommendations": [
    {{
      "category": "Exam / Board Name",
      "top_search_query": "Exact query students are typing",
      "video_title": "High-CTR Viral Title in Hindi+English (with 'By Sagar Sir')",
      "key_points_to_speak": "2 short bullet points on what to cover in the 5-min video",
      "hashtags": "#Tag1 #Tag2 #SagarSir"
    }}
  ]
}}
"""
    try:
        resp = client.chat.completions.create(
            model=AI_MODEL,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            temperature=0.3
        )
        data = json.loads(resp.choices[0].message.content)
        return data.get("recommendations", [])
    except Exception as e:
        print(f"AI Trends Summary Error: {e}")
        return []

def send_trends_telegram_alert(recommendations: list) -> bool:
    """
    Sends the formatted Daily Trending Video Ideas digest to Telegram.
    """
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID or not recommendations:
        return False
        
    today_str = datetime.now(IST).strftime("%d %b %Y")
    
    msg_lines = [
        f"🔥 <b>[दैनिक यूट्यूब सर्च ट्रेंड्स - {today_str}]</b>",
        f"<i>(स्रोत: Google & YouTube Live Search - Bihar, UP & Hindi States)</i>\n",
        f"नमस्ते सागर सर! आज छात्र यूट्यूब पर ये टॉपिक्स सबसे ज्यादा सर्च कर रहे हैं। इन पर तुरंत वीडियो बनाएं:\n"
    ]
    
    for idx, rec in enumerate(recommendations, 1):
        msg_lines.append(f"📌 <b>{idx}. {rec.get('category', 'Exam Alert')}</b>")
        msg_lines.append(f"🔍 <b>छात्र क्या सर्च कर रहे हैं:</b> <code>{rec.get('top_search_query', '')}</code>")
        msg_lines.append(f"🎬 <b>वीडियो टाइटल सुझाव:</b>\n<code>{rec.get('video_title', '')}</code>")
        msg_lines.append(f"💡 <b>वीडियो में क्या बताएं:</b> {rec.get('key_points_to_speak', '')}")
        msg_lines.append(f"🏷️ {rec.get('hashtags', '#SagarCoaching')}\n")
        
    msg_lines.append(f"🚀 <i>इन टॉपिक्स पर आज ही 5-10 मिनट का वीडियो बनाकर अपलोड करें, अधिकतम व्यूज मिलेंगे!</i>")
    
    full_text = "\n".join(msg_lines)
    
    buttons = [
        [{"text": "📺 सागर कोचिंग YouTube चैनल", "url": COACHING_YOUTUBE}]
    ]
    reply_markup = json.dumps({"inline_keyboard": buttons})
    
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        r = requests.post(
            url,
            data={"chat_id": TELEGRAM_CHAT_ID, "text": full_text, "parse_mode": "HTML", "reply_markup": reply_markup},
            timeout=15
        )
        ok = r.json().get("ok", False)
        if ok:
            print("Daily YouTube Trends Digest Sent to Telegram Successfully!")
        return ok
    except Exception as e:
        print(f"Error sending trends alert: {e}")
        return False

def run_youtube_trends_radar(force: bool = False):
    """
    Runs the YouTube Trends Radar once every 24 hours (recorded in MongoDB).
    """
    db = get_db()
    today_key = datetime.now(IST).strftime("%Y-%m-%d")
    doc_id = f"youtube_trends_{today_key}"
    
    # Deduplication: Check if already sent today
    if not force:
        existing = db.notifications.find_one({"dedup_hash": doc_id})
        if existing:
            print(f"⏩ [TRENDS ALREADY SENT] Daily YouTube trends digest already sent for {today_key}. Skipping.")
            return False
            
    print(f"\n📊 [TRENDS RADAR] Scanning live Google/YouTube student searches for {today_key}...")
    trends_data = collect_trending_searches()
    print(f"Collected raw trend categories: {list(trends_data.keys())}")
    
    print("🤖 [AI ANALYZING] Generating high-CTR video suggestions...")
    recommendations = generate_trends_ai_summary(trends_data)
    if not recommendations:
        print("No recommendations generated. Skipping.")
        return False
        
    # Send Telegram alert
    sent = send_trends_telegram_alert(recommendations)
    if sent:
        # Save record in MongoDB with 30-day TTL support
        doc = {
            "exam_id": "youtube_trends_digest",
            "source_name": "Google & YouTube Trends (Bihar & UP)",
            "title": f"Daily YouTube Video Trends Digest ({today_key})",
            "dedup_hash": doc_id,
            "recommendations": recommendations,
            "created_at": datetime.utcnow()
        }
        db.notifications.insert_one(doc)
        print(f"💾 [SAVED] Daily trends digest recorded in MongoDB.")
        return True
    return False

if __name__ == "__main__":
    run_youtube_trends_radar(force=True)
