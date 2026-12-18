import json
import time
from datetime import datetime, timezone, timedelta
from groq import Groq
from config import GROQ_API_KEY, AI_MODEL

_client = None
_FALLBACK_MODELS = ["openai/gpt-oss-20b", "qwen/qwen3.8-27b", "llama-3.1-8b-instant"]


def get_ai_client():
    global _client
    if _client is None:
        _client = Groq(api_key=GROQ_API_KEY)
    return _client


def _is_rate_limit_error(err: Exception) -> bool:
    msg = str(err).lower()
    return "429" in msg or "rate_limit" in msg or "rate limit" in msg


def _is_model_unavailable_error(err: Exception) -> bool:
    msg = str(err).lower()
    return "404" in msg or "model_not_found" in msg or "decommissioned" in msg or "does not exist" in msg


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

    prompt = f"""Exam & Scholarship Analyst for Sagar Coaching Centre.
Today: {today_str} | Sessions: {current_year}-{current_year + 1}, {current_year + 1}-{current_year + 2}.

TARGET (Class 1-12 India): NMMS, Navodaya (JNVST 6/9), Sainik School (AISSEE 6/9), RMS CET, RIMC, Sir CV Raman Science & Ramanujan Maths Talent, Atal Awasiya, VidyaGyan, EMRS, Simultala (SAV), Netarhat, CHS BHU, Dakshana, KGBV, Bihar Kanya Awasiya, BSEB/UPMSP (10th/12th), DCECE/JEECUP, ITICAT, Medhasoft, PM Yashasvi, SHRESHTA.

REJECT: Adult jobs (UPSC, BPSC Civil, SSC, Police/Daroga, Bank, Railway, AIBE, NEET PG, UGC NET), lifestyle/interview/story articles, past years (2020-2025, 2024-25, 2025-26), or notices whose form_last_date/exam_date has clearly passed before {today_str}.
ACTIVE ("is_active_future_event": true): Any live/active notice for {current_year} or {current_year + 1} (e.g., "Application Form live!", Admit Card >= {today_str}, or Result/Merit List/Answer Key with "(Uploaded: DD-MMM-YY)" within 30 days of {today_str}) when no expired deadline is present.

ALERT TYPE:
- "ADVANCE_NOTICE": only if explicitly scheduled for a future date ("कल जारी होगा", "will be released on...").
- "LIVE_UPDATE": already released/live (form, admit card, city slip, result, notice).

ZERO-GUESSING: Never invent dates/facts. Translate non-Hindi details into factual Hindi. If Content/Snippet has concrete details beyond title, set "has_full_details": true and write 1-2 short Hindi bullets; else set "has_full_details": false and "summary_hindi": "".

Source: {source_name}
Title: {raw_title}
Content: {(text_snippet or "")[:1000]}

Return STRICT JSON ONLY:
{{"is_target_exam": true/false, "is_active_future_event": true/false, "alert_type": "ADVANCE_NOTICE"|"LIVE_UPDATE", "has_full_details": true/false, "rejection_reason": "", "academic_year": "{current_year}-{current_year + 1}", "dates": {{"form_start_date": "YYYY-MM-DD or empty", "form_last_date": "YYYY-MM-DD or empty", "admit_card_date": "YYYY-MM-DD or empty", "exam_date": "YYYY-MM-DD or empty"}}, "summary_hindi": "", "youtube_metadata": {{"title": "", "tags": ["exam notice"]}}}}"""

    snippet_clean = " ".join((text_snippet or "").split()).lower()
    title_clean = " ".join((raw_title or "").split()).lower()
    has_extra_text = bool(snippet_clean) and snippet_clean != title_clean

    models_to_try = [AI_MODEL] + [m for m in _FALLBACK_MODELS if m != AI_MODEL]
    backoff_delays = [0, 12, 25]
    last_err = None

    for delay in backoff_delays:
        if delay:
            print(f"⏳ Groq rate-limit backoff: sleeping {delay}s before retry...")
            time.sleep(delay)
        saw_rate_limit = False
        for model_name in models_to_try:
            try:
                resp = client.chat.completions.create(
                    model=model_name,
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
                last_err = e
                if _is_rate_limit_error(e):
                    saw_rate_limit = True
                    print(f"⚠️ Groq 429/rate-limit on {model_name}: {e}")
                    continue
                if _is_model_unavailable_error(e):
                    print(f"⚠️ Groq model unavailable ({model_name}): {e}")
                    continue
                print(f"AI Analysis Error ({model_name}): {e}")
                break
        if not saw_rate_limit:
            break

    print(f"AI Analysis Error: {last_err}")
    return {
        "is_target_exam": False,
        "is_active_future_event": False,
        "alert_type": "LIVE_UPDATE",
        "has_full_details": False,
        "rejection_reason": f"AI analysis failed: {last_err}",
        "academic_year": f"{current_year}-{current_year + 1}",
        "dates": {},
        "summary_hindi": "",
        "youtube_metadata": {
            "title": "",
            "tags": ["exam notice"]
        }
    }
