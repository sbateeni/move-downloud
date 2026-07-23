import os
import re
import json
import glob as globmod
import requests


HISTORY_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "series_history.json")

SITES = {
    "1": {
        "name": "VioLa (hd.vio-la.com)",
        "base": "https://hd.vio-la.com",
        "search_url": "https://hd.vio-la.com/search.php?keywords={query}&page={page}",
        "watch_url": "https://hd.vio-la.com/watch.php?vid={vid}",
        "embed_url": "https://hd.vio-la.com/embed.php?vid={vid}",
        "categories": {
            "1": ("moslslatajnbyahmotrjma", "Foreign Series (Sub)"),
            "2": ("moslsltturkymotrjam", "Turkish Series (Sub)"),
            "3": ("moslsltturkymodblj", "Turkish Series (Dubbed)"),
            "4": ("moslslatarabic", "Arabic Series"),
            "5": ("modbljhindi", "Indian Series (Dubbed)"),
            "6": ("hindimotrjam", "Indian Series (Sub)"),
            "7": ("asiamotrjam", "Asian Series"),
            "8": ("koreandrama", "Korean Drama"),
            "9": ("chinaserias", "Chinese Series"),
            "10": ("animemotrjm", "Anime Series"),
            "11": ("ajnbemodblaj", "Foreign Series (Dubbed)"),
            "12": ("moslslat2026", "Series 2026"),
        }
    },
    "2": {
        "name": "TopCinema (topcinemaa.top)",
        "base": "https://topcinma.com",
        "search_url": "https://topcinma.com/?s={query}&page={page}",
        "watch_url": "https://topcinma.com/{slug}",
        "ajax_url": "https://topcinma.com/wp-content/themes/movies2023/Ajaxat/Single/Server.php",
        "episodes_ajax": "https://topcinma.com/wp-content/themes/movies2023/Ajaxat/Single/Episodes.php",
        "categories": {
            "1": ("7", "Foreign Series"),
            "2": ("9", "Asian Series"),
            "3": ("8", "Anime"),
        }
    }
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept-Language": "ar,en;q=0.9",
}


def http_get(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=20)
        r.raise_for_status()
        return r.text
    except:
        return None


def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"downloaded": [], "last_site": "", "last_page": 1}


def save_history(h):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(h, f, ensure_ascii=False, indent=2)


def is_downloaded(vid):
    h = load_history()
    return vid in h["downloaded"]


def mark_downloaded(vid):
    h = load_history()
    if vid not in h["downloaded"]:
        h["downloaded"].append(vid)
    save_history(h)


def find_existing_file(title):
    root = get_project_root()
    patterns = [
        os.path.join(root, "series_downloads", "*", safe(title) + "*.mp4"),
        os.path.join(root, "series_downloads", safe(title) + "*.mp4"),
    ]
    for pat in patterns:
        files = globmod.glob(pat)
        for f in files:
            if os.path.exists(f) and os.path.getsize(f) > 1024 * 1024:
                return f
    return None


def safe(name):
    return re.sub(r"[\\/:*?\"<>|]", "", re.sub(r"\s+", " ", name).strip())[:100]


def get_year(title):
    m = re.search(r'(\d{4})', title)
    if m:
        y = int(m.group(1))
        if 1900 <= y <= 2030:
            return y
    return 0


def extract_series_name(title):
    cleaned = re.sub(r'\s*الحلقة\s+\d+.*', '', title)
    cleaned = re.sub(r'\s*Ep(isode)?\s*\d+.*', '', cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r'\s*-\s*الحلقة\s+\d+.*', '', cleaned)
    cleaned = re.sub(r'\s*\|\s*الحلقة\s+\d+.*', '', cleaned)
    cleaned = re.sub(r'\s+HD\s*$', '', cleaned)
    cleaned = re.sub(r'\s+SD\s*$', '', cleaned)
    cleaned = re.sub(r'\s+مترجم[ة]?\s*$', '', cleaned)
    cleaned = re.sub(r'\s+مدبلج[ة]?\s*$', '', cleaned)
    cleaned = cleaned.strip(" |")
    if not cleaned:
        cleaned = title
    return cleaned


def get_episode_number(title):
    m = re.search(r'الحلقة\s+(\d+)', title)
    if m:
        return int(m.group(1))
    m = re.search(r'Ep(isode)?\s*(\d+)', title, re.IGNORECASE)
    if m:
        return int(m.group(2))
    m = re.search(r'(\d+)', title)
    if m:
        return int(m.group(1))
    return 0


def prompt(msg):
    return input(f"  {msg}: ").strip()


def get_project_root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
