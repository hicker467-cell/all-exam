import hashlib
import re
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
from pymongo import MongoClient
from pymongo.errors import OperationFailure
from datetime import datetime, timezone
from config import MONGO_URI, DB_NAME

_TRACKING_PARAMS = {"v", "fbclid", "gclid", "ref", "_ga", "mc_cid", "mc_eid"}


def _canonicalize_link(link: str) -> str:
    raw = (link or "").strip()
    if not raw:
        return ""
    try:
        parts = urlsplit(raw)
        if not parts.scheme or not parts.netloc:
            return raw.lower()
        kept_qs = [
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_PARAMS
        ]
        kept_qs.sort()
        return urlunsplit((
            parts.scheme.lower(),
            parts.netloc.lower(),
            parts.path.rstrip("/") or "/",
            urlencode(kept_qs),
            "",
        ))
    except Exception:
        return raw.lower()

_client = None
_db = None

def get_db():
    global _client, _db
    if _db is None:
        _client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=8000)
        _db = _client.get_database(DB_NAME)
        # Unique index on dedup_hash for 100% duplicate prevention
        _db.notifications.create_index("dedup_hash", unique=True)
        _db.notifications.create_index("base_hash")
        _db.notifications.create_index("exam_id")
        _db.notifications.create_index("academic_year")
        # 120-day auto-cleanup TTL index (supports long-lead due-date reminders)
        try:
            _db.notifications.create_index("created_at", expireAfterSeconds=120 * 86400)
        except OperationFailure:
            try:
                _db.notifications.drop_index("created_at_1")
                _db.notifications.create_index("created_at", expireAfterSeconds=120 * 86400)
            except OperationFailure as e:
                print(f"Warning: could not update notifications TTL index: {e}")
        # Unique index for Coding with Sudhir tech alerts
        _db.tech_notifications.create_index("dedup_hash", unique=True)
        # 30-day auto-cleanup TTL index
        _db.tech_notifications.create_index("created_at", expireAfterSeconds=30 * 86400)
    return _db

def generate_dedup_hash(exam_id: str, title: str, link: str, dates: dict = None) -> str:
    """
    Creates a canonical SHA-256 hash from cleaned exam_id, normalized title, core document url and key date.
    Preserves functional query parameters (e.g., ?id=123) while stripping tracking params (utm_*, fbclid, v).
    """
    clean_link = _canonicalize_link(link)
    clean_title = "".join(ch for ch in (title or "").lower() if ch.isalnum() or ch.isspace()).strip()
    key_date = (dates or {}).get("form_last_date") or ""
    raw = f"{exam_id}:{clean_title}:{clean_link}:{key_date}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

def is_duplicate(dedup_hash: str) -> bool:
    db = get_db()
    return db.notifications.find_one(
        {"$or": [{"dedup_hash": dedup_hash}, {"base_hash": dedup_hash}]}
    ) is not None

def save_notification(doc: dict) -> bool:
    db = get_db()
    doc["created_at"] = datetime.now(timezone.utc)
    try:
        db.notifications.insert_one(doc)
        return True
    except Exception as e:
        # Duplicate key error or write error
        return False

def generate_tech_dedup_hash(tool_id: str, version_tag: str, link: str = "", title: str = "") -> str:
    """
    Creates a unique hash per software version or news item so each update fires exactly once.
    """
    clean_id = tool_id.lower().strip()
    clean_version = version_tag.lower().strip()
    if link and "google.com/search" in link.lower():
        clean_link = link.strip().lower()
    else:
        clean_link = link.split("?")[0].strip().lower() if link else ""
    raw = f"tech:{clean_id}:{clean_version}:{clean_link}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

