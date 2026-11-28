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

UNIVERSAL_LAPTOP_WINDOWS_ISSUES = [
    {
        "id": "wifi_missing_win11",
        "name": "WiFi Option Missing / Disappeared in Windows 11",
        "query": "fix wifi option not showing in windows 11",
        "title": "Fix WiFi Option Missing or Not Showing in Windows 11",
        "search_volume": "10 Lakh+ Views",
        "snippet": "WiFi icon or option disappeared in Windows 11 taskbar/settings. Fix via WLAN AutoConfig service restart and Device Manager network adapter enable."
    },
    {
        "id": "disk_100_percent_win11",
        "name": "100% Disk Usage Fix in Windows 11",
        "query": "fix 100 disk usage windows 11",
        "title": "Fix 100% Disk Usage in Windows 11 (Instant Drop from 100% to 2%)",
        "search_volume": "15 Lakh+ Views",
        "snippet": "Windows 11 laptop running slow with red 100% disk usage in Task Manager. Fix by disabling SysMain (Superfetch) and Windows Search service."
    },
    {
        "id": "bluetooth_missing_win11",
        "name": "Bluetooth Missing / Not Working in Windows 11",
        "query": "fix bluetooth not showing in device manager windows 11",
        "title": "Fix Bluetooth Not Showing in Settings or Device Manager in Windows 11",
        "search_volume": "8 Lakh+ Views",
        "snippet": "Bluetooth toggle missing or stopped working in Windows 11. Fix via Bluetooth Support Service startup type Automatic and hardware re-scan."
    },
    {
        "id": "virtualization_vtx_bios",
        "name": "Virtualization Disabled in Firmware (VT-x / AMD-V)",
        "query": "enable virtualization in bios windows 11",
        "title": "How to Enable Virtualization (VT-x / AMD-V) in BIOS in Windows 11",
        "search_volume": "20 Lakh+ Views",
        "snippet": "VirtualBox, BlueStacks, WSL 2, or Docker Desktop error: Virtualization is disabled in firmware. Step-by-step BIOS setup for HP, Dell, Lenovo, and Asus."
    },
    {
        "id": "wsl_error_0x800701bc",
        "name": "WSL 2 Error 0x800701bc (Kernel Update Missing)",
        "query": "fix wsl 2 installation error 0x800701bc windows 11",
        "title": "Fix WSL 2 Error 0x800701bc WslRegisterDistribution Failed in Windows 11",
        "search_volume": "6 Lakh+ Views",
        "snippet": "WSL2 or Docker installation failed with error 0x800701bc. Fix by installing Microsoft official Linux kernel update package msi."
    },
    {
        "id": "this_app_cant_run",
        "name": "This App Can't Run on Your PC Fix",
        "query": "fix this app can't run on your pc windows 11",
        "title": "Fix 'This app can't run on your PC' in Windows 11",
        "search_volume": "7 Lakh+ Views",
        "snippet": "Windows 11 blocks software executable with SmartScreen or architecture error. Fix with Compatibility Troubleshooter and SmartScreen override."
    }
]

def hunt_google_search_errors():
    """
    Directly queries Google Live Suggest API to find real developer search queries
    for errors and universal laptop/Windows issues that people are actively typing right now.
    """
    candidates = []
    
    # 1. Universal Laptop & Windows High-Search Issues (Score: 85 - 90)
    for issue in UNIVERSAL_LAPTOP_WINDOWS_ISSUES:
        url = f"http://suggestqueries.google.com/complete/search?client=firefox&q={issue['query']}"
        title = issue["title"]
        try:
            r = requests.get(url, headers=HEADERS, timeout=4)
            if r.status_code == 200:
                data = r.json()
                suggestions = data[1] if len(data) > 1 else []
                if suggestions:
                    # Pick top suggestion
                    top_s = suggestions[0].strip()
                    if len(top_s) > 15:
                        title = top_s.capitalize()
        except Exception:
            pass
            
        candidates.append({
            "tool_id": issue["id"],
            "tool_name": issue["name"],
            "version_tag": "Universal Fix",
            "title": title,
            "link": f"https://www.google.com/search?q={issue['query'].replace(' ', '+')}",
            "content_snippet": issue["snippet"],
            "update_type": "Universal Laptop / Windows Issue",
            "release_badge": "🔥 MASS SEARCH DEMAND",
            "search_volume": issue["search_volume"],
            "priority_score": 88,
            "age_days": 0
        })

    # 2. Developer Tool Specific Error Searches (Score: 70 - 75)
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
                                "release_badge": "⚡ ZERO COMPETITION FIX",
                                "search_volume": "Evergreen Search",
                                "priority_score": 72,
                                "age_days": 0
                            })
            except Exception:
                pass
                
    return candidates

if __name__ == "__main__":
    items = hunt_google_search_errors()
    print(f"Discovered {len(items)} live developer & laptop error searches from Google!")
    for it in items[:6]:
        print(f" - [{it['priority_score']} pts] {it['title']} ({it.get('search_volume', '')})")
