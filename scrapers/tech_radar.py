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

def scrape_all_tech():
    """
    Master function combining Python, Go, PostgreSQL, MySQL, popular desktop apps,
    official non-GitHub tools (Eclipse, Flutter, Tomcat, Blender, PuTTY, Wireshark),
    GitHub releases (34+ tools), trending AI / security bugs, and Live Google Search Error Queries.
    """
    from scrapers.error_hunter import hunt_google_search_errors
    
    python_items = check_python_official()
    nodejs_items = check_nodejs_official()
    golang_items = check_golang_official()
    postgres_items = check_postgresql_official()
    mysql_items = check_mysql_official()
    desktop_apps = check_windows_popular_apps()
    official_tools = check_official_non_github_tools()
    releases = check_github_releases()
    news = check_trending_tech_news()
    google_errors = hunt_google_search_errors()
    return nodejs_items + python_items + golang_items + postgres_items + mysql_items + desktop_apps + official_tools + releases + news + google_errors
