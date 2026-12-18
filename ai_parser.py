import json
from datetime import datetime, timezone, timedelta
from groq import Groq
from config import GROQ_API_KEY, AI_MODEL

_client = None

def get_ai_client():
    global _client
    if _client is None:
        _client = Groq(api_key=GROQ_API_KEY)
    return _client

def analyze_notice(raw_title: str, text_snippet: str, source_name: str) -> dict:
    """
    Uses Groq AI to extract structured dates, verify authenticity,
    filter out irrelevant jobs or past expired events,
    detect whether it is an ADVANCE UPCOMING ALERT vs LIVE NOTICE,
    and generate student-friendly Hindi summary and YouTube metadata.
    """
    client = get_ai_client()
    ist_now = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
    today_str = ist_now.strftime("%Y-%m-%d")
    current_year = ist_now.year
    
    prompt = f"""
You are the Chief Exam & Scholarship Analyst for Sagar Coaching Centre (Bhagwanpur).
Today's Date: {today_str}
Current Academic Sessions: {current_year}-{current_year + 1} and {current_year + 1}-{current_year + 2}.

TARGET AUDIENCE:
Class 1 to 12 students across India (Hindi belt states: Bihar, UP, MP, Rajasthan, Jharkhand, Chhattisgarh, Haryana, Delhi; plus high-volume NMMS states: Maharashtra, West Bengal, Tamil Nadu, Karnataka, Gujarat, Andhra Pradesh, Kerala, Odisha).
TARGET EXAMS:
1. NMMS Scholarship (Class 8 - All major Indian states)
2. Navodaya Vidyalaya (JNVST Class 6 & 9)
3. Sainik School (AISSEE Class 6 & 9), Rashtriya Military School (RMS CET Class 6 & 9) & RIMC Dehradun
4. Sir CV Raman Science Talent & Ramanujan Maths Talent Search (Class 6-12)
5. Atal Awasiya Vidyalaya (Class 6 & 9), VidyaGyan School & EMRS
6. Simultala Awasiya Vidyalaya (SAV), Netarhat Vidyalaya, CHS BHU, Dakshana, KGBV & Bihar OBC/EBC Kanya Awasiya Vidyalaya
7. State Boards: BSEB Matric & Inter (10th/12th), UPMSP (10th/12th)
8. Polytechnic (DCECE / JEECUP) & ITICAT (Class 10 level)
9. State Scholarships: Medhasoft (Bihar Class 1-12, Kanya Utthan ₹25,000, Balak/Balika ₹10,000)
10. PM Yashasvi & SHRESHTA

IRRELEVANT TOPICS TO REJECT:
- Adult jobs (UPSC, BPSC Civil, SSC CGL/CHSL, Police Constable, Daroga, Bank PO, Railway Group D, AIBE, NEET PG, UGC NET)
- General articles, interview schedules, motivational stories, unrelated lifestyle news.
- Any notice from past years (2020–2025, 2024-25, 2025-26) or any old/stale notice from earlier months of {current_year} whose deadlines, exam, or event have already passed prior to {today_str} MUST set "is_active_future_event": false. EXCEPTION: ONLY if a Result, Merit List, or Answer Key was declared RECENTLY (within the last 30 days of {today_str}) or an Admit Card is for an UPCOMING exam (>= {today_str}), set "is_active_future_event": true; older/archived results or past-exam admit cards MUST be false.

ALERT TYPE CLASSIFICATION:
- "ADVANCE_NOTICE": ONLY if the notice explicitly says an admit card, result, or form WILL BE released on a future date (e.g., "कल जारी होगा", "1 दिसंबर से शुरू", "will be released on..."). If an Exam City Slip, Admit Card, Notice, or List is ALREADY released/allotted, it is "LIVE_UPDATE".
- "LIVE_UPDATE": If the notice, city slip, admit card, form, or result is already live/released right now.

STRICT ZERO-GUESSING RULE:
- NEVER invent or guess facts, dates, or status (do NOT say "आवेदन खुल गया है", "कब आएगा?", or "हमारे कोचिंग से संपर्क करें" unless explicitly stated in the text).
- If the notice is in English or a regional language (Marathi, Gujarati, Bengali, Tamil, Telugu, Kannada, Malayalam, Odia, Punjabi), read/translate its factual meaning into clear Hindi in "summary_hindi".
- If Content/Snippet has concrete details (dates, instructions, or clear facts beyond the title), set "has_full_details": true and write 1-2 short, factual bullet points in "summary_hindi" strictly from the given text.
- If Content/Snippet is empty, scanned, or only repeats the title without extra details, set "has_full_details": false and leave "summary_hindi": "".

Analyze this notice from source '{source_name}':
Title: {raw_title}
Content / Snippet: {text_snippet[:1500]}

Return STRICT JSON ONLY:
{{
  "is_target_exam": true or false,
  "is_active_future_event": true or false,
  "alert_type": "ADVANCE_NOTICE" or "LIVE_UPDATE",
  "has_full_details": true or false,
  "rejection_reason": "Explanation if false, else empty",
  "academic_year": "{current_year}-{current_year + 1}",
  "dates": {{
    "form_start_date": "YYYY-MM-DD or empty",
    "form_last_date": "YYYY-MM-DD or empty",
    "admit_card_date": "YYYY-MM-DD or empty",
    "exam_date": "YYYY-MM-DD or empty"
  }},
  "summary_hindi": "1-2 short factual bullet points in Hindi ONLY if has_full_details is true, else empty string",
  "youtube_metadata": {{
    "title": "",
    "tags": ["exam notice"]
  }}
}}
"""

    snippet_clean = " ".join((text_snippet or "").split()).lower()
    title_clean = " ".join((raw_title or "").split()).lower()
    has_extra_text = bool(snippet_clean) and snippet_clean != title_clean

    try:
        resp = client.chat.completions.create(
            model=AI_MODEL,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            temperature=0.1
        )
        result = json.loads(resp.choices[0].message.content)
        if not isinstance(result, dict):
            raise ValueError("AI response is not a JSON object")
        if not isinstance(result.get("dates"), dict):
            result["dates"] = {}
        if not has_extra_text:
            result["has_full_details"] = False
            result["summary_hindi"] = ""
        return result
    except Exception as e:
        print(f"AI Analysis Error: {e}")
        return {
            "is_target_exam": False,
            "is_active_future_event": False,
            "alert_type": "LIVE_UPDATE",
            "has_full_details": False,
            "rejection_reason": f"AI analysis failed: {e}",
            "academic_year": f"{current_year}-{current_year + 1}",
            "dates": {},
            "summary_hindi": "",
            "youtube_metadata": {
                "title": "",
                "tags": ["exam notice"]
            }
        }
