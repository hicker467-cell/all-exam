import os
import hashlib
import re
import requests
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
import email.utils
from bs4 import BeautifulSoup
from config import BROWSER_HEADERS, GITHUB_TOKEN

# Strict Freshness Window: Ignore any release older than 7 days
MAX_FRESHNESS_DAYS = 7

GITHUB_CORE_REPOS = [
    # Top Runtimes & Languages
    {"name": "Node.js", "repo": "nodejs/node", "official_download": "https://nodejs.org/en/download"},
    {"name": "Bun (Fast JS Runtime)", "repo": "oven-sh/bun", "official_download": "https://bun.sh/"},
    {"name": "Deno", "repo": "denoland/deno", "official_download": "https://deno.land/"},
    {"name": "Rust", "repo": "rust-lang/rust", "official_download": "https://www.rust-lang.org/tools/install"},
    {"name": "PHP", "repo": "php/php-src", "official_download": "https://windows.php.net/download/"},
    {"name": "Ruby for Windows", "repo": "oneclick/rubyinstaller2", "official_download": "https://rubyinstaller.org/downloads/"},

    # Top Databases & Servers
    {"name": "Redis for Windows", "repo": "tporadowski/redis", "official_download": "https://github.com/tporadowski/redis/releases"},
    {"name": "DBeaver Universal DB Tool", "repo": "dbeaver/dbeaver", "official_download": "https://dbeaver.io/download/"},

    # Top IDEs, Compilers & Dev Tools
    {"name": "VS Code", "repo": "microsoft/vscode", "official_download": "https://code.visualstudio.com/Download"},
    {"name": "Git for Windows", "repo": "git-for-windows/git", "official_download": "https://git-scm.com/download/win"},
    {"name": "Apache NetBeans", "repo": "apache/netbeans", "official_download": "https://netbeans.apache.org/front/main/download/"},
    {"name": "Dev-C++", "repo": "Embarcadero/Dev-Cpp", "official_download": "https://github.com/Embarcadero/Dev-Cpp/releases"},
    {"name": "MinGW-w64 (GCC Compiler)", "repo": "niXman/mingw-builds-binaries", "official_download": "https://winlibs.com/"},
    {"name": "Bruno (API Client)", "repo": "usebruno/bruno", "official_download": "https://www.usebruno.com/downloads"},

    # Trending Local AI & Agent Tools (Huge YouTube Search)
    {"name": "Ollama (Local AI)", "repo": "ollama/ollama", "official_download": "https://ollama.com/download"},
    {"name": "ComfyUI (Local Image/Video AI)", "repo": "comfyanonymous/ComfyUI", "official_download": "https://github.com/comfyanonymous/ComfyUI"},
    {"name": "Stable Diffusion WebUI", "repo": "AUTOMATIC1111/stable-diffusion-webui", "official_download": "https://github.com/AUTOMATIC1111/stable-diffusion-webui"},
    {"name": "Jan AI (Offline Local ChatGPT)", "repo": "janhq/jan", "official_download": "https://jan.ai/"},
    {"name": "Continue (Free AI in VS Code)", "repo": "continuedev/continue", "official_download": "https://continue.dev/"},
    {"name": "Unsloth (Local AI Fine-Tuning)", "repo": "unslothai/unsloth", "official_download": "https://github.com/unslothai/unsloth"},
    {"name": "Claude Code CLI", "repo": "anthropics/claude-code", "official_download": "https://github.com/anthropics/claude-code"},

    # Java JDKs
    {"name": "Adoptium OpenJDK 21 (Java)", "repo": "adoptium/temurin21-binaries", "official_download": "https://adoptium.net/temurin/releases/"},
    {"name": "Adoptium OpenJDK 17 (Java)", "repo": "adoptium/temurin17-binaries", "official_download": "https://adoptium.net/temurin/releases/"},

    # High-Traffic Windows Desktop Apps & Utilities (Massive YouTube Search)
    {"name": "Notepad++", "repo": "notepad-plus-plus/notepad-plus-plus", "official_download": "https://notepad-plus-plus.org/downloads/"},
    {"name": "OBS Studio", "repo": "obsproject/obs-studio", "official_download": "https://obsproject.com/download"},
    {"name": "Rufus (Bootable USB Tool)", "repo": "pbatard/rufus", "official_download": "https://rufus.ie/en/"},
    {"name": "Microsoft PowerToys", "repo": "microsoft/PowerToys", "official_download": "https://github.com/microsoft/PowerToys/releases"},
    {"name": "Audacity (Audio Editor)", "repo": "audacity/audacity", "official_download": "https://www.audacityteam.org/download/"},
    {"name": "HandBrake Video Converter", "repo": "HandBrake/HandBrake", "official_download": "https://handbrake.fr/downloads.php"},
    {"name": "ShareX Screen Capture", "repo": "ShareX/ShareX", "official_download": "https://getsharex.com/"},
    {"name": "Scrcpy (Android Screen Mirror)", "repo": "Genymobile/scrcpy", "official_download": "https://github.com/Genymobile/scrcpy/releases"},
    {"name": "Ventoy (Multiboot USB)", "repo": "ventoy/Ventoy", "official_download": "https://www.ventoy.net/en/download.html"},
    {"name": "RustDesk (Remote Desktop)", "repo": "rustdesk/rustdesk", "official_download": "https://rustdesk.com/"},
    {"name": "qBittorrent", "repo": "qbittorrent/qBittorrent", "official_download": "https://www.qbittorrent.org/download.php"},
    {"name": "Godot Game Engine", "repo": "godotengine/godot", "official_download": "https://godotengine.org/download/windows/"}
]

