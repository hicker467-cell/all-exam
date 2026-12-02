import os
import requests
import json
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, COACHING_YOUTUBE

def send_telegram_alert(notice_data: dict, screenshot_path: str = None) -> bool:
    """
    Sends a simple, clean, zero-fluff Hindi exam notice to personal Telegram.
    If full details were not extracted from the link, clearly tells the user
    to check the link directly instead of guessing.
    """
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("Telegram bot credentials missing in config.")
        return False

    dates = notice_data.get("dates", {})
    alert_type = notice_data.get("alert_type", "LIVE_UPDATE")
    source_name = notice_data.get("source_name", "")
    title = notice_data.get("title", "")
    summary = (notice_data.get("summary_hindi") or "").strip()
    has_full_details = notice_data.get("has_full_details", bool(summary))

    dates_lines = []
    if dates.get("form_start_date"):
        dates_lines.append(f"• आवेदन शुरू: {dates['form_start_date']}")
    if dates.get("form_last_date"):
        dates_lines.append(f"• अंतिम तिथि: {dates['form_last_date']}")
    if dates.get("admit_card_date"):
        dates_lines.append(f"• एडमिट कार्ड: {dates['admit_card_date']}")
    if dates.get("exam_date"):
        dates_lines.append(f"• परीक्षा तिथि: {dates['exam_date']}")

    badge = "🟡" if alert_type == "ADVANCE_NOTICE" else "🟢"
    header = f"{badge} <b>{source_name}</b>" + (" <i>(अग्रिम सूचना)</i>" if alert_type == "ADVANCE_NOTICE" else "")

    parts = [header, f"📌 <b>{title}</b>"]

    if has_full_details and summary:
        parts.append(f"📝 <b>मुख्य बात:</b>\n{summary}")
    else:
        parts.append("ℹ️ <i>पूरी डिटेल अंदर से नहीं मिली — कृपया नीचे लिंक खोलकर खुद चेक कर लें।</i>")

    if dates_lines:
        parts.append("📅 <b>तिथियां:</b>\n" + "\n".join(dates_lines))

    caption = "\n\n".join(parts)

    buttons = []
    direct_link = notice_data.get("link")
    if direct_link:
        buttons.append([{"text": "📄 ऑफिशियल नोटिस / लिंक खोलें", "url": direct_link}])

    reply_markup = json.dumps({"inline_keyboard": buttons}) if buttons else None
    
    # 1. Try sending Photo if screenshot exists
    if screenshot_path and os.path.exists(screenshot_path):
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto"
        try:
            with open(screenshot_path, "rb") as photo:
                r = requests.post(
                    url,
                    data={"chat_id": TELEGRAM_CHAT_ID, "caption": caption[:1024], "parse_mode": "HTML", "reply_markup": reply_markup},
                    files={"photo": photo},
                    timeout=25
                )
                if r.json().get("ok"):
                    print("Telegram Photo Alert Sent Successfully!")
                    return True
        except Exception as e:
            print(f"Error sending photo alert: {e}, falling back to text message...")
            
    # 2. Fallback to regular text sendMessage
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        r = requests.post(
            url,
            data={"chat_id": TELEGRAM_CHAT_ID, "text": caption, "parse_mode": "HTML", "reply_markup": reply_markup},
            timeout=15
        )
        ok = r.json().get("ok", False)
        if ok:
            print("Telegram Text Alert Sent Successfully!")
        return ok
    except Exception as e:
        print(f"Error sending text alert: {e}")
        return False


def send_date_reminder(notice_data: dict, event_label: str, date_str: str) -> bool:
    """
    Sends a clean same-day confirmation reminder for a previously alerted upcoming date
    (e.g., form_start_date, form_last_date, admit_card_date, exam_date).
    """
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return False

    title = notice_data.get("title", "")
    source_name = notice_data.get("source_name", "")
    direct_link = notice_data.get("link", "")

    text = (
        f"🔔 <b>आज का कन्फर्मेशन रिमाइंडर ({date_str})</b>\n\n"
        f"📌 <b>{title}</b>\n"
        f"🏛️ <b>स्रोत:</b> {source_name}\n\n"
        f"✅ <b>{event_label}</b>"
    )

    buttons = []
    if direct_link:
        buttons.append([{"text": "📄 ऑफिशियल नोटिस / लिंक खोलें", "url": direct_link}])
    reply_markup = json.dumps({"inline_keyboard": buttons}) if buttons else None

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        r = requests.post(
            url,
            data={"chat_id": TELEGRAM_CHAT_ID, "text": text, "parse_mode": "HTML", "reply_markup": reply_markup},
            timeout=15
        )
        return r.json().get("ok", False)
    except Exception as e:
        print(f"Error sending date reminder: {e}")
        return False