def is_tech_duplicate(dedup_hash: str, link: str = "", title: str = "") -> bool:
    db = get_db()
    # 1. Exact dedup_hash check
    if db.tech_notifications.find_one({"dedup_hash": dedup_hash}) is not None:
        return True

    # 2. Canonical Link check (prevents same URL from re-triggering with different parameters)
    if link:
        if "google.com/search" in link.lower():
            # For search queries, only check exact link match
            if db.tech_notifications.find_one({"link": link}) is not None:
                return True
        else:
            clean_link = link.split("?")[0].strip().lower()
            if clean_link:
                escaped_link = re.escape(clean_link)
                if db.tech_notifications.find_one({"link": {"$regex": f"^{escaped_link}"}}) is not None:
                    return True

    # 3. Smart Keyword & Version check against completed channel videos
    if title:
        # Extract version number (e.g. "19", "1.27.4", "1.4.5", "26.06", "0.40.18")
        ver_match = re.search(r"(\d+(\.\d+)+|\b\d{2,}\b)", title.lower())
        found_ver = ver_match.group(0) if ver_match else ""
        
        # Extract key tool keywords
        known_tools = ["postgresql", "postgres", "golang", "go", "bun", "ruby", "php", "7-zip", "7zip", 
                       "winrar", "virtualbox", "ollama", "xampp", "mysql", "node", "vscode", "dbeaver", "bruno"]
        found_tool = ""
        for kt in known_tools:
            if re.search(rf"\b{kt}\b", title.lower()):
                found_tool = kt
                break
                
        if found_tool and found_ver:
            # Check if any completed video in db has BOTH the tool keyword and this version
            match_doc = db.tech_notifications.find_one({
                "$and": [
                    {"$or": [
                        {"title": {"$regex": rf"\b{found_tool}\b", "$options": "i"}},
                        {"tool_name": {"$regex": rf"\b{found_tool}\b", "$options": "i"}}
                    ]},
                    {"$or": [
                        {"title": {"$regex": rf"\b{re.escape(found_ver)}\b", "$options": "i"}},
                        {"version_tag": {"$regex": rf"\b{re.escape(found_ver)}\b", "$options": "i"}}
                    ]}
                ]
            })
            if match_doc is not None:
                return True

        # Fallback direct regex
        clean_t = title.strip().lower()
        if db.tech_notifications.find_one({"title": {"$regex": re.escape(clean_t), "$options": "i"}}) is not None:
            return True

    # 4. CVE identifier check (e.g. CVE-2026-114938)
    if title:
        cve_match = re.search(r"cve-\d{4}-\d+", title.lower())
        if cve_match:
            cve_id = cve_match.group(0)
            if db.tech_notifications.find_one({"$or": [
                {"title": {"$regex": cve_id, "$options": "i"}},
                {"tool_name": {"$regex": cve_id, "$options": "i"}},
                {"link": {"$regex": cve_id, "$options": "i"}}
            ]}) is not None:
                return True

    return False

def save_tech_notification(doc: dict) -> bool:
    db = get_db()
    doc["created_at"] = datetime.utcnow()
    try:
        db.tech_notifications.insert_one(doc)
        return True
    except Exception as e:
        return False

def is_video_already_on_channel(title: str) -> bool:
    """
    Checks MongoDB collection 'channel_completed_videos' to see
    if @CodingWithSudhir has already produced and uploaded this topic.
    Zero hardcoding - dynamically synced from channel tracker.
    """
    try:
        db = get_db()
        clean = re.sub(r"[^a-zA-Z0-9\s]", " ", title).lower()
        words = [w for w in clean.split() if len(w) > 3]
        if not words:
            return False
            
        # 1. Exact regex match
        if db.channel_completed_videos.find_one({"title": {"$regex": re.escape(title.strip()), "$options": "i"}}):
            return True
            
        # 2. Key phrases match (e.g. 'python not recognized', 'install node.js', 'install mysql')
        # Check if first 3 key words match an existing document's keywords
        if len(words) >= 2:
            query_subset = words[:3]
            if db.channel_completed_videos.find_one({"keywords": {"$all": query_subset}}):
                return True
                
        return False
    except Exception:
        return False