def format_freshness_badge(dt_utc: datetime) -> tuple[bool, str, int]:
    """
    Calculates age and formats a clear status badge.
    Returns: (is_fresh_enough, badge_string, age_in_days)
    """
    now = datetime.now(timezone.utc)
    diff = now - dt_utc
    age_in_hours = int(diff.total_seconds() // 3600)
    age_in_days = diff.days

    if age_in_days > MAX_FRESHNESS_DAYS:
        return False, f"🔴 {age_in_days} days old (OUTDATED)", age_in_days

    if age_in_days == 0:
        if age_in_hours <= 1:
            badge = "🟢 JUST NOW (< 1 hour ago) - ⚡ DAY ZERO!"
        else:
            badge = f"🟢 TODAY ({age_in_hours} hours ago) - ⚡ DAY ZERO!"
    elif age_in_days == 1:
        badge = "🟡 YESTERDAY (1 day ago) - 🔥 FRESH"
    else:
        badge = f"🟡 {age_in_days} Days Ago ({dt_utc.strftime('%d %b %Y')})"

    return True, badge, age_in_days

def check_python_official():
    """
    Directly checks python.org for the newest Python 3 release and its official date.
    """
    items = []
    url = "https://www.python.org/downloads/"
    try:
        resp = requests.get(url, headers=BROWSER_HEADERS, timeout=6)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            # Look for latest release rows
            for row in soup.find_all("span", class_="release-number")[:2]:
                parent = row.parent
                date_span = parent.find("span", class_="release-date")
                version_str = row.text.strip() # e.g. "Python 3.15.2"
                date_str = date_span.text.strip() if date_span else ""
                
                # Parse date like "Oct. 25, 2026" or "Nov. 15, 2026"
                try:
                    clean_date = date_str.replace(".", "")
                    dt = datetime.strptime(clean_date, "%b %d, %Y").replace(tzinfo=timezone.utc)
                    is_fresh, badge, days = format_freshness_badge(dt)
                    if is_fresh:
                        items.append({
                            "tool_id": f"python_{version_str.replace(' ', '_').lower()}",
                            "tool_name": version_str,
                            "version_tag": version_str,
                            "title": f"{version_str} Released",
                            "link": "https://www.python.org/downloads/",
                            "release_notes_url": "https://www.python.org/downloads/",
                            "content_snippet": f"Official Python release {version_str} on {date_str}.",
                            "update_type": "Software Version Release",
                            "release_badge": badge,
                            "age_days": days
                        })
                except Exception:
                    pass
    except Exception as e:
        print(f"Error checking Python official: {e}")
    return items

def check_nodejs_official():
    """
    Directly checks nodejs.org official releases index for the newest active LTS release.
    """
    items = []
    url = "https://nodejs.org/dist/index.json"
    try:
        resp = requests.get(url, headers=BROWSER_HEADERS, timeout=6)
        if resp.status_code == 200:
            data = resp.json()
            if isinstance(data, list):
                for release in data:
                    lts = release.get("lts")
                    if lts:
                        ver = release.get("version", "").lstrip("v")
                        date_str = release.get("date", "")
                        dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                        is_fresh, badge, age_days = format_freshness_badge(dt)
                        items.append({
                            "tool_id": f"nodejs_{ver.replace('.', '_')}",
                            "tool_name": f"Node.js {ver} (LTS {lts})",
                            "version_tag": ver,
                            "title": f"How to Download and Install Node.js on Windows 11 (v{ver} LTS)",
                            "link": f"https://nodejs.org/dist/v{ver}/node-v{ver}-x64.msi",
                            "release_notes_url": f"https://github.com/nodejs/node/releases/tag/v{ver}",
                            "content_snippet": f"Official Node.js {ver} LTS ({lts}) MSI installer with npm for Windows 11.",
                            "update_type": "Software Version Release",
                            "release_badge": badge,
                            "priority_score": 95 if age_days <= 7 else 88,
                            "age_days": age_days
                        })
                        break
    except Exception as e:
        print(f"Error checking Node.js official: {e}")
    return items

def check_mysql_official():
    """
    Directly checks MySQL official repository for the newest MySQL Community Server release tags.
    Filters out mysql-cluster tags.
    """
    items = []
    url = "https://api.github.com/repos/mysql/mysql-server/tags?per_page=15"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"token {GITHUB_TOKEN}"
    try:
        resp = requests.get(url, headers=headers, timeout=6)
        if resp.status_code == 200:
            data = resp.json()
            for entry in data:
                tag = entry.get("name", "")
                if "cluster" in tag.lower():
                    continue
                m = re.match(r"mysql-(\d+\.\d+\.\d+)", tag)
                if m:
                    version = m.group(1)
                    items.append({
                        "tool_id": f"mysql_{version.replace('.', '_')}",
                        "tool_name": f"MySQL Server {version}",
                        "version_tag": version,
                        "title": f"How to Download and Install MySQL Server {version} on Windows 11",
                        "link": "https://dev.mysql.com/downloads/installer/",
                        "release_notes_url": f"https://github.com/mysql/mysql-server/releases/tag/{tag}",
                        "content_snippet": f"Official MySQL Community Server {version} with Workbench for Windows 11.",
                        "update_type": "Software Version Release",
                        "release_badge": "🟢 LATEST OFFICIAL",
                        "priority_score": 90,
                        "age_days": 0
                    })
                    break
    except Exception as e:
        print(f"Error checking MySQL official: {e}")
    return items

def check_golang_official():
    """
    Directly checks official Google Go download API for the latest Go release.
    """
    items = []
    url = "https://go.dev/dl/?mode=json"
    try:
        resp = requests.get(url, headers=BROWSER_HEADERS, timeout=6)
        if resp.status_code == 200:
            data = resp.json()
            if data and isinstance(data, list):
                latest = data[0]
                version_str = latest.get("version", "") # e.g. "go1.27.4"
                clean_ver = version_str.replace("go", "")
                items.append({
                    "tool_id": f"golang_{clean_ver.replace('.', '_')}",
                    "tool_name": f"Go (Golang) {clean_ver}",
                    "version_tag": clean_ver,
                    "title": f"Go {clean_ver} Released (Golang for Windows 11)",
                    "link": f"https://go.dev/dl/{version_str}.windows-amd64.msi",
                    "release_notes_url": f"https://go.dev/doc/devel/release#{version_str}",
                    "content_snippet": f"Official Go {clean_ver} 64-bit MSI installer for Windows 11.",
                    "update_type": "Software Version Release",
                    "release_badge": "🟢 LATEST OFFICIAL",
                    "age_days": 0
                })
    except Exception as e:
        print(f"Error checking Go official: {e}")
    return items

def check_postgresql_official():
    """
    Directly checks official PostgreSQL versions API for the current supported release.
    """
    items = []
    url = "https://www.postgresql.org/versions.json"
    try:
        resp = requests.get(url, headers=BROWSER_HEADERS, timeout=6)
        if resp.status_code == 200:
            data = resp.json()
            if data and isinstance(data, list):
                # find current major supported release
                current = next((d for d in data if d.get("current") and d.get("supported")), None)
                if not current:
                    current = data[-1]
                major = current.get("major", "19")
                minor = current.get("latestMinor", "0")
                full_ver = f"{major}.{minor}" if minor != "0" else major
                rel_date_str = current.get("relDate", "") # e.g. "2026-11-19"
                
                age_days = 0
                badge = "🟢 LATEST OFFICIAL"
                if rel_date_str:
                    try:
                        dt = datetime.strptime(rel_date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                        is_fresh, badge, age_days = format_freshness_badge(dt)
                    except Exception:
                        pass
                
                items.append({
                    "tool_id": f"postgresql_{full_ver.replace('.', '_')}",
                    "tool_name": f"PostgreSQL {full_ver}",
                    "version_tag": full_ver,
                    "title": f"PostgreSQL {full_ver} Released for Windows 11",
                    "link": "https://www.postgresql.org/download/windows/",
                    "release_notes_url": f"https://www.postgresql.org/docs/release/{full_ver}/",
                    "content_snippet": f"Official PostgreSQL {full_ver} with pgAdmin 4 for Windows 11.",
                    "update_type": "Software Version Release",
                    "release_badge": badge,
                    "age_days": age_days
                })
    except Exception as e:
        print(f"Error checking PostgreSQL official: {e}")
    return items

def check_github_releases():
    """
    Checks GitHub for the latest releases and filters by published date.
    """
    items = []
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"token {GITHUB_TOKEN}"
    
    for tool in GITHUB_CORE_REPOS:
        repo = tool["repo"]
        name = tool["name"]
        url = f"https://api.github.com/repos/{repo}/releases/latest"
        try:
            resp = requests.get(url, headers=headers, timeout=4)
            if resp.status_code == 200:
                data = resp.json()
                tag = data.get("tag_name", "")
                pub_date_str = data.get("published_at", "")
                
                if not pub_date_str:
                    continue
                    
                dt = datetime.fromisoformat(pub_date_str.replace("Z", "+00:00"))
                is_fresh, badge, days = format_freshness_badge(dt)
                
                # Strict Filter: Ignore if older than 7 days
                if not is_fresh:
                    print(f"⏩ Skipping {name} {tag} - too old ({days} days old)")
                    continue
                
                body = data.get("body", "") or ""
                html_url = data.get("html_url", "")
                
                items.append({
                    "tool_id": f"gh_{repo.replace('/', '_')}",
                    "tool_name": name,
                    "version_tag": tag,
                    "title": f"{name} {tag} Released",
                    "link": tool["official_download"],
                    "release_notes_url": html_url,
                    "content_snippet": body[:1500],
                    "update_type": "Software Version Release",
                    "release_badge": badge,
                    "age_days": days
                })
        except Exception as e:
            print(f"Error checking GitHub release for {name}: {e}")
            
    return items

def check_trending_tech_news():
    """
    Fetches trending tech, AI launches, and critical developer security bugs.
    Ensures articles are strictly from the current year and within the last 7 days.
    """
    items = []
    keywords = [
        "ai", "llm", "deepseek", "claude", "chatgpt", "openai", "model",
        "python", "windows 11", "vscode", "release", "released", "launch",
        "open source", "free tool", "editor", "terminal", "database", "ollama",
        "vulnerability", "cve-", "exploit", "zero-day", "0-day", "critical bug",
        "rce", "remote code execution", "security patch", "php bug"
    ]
    
    rss_urls = [
        "https://hnrss.org/newest?q=released+OR+launch",
        "https://hnrss.org/frontpage?points=100",
        "https://hnrss.org/newest?q=vulnerability+OR+exploit+OR+CVE"
    ]
    
    for rss_url in rss_urls:
        try:
            resp = requests.get(rss_url, headers=BROWSER_HEADERS, timeout=6)
            if resp.status_code != 200:
                continue
                
            root = ET.fromstring(resp.content)
            for item in root.findall(".//item")[:10]:
                title = item.find("title").text or ""
                link = item.find("link").text or ""
                pub_date = item.find("pubDate")
                pub_str = pub_date.text if pub_date is not None else ""
                
                # Check pub date freshness
                if pub_str:
                    try:
                        dt = email.utils.parsedate_to_datetime(pub_str)
                        if dt.tzinfo is None:
                            dt = dt.replace(tzinfo=timezone.utc)
                        is_fresh, badge, days = format_freshness_badge(dt)
                        if not is_fresh:
                            continue
                    except Exception:
                        badge = "🟡 RECENT"
                        days = 0
                else:
                    badge = "🟡 RECENT"
                    days = 0
                
                title_lower = title.lower()
                if any(kw in title_lower for kw in keywords):
                    # Deterministic ID using SHA-256 (Never use Python's random hash())
                    clean_link = link.split("?")[0].strip().lower()
                    clean_title = "".join(ch for ch in title_lower if ch.isalnum()).strip()
                    news_id = hashlib.sha256(f"{clean_link}:{clean_title}".encode("utf-8")).hexdigest()[:16]
                    
                    items.append({
                        "tool_id": f"news_{news_id}",
                        "tool_name": title,
                        "version_tag": "Trending",
                        "title": title,
                        "link": link,
                        "release_notes_url": link,
                        "content_snippet": "",
                        "update_type": "Critical Bug / Security Patch" if any(w in title_lower for w in ["vulnerability", "cve", "exploit", "bug", "rce"]) else "Trending AI / Tech News",
                        "release_badge": badge,
                        "age_days": days
                    })
        except Exception as e:
            print(f"Error fetching tech RSS from {rss_url}: {e}")
            
    return items

def check_windows_popular_apps():
    """
    Directly checks newest official releases for high-traffic Windows desktop applications
    such as Typing Master, VirtualBox, 7-Zip, WinRAR, and XAMPP.
    """
    items = []
    
    # 1. Typing Master
    try:
        r = requests.get("https://www.typingmaster.com/", headers=BROWSER_HEADERS, timeout=6)
        if r.status_code == 200:
            m = re.search(r"TypingMaster\s*(\d+(\.\d+)*)", r.text, re.I)
            v = m.group(1) if m else "12"
            items.append({
                "tool_id": f"typingmaster_{v.replace('.', '_')}",
                "tool_name": f"Typing Master {v}",
                "version_tag": v,
                "title": f"Typing Master {v} Released for Windows 11",
                "link": "https://www.typingmaster.com/typing-tutor/free-download.html",
                "release_notes_url": "https://www.typingmaster.com/",
                "content_snippet": f"Official Typing Master {v} free download for Windows 11 / 10.",
                "update_type": "Software Version Release",
                "release_badge": "🟢 LATEST OFFICIAL",
                "age_days": 0
            })
    except Exception as e:
        print(f"Error checking Typing Master: {e}")

    # 2. VirtualBox
    try:
        r = requests.get("https://download.virtualbox.org/virtualbox/LATEST.TXT", headers=BROWSER_HEADERS, timeout=6)
        if r.status_code == 200:
            v = r.text.strip()
            items.append({
                "tool_id": f"virtualbox_{v.replace('.', '_')}",
                "tool_name": f"Oracle VirtualBox {v}",
                "version_tag": v,
                "title": f"VirtualBox {v} Released for Windows 11",
                "link": "https://www.virtualbox.org/wiki/Downloads",
                "release_notes_url": "https://www.virtualbox.org/",
                "content_snippet": f"Official Oracle VirtualBox {v} release for Windows hosts.",
                "update_type": "Software Version Release",
                "release_badge": "🟢 LATEST OFFICIAL",
                "age_days": 0
            })
    except Exception as e:
        print(f"Error checking VirtualBox: {e}")

    # 3. 7-Zip
    try:
        r = requests.get("https://www.7-zip.org/", headers=BROWSER_HEADERS, timeout=6)
        if r.status_code == 200:
            m = re.search(r"Download 7-Zip (\d+\.\d+)", r.text)
            v = m.group(1) if m else "26.06"
            items.append({
                "tool_id": f"7zip_{v.replace('.', '_')}",
                "tool_name": f"7-Zip {v}",
                "version_tag": v,
                "title": f"7-Zip {v} Released for Windows 11",
                "link": "https://www.7-zip.org/",
                "release_notes_url": "https://www.7-zip.org/",
                "content_snippet": f"Official 7-Zip {v} 64-bit installer for Windows 11.",
                "update_type": "Software Version Release",
                "release_badge": "🟢 LATEST OFFICIAL",
                "age_days": 0
            })
    except Exception as e:
        print(f"Error checking 7-Zip: {e}")

    # 4. WinRAR
    try:
        r = requests.get("https://www.rarlab.com/download.htm", headers=BROWSER_HEADERS, timeout=6)
        if r.status_code == 200:
            m_exe = re.search(r"winrar-x64-(\d)(\d{2})\.exe", r.text, re.I)
            m_txt = re.search(r"WinRAR\s*(\d+\.\d+)", r.text, re.I)
            v = f"{m_exe.group(1)}.{m_exe.group(2)}" if m_exe else (m_txt.group(1) if m_txt else None)
            if v:
                items.append({
                    "tool_id": f"winrar_{v.replace('.', '_')}",
                    "tool_name": f"WinRAR {v}",
                    "version_tag": v,
                    "title": f"WinRAR {v} Released for Windows 11 (64-bit)",
                    "link": "https://www.rarlab.com/download.htm",
                    "release_notes_url": "https://www.rarlab.com/",
                    "content_snippet": f"Official WinRAR {v} 64-bit final version for Windows 11.",
                    "update_type": "Software Version Release",
                    "release_badge": "🟢 LATEST OFFICIAL",
                    "age_days": 0
                })
    except Exception as e:
        print(f"Error checking WinRAR: {e}")

    # 5. XAMPP
    try:
        r = requests.get("https://www.apachefriends.org/download.html", headers=BROWSER_HEADERS, timeout=6)
        if r.status_code == 200:
            vers = re.findall(r"xampp-windows-x64-(\d+\.\d+\.\d+)", r.text)
            if vers:
                v = sorted(set(vers), key=lambda s: [int(p) for p in s.split(".")])[-1]
                items.append({
                    "tool_id": f"xampp_{v.replace('.', '_')}",
                    "tool_name": f"XAMPP {v}",
                    "version_tag": v,
                    "title": f"XAMPP {v} Released (Apache + MySQL + PHP for Windows)",
                    "link": "https://www.apachefriends.org/download.html",
                    "release_notes_url": "https://www.apachefriends.org/",
                    "content_snippet": f"Official XAMPP {v} installer package for Windows 11.",
                    "update_type": "Software Version Release",
                    "release_badge": "🟢 LATEST OFFICIAL",
                    "age_days": 0
                })
    except Exception as e:
        print(f"Error checking XAMPP: {e}")

    return items

def check_official_non_github_tools():
    """
    Checks official release endpoints for tools that do not publish standard GitHub Releases:
    Eclipse IDE, Flutter SDK, Apache Tomcat, Blender 3D, PuTTY, and Wireshark.
    """
    items = []

    # 1. Eclipse IDE (Official Packages page: e.g., "Eclipse IDE 2026-09 R Packages" -> "2026-12 R")
    try:
        r = requests.get("https://www.eclipse.org/downloads/packages/", headers=BROWSER_HEADERS, timeout=8)
        if r.status_code == 200:
            m = re.search(r"Eclipse IDE\s+(\d{4}-\d{2}\s+R)", r.text)
            if m:
                v = m.group(1).strip()
                slug = re.sub(r"[^a-z0-9]+", "_", v.lower()).strip("_")
                items.append({
                    "tool_id": f"eclipse_{slug}",
                    "tool_name": f"Eclipse IDE {v}",
                    "version_tag": v,
                    "title": f"Eclipse IDE {v} Released for Windows 11",
                    "link": "https://www.eclipse.org/downloads/packages/",
                    "release_notes_url": "https://www.eclipse.org/downloads/packages/",
                    "content_snippet": f"Official Eclipse IDE {v} release for Java, C/C++, and Web developers on Windows 11.",
                    "update_type": "Software Version Release",
                    "release_badge": "🟢 LATEST OFFICIAL",
                    "priority_score": 96,
                    "age_days": 0
                })
    except Exception as e:
        print(f"Error checking Eclipse IDE official: {e}")

    # 2. Flutter SDK (Official Google Storage JSON)
    try:
        r = requests.get("https://storage.googleapis.com/flutter_infra_release/releases/releases_windows.json", headers=BROWSER_HEADERS, timeout=8)
        if r.status_code == 200:
            data = r.json()
            stable_hash = data.get("current_release", {}).get("stable")
            rel = next((x for x in data.get("releases", []) if x.get("hash") == stable_hash), None)
            if rel:
                v = rel.get("version", "").lstrip("v")
                pub_str = rel.get("release_date", "")
                age_days = 0
                badge = "🟢 LATEST OFFICIAL"
                is_fresh = True
                if pub_str:
                    dt = datetime.fromisoformat(pub_str.replace("Z", "+00:00"))
                    is_fresh, badge, age_days = format_freshness_badge(dt)
                if is_fresh or age_days <= 30:
                    items.append({
                        "tool_id": f"flutter_{v.replace('.', '_')}",
                        "tool_name": f"Flutter SDK {v}",
                        "version_tag": v,
                        "title": f"Flutter {v} Stable Released for Windows 11",
                        "link": "https://docs.flutter.dev/get-started/install/windows",
                        "release_notes_url": "https://docs.flutter.dev/release/release-notes",
                        "content_snippet": f"Official Flutter {v} stable SDK release for Windows 11.",
                        "update_type": "Software Version Release",
                        "release_badge": badge,
                        "age_days": age_days
                    })
    except Exception as e:
        print(f"Error checking Flutter official: {e}")

    # 3. Apache Tomcat
    try:
        r = requests.get("https://tomcat.apache.org/", headers=BROWSER_HEADERS, timeout=8)
        if r.status_code == 200:
            vers = re.findall(r"Tomcat\s+(1[01]\.\d+\.\d+)", r.text)
            if vers:
                v = sorted(set(vers), key=lambda s: [int(p) for p in s.split(".")])[-1]
                items.append({
                    "tool_id": f"tomcat_{v.replace('.', '_')}",
                    "tool_name": f"Apache Tomcat {v}",
                    "version_tag": v,
                    "title": f"Apache Tomcat {v} Released for Windows 11",
                    "link": "https://tomcat.apache.org/",
                    "release_notes_url": "https://tomcat.apache.org/",
                    "content_snippet": f"Official Apache Tomcat {v} Java Servlet server release.",
                    "update_type": "Software Version Release",
                    "release_badge": "🟢 LATEST OFFICIAL",
                    "age_days": 0
                })
    except Exception as e:
        print(f"Error checking Apache Tomcat official: {e}")

    # 4. Blender 3D
    try:
        r = requests.get("https://download.blender.org/release/", headers=BROWSER_HEADERS, timeout=8)
        if r.status_code == 200:
            vers = re.findall(r"Blender(\d+\.\d+)/", r.text)
            if vers:
                v = sorted(set(vers), key=lambda s: [int(p) for p in s.split(".")])[-1]
                items.append({
                    "tool_id": f"blender_{v.replace('.', '_')}",
                    "tool_name": f"Blender {v}",
                    "version_tag": v,
                    "title": f"Blender {v} Released for Windows 11",
                    "link": "https://www.blender.org/download/",
                    "release_notes_url": f"https://download.blender.org/release/Blender{v}/",
                    "content_snippet": f"Official Blender {v} 3D creation suite release for Windows 11.",
                    "update_type": "Software Version Release",
                    "release_badge": "🟢 LATEST OFFICIAL",
                    "age_days": 0
                })
    except Exception as e:
        print(f"Error checking Blender official: {e}")

    # 5. PuTTY SSH Client
    try:
        r = requests.get("https://www.chiark.greenend.org.uk/~sgtatham/putty/latest.html", headers=BROWSER_HEADERS, timeout=8)
        if r.status_code == 200:
            m = re.search(r"latest release\s*\((\d+\.\d+)\)", r.text, re.I)
            if m:
                v = m.group(1)
                items.append({
                    "tool_id": f"putty_{v.replace('.', '_')}",
                    "tool_name": f"PuTTY {v}",
                    "version_tag": v,
                    "title": f"PuTTY {v} Released for Windows 11",
                    "link": "https://www.chiark.greenend.org.uk/~sgtatham/putty/latest.html",
                    "release_notes_url": "https://www.chiark.greenend.org.uk/~sgtatham/putty/changes.html",
                    "content_snippet": f"Official PuTTY {v} SSH and Telnet client for Windows 11.",
                    "update_type": "Software Version Release",
                    "release_badge": "🟢 LATEST OFFICIAL",
                    "age_days": 0
                })
    except Exception as e:
        print(f"Error checking PuTTY official: {e}")

    # 6. Wireshark
    try:
        r = requests.get("https://www.wireshark.org/update/0/Wireshark/0.0.0/Windows/x86-64/en-US/stable.xml", headers=BROWSER_HEADERS, timeout=8)
        if r.status_code == 200:
            vers = re.findall(r'version="(\d+\.\d+\.\d+)"', r.text)
            if vers:
                v = sorted(set(vers), key=lambda s: [int(p) for p in s.split(".")])[-1]
                items.append({
                    "tool_id": f"wireshark_{v.replace('.', '_')}",
                    "tool_name": f"Wireshark {v}",
                    "version_tag": v,
                    "title": f"Wireshark {v} Released for Windows 11",
                    "link": "https://www.wireshark.org/download.html",
                    "release_notes_url": f"https://www.wireshark.org/docs/relnotes/wireshark-{v}.html",
                    "content_snippet": f"Official Wireshark {v} network protocol analyzer for Windows 11.",
                    "update_type": "Software Version Release",
                    "release_badge": "🟢 LATEST OFFICIAL",
                    "age_days": 0
                })
    except Exception as e:
        print(f"Error checking Wireshark official: {e}")

    return items

def check_high_demand_dev_tools():
    """
    Checks official release endpoints for high-demand version-wise developer tools:
    Android Studio, PyCharm, IntelliJ IDEA, Docker Desktop, SSMS, Oracle JDK,
    Oracle SQL Developer, Code::Blocks, R, RStudio, Postman, MongoDB, and WAMP Server.
    """
    items = []

    def add_item(tool_id, tool_name, ver, title, link, rel_url, snippet, badge="🟢 LATEST OFFICIAL", age_days=0, score=95):
        items.append({
            "tool_id": tool_id,
            "tool_name": tool_name,
            "version_tag": ver,
            "title": title,
            "link": link,
            "release_notes_url": rel_url,
            "content_snippet": snippet,
            "update_type": "Software Version Release",
            "release_badge": badge,
            "priority_score": score,
            "age_days": age_days,
        })

    # 1. Android Studio
    try:
        r = requests.get("https://dl.google.com/android/studio/patches/updates.xml", headers=BROWSER_HEADERS, timeout=8)
        if r.status_code == 200:
            vers = re.findall(r"(202\d\.\d+\.\d+)", r.text)
            if vers:
                v = sorted(set(vers), key=lambda s: [int(p) for p in s.split(".")])[-1]
                add_item(
                    f"android_studio_{v.replace('.', '_')}",
                    f"Android Studio {v}",
                    v,
                    f"Android Studio {v} Released for Windows 11",
                    "https://developer.android.com/studio",
                    "https://developer.android.com/studio/releases",
                    f"Official Android Studio {v} IDE release for Windows 11.",
                    score=96,
                )
    except Exception as e:
        print(f"Error checking Android Studio: {e}")

    # 2 & 3. PyCharm (PCP) and IntelliJ IDEA (IIU) via JetBrains API
    for code, name, slug, dl_url in [
        ("PCP", "PyCharm", "pycharm", "https://www.jetbrains.com/pycharm/download/"),
        ("IIU", "IntelliJ IDEA", "intellij", "https://www.jetbrains.com/idea/download/"),
    ]:
        try:
            r = requests.get(
                f"https://data.services.jetbrains.com/products/releases?code={code}&latest=true&type=release",
                headers=BROWSER_HEADERS,
                timeout=8,
            )
            if r.status_code == 200:
                rel = r.json().get(code, [{}])[0]
                v = rel.get("version", "")
                date_str = rel.get("date", "")
                if v:
                    age_days = 0
                    badge = "🟢 LATEST OFFICIAL"
                    if date_str:
                        dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                        _, badge, age_days = format_freshness_badge(dt)
                    add_item(
                        f"{slug}_{v.replace('.', '_')}",
                        f"{name} {v}",
                        v,
                        f"{name} {v} Released for Windows 11",
                        dl_url,
                        dl_url,
                        f"Official JetBrains {name} {v} release for Windows 11.",
                        badge=badge,
                        age_days=age_days,
                        score=95 if age_days <= 7 else 88,
                    )
        except Exception as e:
            print(f"Error checking {name}: {e}")

    # 4. Docker Desktop
    try:
        r = requests.get("https://docs.docker.com/desktop/release-notes/", headers=BROWSER_HEADERS, timeout=8)
        if r.status_code == 200:
            vers = re.findall(r"\b(4\.\d{1,3}\.\d+)\b", r.text)
            if vers:
                v = sorted(set(vers), key=lambda s: [int(p) for p in s.split(".")])[-1]
                add_item(
                    f"docker_desktop_{v.replace('.', '_')}",
                    f"Docker Desktop {v}",
                    v,
                    f"Docker Desktop {v} Released for Windows 11",
                    "https://www.docker.com/products/docker-desktop/",
                    "https://docs.docker.com/desktop/release-notes/",
                    f"Official Docker Desktop {v} release for Windows 11.",
                )
    except Exception as e:
        print(f"Error checking Docker Desktop: {e}")

    # 5. SSMS (SQL Server Management Studio)
    try:
        r = requests.get("https://learn.microsoft.com/en-us/sql/ssms/release-notes-ssms", headers=BROWSER_HEADERS, timeout=8)
        if r.status_code == 200:
            vers = re.findall(r"SSMS\s+(2[0-9]\.\d+(?:\.\d+)?)", r.text)
            if vers:
                v = sorted(set(vers), key=lambda s: [int(p) for p in s.split(".")])[-1]
                add_item(
                    f"ssms_{v.replace('.', '_')}",
                    f"SSMS {v}",
                    v,
                    f"SQL Server Management Studio (SSMS) {v} Released for Windows 11",
                    "https://learn.microsoft.com/en-us/sql/ssms/download-sql-server-management-studio-ssms",
                    "https://learn.microsoft.com/en-us/sql/ssms/release-notes-ssms",
                    f"Official Microsoft SQL Server Management Studio {v} release.",
                )
    except Exception as e:
        print(f"Error checking SSMS: {e}")

    # 6. Oracle JDK
    try:
        r = requests.get("https://www.oracle.com/java/technologies/downloads/", headers=BROWSER_HEADERS, timeout=8)
        if r.status_code == 200:
            vers = re.findall(r"Java\s+(2[1-9]|3[0-9])\b", r.text)
            if vers:
                v = sorted(set(vers), key=int)[-1]
                add_item(
                    f"oracle_jdk_{v}",
                    f"Oracle JDK {v}",
                    v,
                    f"Oracle Java JDK {v} Released for Windows 11",
                    "https://www.oracle.com/java/technologies/downloads/",
                    "https://www.oracle.com/java/technologies/downloads/",
                    f"Official Oracle Java SE Development Kit (JDK {v}) for Windows 11.",
                )
    except Exception as e:
        print(f"Error checking Oracle JDK: {e}")

    # 7. Oracle SQL Developer
    try:
        r = requests.get("https://www.oracle.com/database/sqldeveloper/technologies/download/", headers=BROWSER_HEADERS, timeout=8)
        if r.status_code == 200:
            vers = re.findall(r"\b(2[4-9]\.\d+\.\d+)\b", r.text)
            if vers:
                v = sorted(set(vers), key=lambda s: [int(p) for p in s.split(".")])[-1]
                add_item(
                    f"oracle_sqldev_{v.replace('.', '_')}",
                    f"Oracle SQL Developer {v}",
                    v,
                    f"Oracle SQL Developer {v} Released for Windows 11",
                    "https://www.oracle.com/database/sqldeveloper/technologies/download/",
                    "https://www.oracle.com/database/sqldeveloper/technologies/download/",
                    f"Official Oracle SQL Developer {v} release for Windows 11.",
                )
    except Exception as e:
        print(f"Error checking Oracle SQL Developer: {e}")

    # 8. Code::Blocks
    try:
        r = requests.get("https://www.codeblocks.org/downloads/binaries/", headers=BROWSER_HEADERS, timeout=8)
        if r.status_code == 200:
            vers = re.findall(r"codeblocks-(\d+\.\d+)", r.text)
            if vers:
                v = sorted(set(vers), key=lambda s: [int(p) for p in s.split(".")])[-1]
                add_item(
                    f"codeblocks_{v.replace('.', '_')}",
                    f"Code::Blocks {v}",
                    v,
                    f"Code::Blocks {v} (with MinGW) Released for Windows 11",
                    "https://www.codeblocks.org/downloads/binaries/",
                    "https://www.codeblocks.org/downloads/binaries/",
                    f"Official Code::Blocks {v} C/C++ IDE release for Windows 11.",
                )
    except Exception as e:
        print(f"Error checking Code::Blocks: {e}")

    # 9. R Programming
    try:
        r = requests.get("https://cran.r-project.org/bin/windows/base/", headers=BROWSER_HEADERS, timeout=8)
        if r.status_code == 200:
            vers = re.findall(r"R-(\d+\.\d+\.\d+)-win\.exe", r.text)
            if vers:
                v = vers[0]
                add_item(
                    f"r_lang_{v.replace('.', '_')}",
                    f"R {v}",
                    v,
                    f"R Programming {v} Released for Windows 11",
                    "https://cran.r-project.org/bin/windows/base/",
                    "https://cran.r-project.org/bin/windows/base/",
                    f"Official R {v} statistical computing installer for Windows 11.",
                )
    except Exception as e:
        print(f"Error checking R: {e}")

    # 10. RStudio
    try:
        r = requests.get("https://github.com/rstudio/rstudio/tags", headers=BROWSER_HEADERS, timeout=8)
        if r.status_code == 200:
            vers = re.findall(r"/releases/tag/v(202\d\.\d+\.\d+)", r.text)
            if vers:
                v = sorted(set(vers), key=lambda s: [int(p) for p in s.split(".")])[-1]
                add_item(
                    f"rstudio_{v.replace('.', '_')}",
                    f"RStudio {v}",
                    v,
                    f"RStudio Desktop {v} Released for Windows 11",
                    "https://posit.co/download/rstudio-desktop/",
                    f"https://github.com/rstudio/rstudio/releases/tag/v{v}",
                    f"Official Posit RStudio Desktop {v} release for Windows 11.",
                )
    except Exception as e:
        print(f"Error checking RStudio: {e}")

    # 11. Postman
    try:
        r = requests.get("https://dl.pstmn.io/changelog?platform=win64", headers=BROWSER_HEADERS, timeout=8)
        if r.status_code == 200:
            ch = r.json().get("changelog", [{}])[0]
            v = ch.get("name", "")
            pub_str = ch.get("createdAt", "")
            if v:
                age_days = 0
                badge = "🟢 LATEST OFFICIAL"
                if pub_str:
                    dt = datetime.fromisoformat(pub_str.replace("Z", "+00:00"))
                    _, badge, age_days = format_freshness_badge(dt)
                add_item(
                    f"postman_{v.replace('.', '_')}",
                    f"Postman {v}",
                    v,
                    f"Postman {v} Released for Windows 11",
                    "https://www.postman.com/downloads/",
                    "https://www.postman.com/downloads/",
                    f"Official Postman {v} API client release for Windows 11.",
                    badge=badge,
                    age_days=age_days,
                    score=96 if age_days <= 2 else 88,
                )
    except Exception as e:
        print(f"Error checking Postman: {e}")

    # 12. MongoDB Community Server
    try:
        r = requests.get("https://github.com/mongodb/mongo/tags", headers=BROWSER_HEADERS, timeout=8)
        if r.status_code == 200:
            vers = re.findall(r"/releases/tag/r(\d+\.\d+\.\d+)\b", r.text)
            if vers:
                v = sorted(set(vers), key=lambda s: [int(p) for p in s.split(".")])[-1]
                add_item(
                    f"mongodb_{v.replace('.', '_')}",
                    f"MongoDB {v}",
                    v,
                    f"MongoDB Community Server {v} Released for Windows 11",
                    "https://www.mongodb.com/try/download/community",
                    f"https://github.com/mongodb/mongo/releases/tag/r{v}",
                    f"Official MongoDB Community Server {v} release for Windows 11.",
                )
    except Exception as e:
        print(f"Error checking MongoDB: {e}")

    # 13. WAMP Server
    try:
        r = requests.get("https://wampserver.aviatechno.net/", headers=BROWSER_HEADERS, timeout=8)
        if r.status_code == 200:
            vers = re.findall(r"wampserver(\d+\.\d+\.\d+)_x64\.exe", r.text, re.I)
            if vers:
                v = sorted(set(vers), key=lambda s: [int(p) for p in s.split(".")])[-1]
                add_item(
                    f"wamp_{v.replace('.', '_')}",
                    f"WAMP Server {v}",
                    v,
                    f"WampServer {v} Released for Windows 11",
                    "https://wampserver.aviatechno.net/",
                    "https://wampserver.aviatechno.net/",
                    f"Official WampServer {v} 64-bit (Apache + MySQL + PHP) for Windows 11.",
                )
    except Exception as e:
        print(f"Error checking WAMP Server: {e}")

    # 14. Anaconda Distribution (AI/ML & Data Science)
    try:
        r = requests.get("https://repo.anaconda.com/archive/", headers=BROWSER_HEADERS, timeout=8)
        if r.status_code == 200:
            vers = re.findall(r"Anaconda3-(\d{4}\.\d{2}-\d+)-Windows-x86_64\.exe", r.text)
            if vers:
                v = sorted(set(vers))[-1]
                add_item(
                    f"anaconda_{v.replace('.', '_').replace('-', '_')}",
                    f"Anaconda {v}",
                    v,
                    f"Anaconda Distribution {v} (Python + Jupyter + Conda) Released for Windows 11",
                    "https://www.anaconda.com/download",
                    "https://repo.anaconda.com/archive/",
                    f"Official Anaconda Distribution {v} Windows 64-bit installer for AI/ML and Data Science.",
                    score=95,
                )
    except Exception as e:
        print(f"Error checking Anaconda: {e}")

    # 15. LM Studio (Local AI / Offline LLM GUI)
    try:
        r = requests.get("https://lmstudio.ai/download", headers=BROWSER_HEADERS, timeout=8)
        if r.status_code == 200:
            vers = re.findall(r"\b(0\.\d+\.\d+)\b", r.text)
            if vers:
                v = sorted(set(vers), key=lambda s: [int(p) for p in s.split(".")])[-1]
                add_item(
                    f"lmstudio_{v.replace('.', '_')}",
                    f"LM Studio {v}",
                    v,
                    f"LM Studio {v} Released for Windows 11 (Run Local AI Offline)",
                    "https://lmstudio.ai/",
                    "https://lmstudio.ai/download",
                    f"Official LM Studio {v} release for running local LLMs offline on Windows 11.",
                    score=94,
                )
    except Exception as e:
        print(f"Error checking LM Studio: {e}")

    # 16. JupyterLab Desktop (AI/ML Notebook IDE)
    try:
        r = requests.get("https://api.github.com/repos/jupyterlab/jupyterlab-desktop/releases/latest", headers=BROWSER_HEADERS, timeout=8)
        if r.status_code == 200:
            data = r.json()
            v = data.get("tag_name", "").lstrip("v")
            if v:
                add_item(
                    f"jupyterlab_{v.replace('.', '_')}",
                    f"JupyterLab Desktop {v}",
                    v,
                    f"JupyterLab Desktop {v} Released for Windows 11",
                    "https://github.com/jupyterlab/jupyterlab-desktop/releases",
                    data.get("html_url", "https://github.com/jupyterlab/jupyterlab-desktop/releases"),
                    f"Official JupyterLab Desktop {v} IDE release for Python, AI, and Data Science.",
                    score=93,
                )
    except Exception as e:
        print(f"Error checking JupyterLab Desktop: {e}")

    return items

def check_upcoming_release_calendar():
    """
    Checks known official release calendars (Eclipse SimRel, Python PEP 790, OpenJDK)
    and fires a Day-0 / 1-day-before alert so major version-wise drops are never missed.
    """
    items = []
    today = datetime.now(timezone.utc).date()
    scheduled_releases = [
        ("python_3_15_3_cal", "Python 3.15.3", "3.15.3", "2026-12-08", "https://www.python.org/downloads/", "Official PEP 790 scheduled Python 3.15.3 bugfix release."),
        ("eclipse_2026_12_cal", "Eclipse IDE 2026-12", "2026-12", "2026-12-09", "https://www.eclipse.org/downloads/", "Official Eclipse SimRel 2026-12 (4.42) Simultaneous Release."),
        ("java_jdk_28_cal", "Java JDK 28", "28", "2027-03-09", "https://jdk.java.net/", "Official OpenJDK / Oracle JDK 28 General Availability release."),
        ("eclipse_2027_03_cal", "Eclipse IDE 2027-03", "2027-03", "2027-03-10", "https://www.eclipse.org/downloads/", "Official Eclipse SimRel 2027-03 Simultaneous Release."),
    ]
    for tid, name, ver, date_str, dl_url, desc in scheduled_releases:
        rel_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        days_left = (rel_date - today).days
        if days_left in (0, 1):
            badge = "🚨 DAY-0 RELEASE TODAY!" if days_left == 0 else "⏰ RELEASING TOMORROW (PREPARE!)"
            items.append({
                "tool_id": f"{tid}_d{days_left}",
                "tool_name": name,
                "version_tag": ver,
                "title": f"{name} ({badge}) - {date_str}",
                "link": dl_url,
                "release_notes_url": dl_url,
                "content_snippet": desc,
                "update_type": "Software Version Release",
                "release_badge": badge,
                "priority_score": 99,
                "age_days": 0,
            })
    return items

def scrape_all_tech():
    """
    Master function combining scheduled Day-0 calendar alerts, Python, Go, PostgreSQL, MySQL,
    popular desktop apps, official non-GitHub tools, high-demand version-wise dev tools,
    GitHub releases (35+ tools), trending AI / security bugs, and Live Google Search Error Queries.
    """
    from scrapers.error_hunter import hunt_google_search_errors
    
    calendar_items = check_upcoming_release_calendar()
    python_items = check_python_official()
    nodejs_items = check_nodejs_official()
    golang_items = check_golang_official()
    postgres_items = check_postgresql_official()
    mysql_items = check_mysql_official()
    desktop_apps = check_windows_popular_apps()
    official_tools = check_official_non_github_tools()
    dev_tools = check_high_demand_dev_tools()
    releases = check_github_releases()
    news = check_trending_tech_news()
    google_errors = hunt_google_search_errors()
    return calendar_items + nodejs_items + python_items + golang_items + postgres_items + mysql_items + desktop_apps + official_tools + dev_tools + releases + news + google_errors
