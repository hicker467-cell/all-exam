import requests
import json
import re

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

CORE_TOOLS = [
    "psql", "mysql", "docker", "wsl", "python", "pip", "node", "npm", 
    "git", "java", "javac", "code", "cargo", "bun", "xampp"
]

ERROR_TEMPLATES = [
    "{tool} is not recognized",
    "fix {tool} error windows 11",
    "{tool} failed to start windows 11"
]

def hunt_google_search_errors():
    """
    Directly queries Google Live Suggest API to find real developer search queries
    for errors that people are actively typing into Google and YouTube right now.
    """
    candidates = []
    
    for tool in CORE_TOOLS:
        for tmpl in ERROR_TEMPLATES[:1]: # Check 'is not recognized'
            query = tmpl.format(tool=tool)
            url = f"http://suggestqueries.google.com/complete/search?client=firefox&q={query}"
            try:
                r = requests.get(url, headers=HEADERS, timeout=4)
                if r.status_code == 200:
                    data = r.json()
                    suggestions = data[1] if len(data) > 1 else []
                    for s in suggestions[:2]:
                        s_clean = s.strip()
                        if len(s_clean) > 8:
                            candidates.append({
                                "tool_id": f"err_{tool}",
                                "tool_name": f"{tool.upper()} Error Fix",
                                "version_tag": "Windows 11 Fix",
                                "title": f"Fix '{s_clean}' in Windows 11",
                                "link": f"https://www.google.com/search?q={s_clean.replace(' ', '+')}",
                                "content_snippet": f"High search volume developer error: {s_clean}. Common Environment Variables PATH or permission issue on Windows 11.",
                                "update_type": "High Search Error Fix",
                                "release_badge": "🔥 HIGH SEARCH DEMAND",
                                "age_days": 0
                            })
            except Exception as e:
                pass
                
    return candidates

if __name__ == "__main__":
    items = hunt_google_search_errors()
    print(f"Discovered {len(items)} live developer error searches from Google!")
    for it in items[:6]:
        print(f" - {it['title']}")
