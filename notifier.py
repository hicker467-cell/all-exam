import os
import html
import requests
import json
from urllib.parse import urlsplit
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, COACHING_YOUTUBE


def _is_valid_http_url(url: str) -> bool:
    if not isinstance(url, str):
        return False
    u = url.strip()
    if not u or any(ch.isspace() for ch in u):
        return False
    try:
        parsed = urlsplit(u)
        return parsed.scheme.lower() in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def _build_caption(
    header: str,
    safe_title: str,
    safe_summary: str,
    has_full_details: bool,
    dates_lines: list[str],
    max_len: int | None = None,
) -> str:
    def _assemble(t: str, s: str) -> str:
        parts = [header, f"📌 <b>{t}</b>"]
        if has_full_details and s:
            parts.append(f"📝 <b>मुख्य बात:</b>\n{s}")
        elif not has_full_details:
            parts.append("ℹ️ <i>पूरी डिटेल अंदर से नहीं मिली — कृपया नीचे लिंक खोलकर खुद चेक कर लें।</i>")
        if dates_lines:
            parts.append("📅 <b>तिथियां:</b>\n" + "\n".join(dates_lines))
        return "\n\n".join(parts)

    caption = _assemble(safe_title, safe_summary)
    if max_len is None or len(caption) <= max_len:
        return caption

    # Trim plain summary first (before HTML wrapping) so tags are never bisected.
    if has_full_details and safe_summary:
        overhead = len(_assemble(safe_title, ""))
        avail = max_len - overhead - 3  # room for "..."
        if avail > 20:
            trimmed_summary = safe_summary[:avail].rstrip()
            # Avoid cutting inside an HTML entity like &amp;
            if "&" in trimmed_summary[-6:]:
                amp_idx = trimmed_summary.rfind("&")
                if ";" not in trimmed_summary[amp_idx:]:
                    trimmed_summary = trimmed_summary[:amp_idx].rstrip()
            caption = _assemble(safe_title, trimmed_summary + "...")
            if len(caption) <= max_len:
                return caption
        # Still too long: omit summary
        caption = _assemble(safe_title, "")
        if len(caption) <= max_len:
            return caption

    # Last resort: trim title safely
    overhead = len(_assemble("", ""))
    avail_title = max(10, max_len - overhead - 3)
    trimmed_title = safe_title[:avail_title].rstrip()
    if "&" in trimmed_title[-6:]:
        amp_idx = trimmed_title.rfind("&")
        if ";" not in trimmed_title[amp_idx:]:
            trimmed_title = trimmed_title[:amp_idx].rstrip()
    return _assemble(trimmed_title + "...", "")[:max_len]


def send_telegram_alert(notice_data: dict, screenshot_path: str = None) -> bool:
    """
    Sends a simple, clean, zero-fluff Hindi exam notice to personal Telegram.
    If full details were not extracted from the link, clearly tells the user
    to check the link directly instead of guessing.
    """
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("Telegram bot credentials missing in config.")
        return False

    dates = notice_data.get("dates") or {}
    alert_type = notice_data.get("alert_type", "LIVE_UPDATE")
    source_name = html.escape(str(notice_data.get("source_name") or ""), quote=False)
    title = html.escape(str(notice_data.get("title") or ""), quote=False)
    summary = html.escape(str(notice_data.get("summary_hindi") or "").strip(), quote=False)
    has_full_details = bool(notice_data.get("has_full_details", bool(summary)))

    dates_lines = []
    if dates.get("form_start_date"):
        dates_lines.append(f"• आवेदन शुरू: {html.escape(str(dates['form_start_date']), quote=False)}")
    if dates.get("form_last_date"):
        dates_lines.append(f"• अंतिम तिथि: {html.escape(str(dates['form_last_date']), quote=False)}")
    if dates.get("admit_card_date"):
        dates_lines.append(f"• एडमिट कार्ड: {html.escape(str(dates['admit_card_date']), quote=False)}")
    if dates.get("exam_date"):
        dates_lines.append(f"• परीक्षा तिथि: {html.escape(str(dates['exam_date']), quote=False)}")

    badge = "🟡" if alert_type == "ADVANCE_NOTICE" else "🟢"
    header = f"{badge} <b>{source_name}</b>" + (" <i>(अग्रिम सूचना)</i>" if alert_type == "ADVANCE_NOTICE" else "")

    photo_caption = _build_caption(header, title, summary, has_full_details, dates_lines, max_len=1024)
    text_message = _build_caption(header, title, summary, has_full_details, dates_lines, max_len=4096)

    buttons = []
    direct_link = (notice_data.get("link") or "").strip()
    if _is_valid_http_url(direct_link):
        buttons.append([{"text": "📄 ऑफिशियल नोटिस / लिंक खोलें", "url": direct_link}])

    reply_markup = json.dumps({"inline_keyboard": buttons}) if buttons else None

    # 1. Try sending Photo if screenshot exists
    if screenshot_path and os.path.exists(screenshot_path):
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto"
        try:
            with open(screenshot_path, "rb") as photo:
                payload = {"chat_id": TELEGRAM_CHAT_ID, "caption": photo_caption, "parse_mode": "HTML"}
                if reply_markup:
                    payload["reply_markup"] = reply_markup
                r = requests.post(
                    url,
                    data=payload,
                    files={"photo": photo},
                    timeout=25
                )
                resp_json = r.json() if r.headers.get("content-type", "").startswith("application/json") or r.text.startswith("{") else {}
                if r.status_code == 200 and resp_json.get("ok"):
                    print("Telegram Photo Alert Sent Successfully!")
                    return True
                print(f"Telegram sendPhoto failed (HTTP {r.status_code}): {r.text[:300]}")
        except Exception as e:
            print(f"Error sending photo alert: {e}, falling back to text message...")

    # 2. Fallback to regular text sendMessage
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        payload = {"chat_id": TELEGRAM_CHAT_ID, "text": text_message, "parse_mode": "HTML"}
        if reply_markup:
            payload["reply_markup"] = reply_markup
        r = requests.post(
            url,
            data=payload,
            timeout=15
        )
        resp_json = r.json() if r.headers.get("content-type", "").startswith("application/json") or r.text.startswith("{") else {}
        ok = r.status_code == 200 and resp_json.get("ok", False)
        if ok:
            print("Telegram Text Alert Sent Successfully!")
        else:
            print(f"Telegram sendMessage failed (HTTP {r.status_code}): {r.text[:300]}")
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

    title = html.escape(str(notice_data.get("title") or ""), quote=False)
    source_name = html.escape(str(notice_data.get("source_name") or ""), quote=False)
    safe_date = html.escape(str(date_str or ""), quote=False)
    safe_label = html.escape(str(event_label or ""), quote=False)
    direct_link = (notice_data.get("link") or "").strip()

    text = (
        f"🔔 <b>आज का कन्फर्मेशन रिमाइंडर ({safe_date})</b>\n\n"
        f"📌 <b>{title}</b>\n"
        f"🏛️ <b>स्रोत:</b> {source_name}\n\n"
        f"✅ <b>{safe_label}</b>"
    )

    buttons = []
    if _is_valid_http_url(direct_link):
        buttons.append([{"text": "📄 ऑफिशियल नोटिस / लिंक खोलें", "url": direct_link}])
    reply_markup = json.dumps({"inline_keyboard": buttons}) if buttons else None

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        payload = {"chat_id": TELEGRAM_CHAT_ID, "text": text, "parse_mode": "HTML"}
        if reply_markup:
            payload["reply_markup"] = reply_markup
        r = requests.post(
            url,
            data=payload,
            timeout=15
        )
        resp_json = r.json() if r.headers.get("content-type", "").startswith("application/json") or r.text.startswith("{") else {}
        ok = r.status_code == 200 and resp_json.get("ok", False)
        if not ok:
            print(f"Telegram send_date_reminder failed (HTTP {r.status_code}): {r.text[:300]}")
        return ok
    except Exception as e:
        print(f"Error sending date reminder: {e}")
        return False
