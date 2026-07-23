import os
import sys
import time
import json
import re
import subprocess
import glob as globmod
import requests
from bs4 import BeautifulSoup

HISTORY_FILE = "series_history.json"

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
    patterns = [
        f"series_downloads/*/{safe(title)}*.mp4",
        f"series_downloads/{safe(title)}*.mp4",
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


def download_file(url, path, ftype="mp4"):
    if ftype == "hls":
        cmd = ["ffmpeg", "-y", "-i", url, "-c", "copy",
               "-bsf:a", "aac_adtstoasc", path]
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=900)
            return r.returncode == 0
        except:
            return False
    else:
        try:
            existing = 0
            if os.path.exists(path):
                existing = os.path.getsize(path)

            headers = dict(HEADERS)
            if existing > 0:
                headers["Range"] = f"bytes={existing}-"
                print(f"    Resuming from {existing / 1024 / 1024:.1f} MB...", end="")

            r = requests.get(url, headers=headers, stream=True, timeout=120)
            if existing > 0 and r.status_code == 206:
                pass
            elif r.status_code == 416:
                return True
            else:
                existing = 0

            r.raise_for_status()
            total = int(r.headers.get("content-length", 0)) + existing
            dl = existing
            start = time.time()
            mode = "ab" if existing > 0 else "wb"
            with open(path, mode) as f:
                for chunk in r.iter_content(1024 * 1024):
                    if chunk:
                        f.write(chunk)
                        dl += len(chunk)
                        if total > 0:
                            pct = dl / total * 100
                            mb = dl / 1024 / 1024
                            mb_t = total / 1024 / 1024
                            spd = dl / (time.time() - start + 0.1) / 1024 / 1024
                            print(f"\r    {pct:5.1f}% {mb:.1f}/{mb_t:.1f} MB {spd:.1f} MB/s",
                                  end="", flush=True)
            print()
            return True
        except:
            return False


def get_source(site_key, vid):
    site = SITES[site_key]

    if site_key == "2":
        watch_url = vid if vid.startswith("http") else f"{site['base']}/{vid}"
        html = http_get(watch_url)
        if not html:
            return None
        soup = BeautifulSoup(html, "html.parser")

        data_id = None
        li = soup.select_one(".server--item.active, .server--item")
        if li:
            data_id = li.get("data-id")

        if data_id:
            ajax_url = site.get("ajax_url", "")
            if ajax_url:
                try:
                    r = requests.post(ajax_url, headers=HEADERS, data={"id": data_id, "i": "0"}, timeout=15)
                    if r.status_code == 200:
                        iframe_m = re.search(r'src=["\']([^"\']+)', r.text)
                        if iframe_m:
                            embed_url = iframe_m.group(1)
                            if not embed_url.startswith("http"):
                                embed_url = "https:" + embed_url if embed_url.startswith("//") else embed_url
                            embed_html = http_get(embed_url)
                            if embed_html:
                                hls = re.search(r'file\s*:\s*["\']([^"\']+\.m3u8[^"\']*)', embed_html)
                                if hls:
                                    return {"type": "hls", "url": hls.group(1)}
                                mp4s = re.findall(r'(https?://[^"\'\s]+\.mp4(?:\?[^"\'\s]*)?)', embed_html)
                                if mp4s:
                                    return {"type": "mp4", "url": max(mp4s, key=len)}
                except Exception:
                    pass

        iframe = soup.select_one("iframe[src]")
        if iframe:
            embed_url = iframe["src"]
            if not embed_url.startswith("http"):
                embed_url = "https:" + embed_url if embed_url.startswith("//") else embed_url
            embed_html = http_get(embed_url)
            if embed_html:
                hls = re.search(r'file\s*:\s*["\']([^"\']+\.m3u8[^"\']*)', embed_html)
                if hls:
                    return {"type": "hls", "url": hls.group(1)}
                mp4s = re.findall(r'(https?://[^"\'\s]+\.mp4(?:\?[^"\'\s]*)?)', embed_html)
                if mp4s:
                    return {"type": "mp4", "url": max(mp4s, key=len)}
        return None

    url = site["embed_url"].format(vid=vid)
    html = http_get(url)
    if not html:
        return None
    soup = BeautifulSoup(html, "html.parser")
    select = soup.find("select", id="server-select")
    if select:
        for opt in select.find_all("option"):
            val = opt.get("value", "")
            if not val:
                continue
            srv_html = http_get(val)
            if not srv_html:
                continue
            hls = re.search(r'file\s*:\s*["\']([^"\']+\.m3u8[^"\']*)', srv_html)
            if hls:
                return {"type": "hls", "url": hls.group(1)}
            mp4s = re.findall(r'(https?://[^"\'\s]+\.mp4(?:\?[^"\'\s]*)?)', srv_html)
            if mp4s:
                return {"type": "mp4", "url": max(mp4s, key=len)}

    iframes = soup.find_all("iframe", src=True)
    for iframe in iframes:
        src = iframe["src"]
        if "embed" in src or "player" in src:
            embed_html = http_get(src)
            if embed_html:
                hls = re.search(r'file\s*:\s*["\']([^"\']+\.m3u8[^"\']*)', embed_html)
                if hls:
                    return {"type": "hls", "url": hls.group(1)}
                mp4s = re.findall(r'(https?://[^"\'\s]+\.mp4(?:\?[^"\'\s]*)?)', embed_html)
                if mp4s:
                    return {"type": "mp4", "url": max(mp4s, key=len)}

    hls = re.search(r'(https?://[^"\'\s]+\.m3u8[^"\'\s]*)', html)
    if hls:
        return {"type": "hls", "url": hls.group(1)}
    mp4s = re.findall(r'(https?://[^"\'\s]+\.mp4(?:\?[^"\'\s]*)?)', html)
    if mp4s:
        return {"type": "mp4", "url": max(mp4s, key=len)}

    return None


def search_viola(query, pages=3):
    all_items = []
    seen = set()
    for page in range(1, pages + 1):
        url = SITES["1"]["search_url"].format(query=requests.utils.quote(query), page=page)
        html = http_get(url)
        if not html:
            break
        soup = BeautifulSoup(html, "html.parser")
        items = soup.select("ul.pm-ul-browse-videos li, ul#pm-grid li")
        if not items:
            break
        for li in items:
            a = li.find("a", href=re.compile(r"watch\.php\?vid="))
            if not a:
                continue
            vid_m = re.search(r"vid=([a-f0-9]+)", a["href"])
            if not vid_m:
                continue
            vid = vid_m.group(1)
            if vid in seen:
                continue
            seen.add(vid)
            title_el = li.select_one("div.caption a") or li.find("a", title=True)
            title = title_el.get("title") or title_el.get_text(strip=True) if title_el else vid
            all_items.append({
                "vid": vid,
                "title": title,
                "url": a["href"],
            })
    return all_items


def search_topcinema(query, pages=3):
    all_items = []
    seen = set()
    for page in range(1, pages + 1):
        url = SITES["2"]["search_url"].format(query=requests.utils.quote(query), page=page)
        html = http_get(url)
        if not html:
            break
        soup = BeautifulSoup(html, "html.parser")
        articles = soup.select("article, .post, .entry")
        if not articles:
            articles = soup.select("a[href*='series'], a[href*='episode']")
        for art in articles:
            a = art.find("a", href=True) if art.name != "a" else art
            if not a or not a.get("href"):
                continue
            href = a["href"]
            if href in seen:
                continue
            seen.add(href)
            title_el = art.find(["h2", "h3", "h4", ".entry-title", ".post-title"])
            title = title_el.get_text(strip=True) if title_el else a.get_text(strip=True)
            if title:
                all_items.append({
                    "vid": href,
                    "title": title,
                    "url": href,
                })
    return all_items


def get_series_episodes_viola(series_url):
    episodes = []
    html = http_get(series_url)
    if not html:
        return episodes
    soup = BeautifulSoup(html, "html.parser")

    items = soup.select("ul.pm-ul-browse-videos li, ul#pm-grid li, .episodes-list li, .episode-item")
    for li in items:
        a = li.find("a", href=re.compile(r"watch\.php\?vid="))
        if not a:
            a = li.find("a", href=True)
        if not a:
            continue
        vid_m = re.search(r"vid=([a-f0-9]+)", a.get("href", ""))
        vid = vid_m.group(1) if vid_m else a.get("href", "")
        title_el = li.select_one("div.caption a") or li.find("a", title=True)
        if title_el:
            title = title_el.get("title") or title_el.get_text(strip=True)
        else:
            title = a.get_text(strip=True)
        if not title:
            title = vid
        episodes.append({
            "vid": vid,
            "title": title,
            "url": a["href"],
        })

    if not episodes:
        links = soup.find_all("a", href=re.compile(r"watch\.php\?vid=|episode"))
        for a in links:
            vid_m = re.search(r"vid=([a-f0-9]+)", a.get("href", ""))
            vid = vid_m.group(1) if vid_m else ""
            title = a.get_text(strip=True)
            if vid and title:
                episodes.append({
                    "vid": vid,
                    "title": title,
                    "url": a["href"],
                })

    episodes.sort(key=lambda x: get_episode_number(x["title"]))
    return episodes


def get_series_episodes_topcinma(series_url):
    episodes = []
    html = http_get(series_url)
    if not html:
        return episodes
    soup = BeautifulSoup(html, "html.parser")

    data_id = None
    season_li = soup.select_one(".seasons--toggler li.active a")
    if season_li:
        data_id = season_li.get("data-id")
        season_id = season_li.get("data-season")
    else:
        first_season = soup.select_one(".Small--Box.Season a, .seasons--toggler li a")
        if first_season:
            data_id = first_season.get("data-id")
            season_id = first_season.get("data-season")

    all_seasons = soup.select(".seasons--toggler li a")
    if len(all_seasons) > 1:
        print(f"  Found {len(all_seasons)} season(s)")
        for i, s in enumerate(all_seasons, 1):
            print(f"    {i}. {s.get_text(strip=True)[:40]}")
        sel = prompt("  Select season number or Enter for latest")
        if sel:
            try:
                si = int(sel) - 1
                if 0 <= si < len(all_seasons):
                    data_id = all_seasons[si].get("data-id")
                    season_id = all_seasons[si].get("data-season")
            except ValueError:
                pass

    if data_id and season_id:
        episodes_ajax = SITES["2"].get("episodes_ajax", "")
        if episodes_ajax:
            try:
                r = requests.post(episodes_ajax, headers=HEADERS, data={"season": season_id, "post_id": data_id}, timeout=15)
                if r.status_code == 200:
                    ep_soup = BeautifulSoup(r.text, "html.parser")
                    for a in ep_soup.find_all("a", href=True):
                        href = a["href"]
                        ep_info = a.select_one(".ep-info")
                        ep_num = a.select_one(".epnum")
                        title = ep_info.get_text(strip=True) if ep_info else ""
                        if not title:
                            title = a.get_text(strip=True)
                        if not title:
                            ep_m = re.search(r'الحلقة\s*(\d+)', title)
                            if ep_m:
                                title = f"الحلقة {ep_m.group(1)}"
                        if title and "الحلقة" in title:
                            episodes.append({
                                "vid": href,
                                "title": title,
                                "url": href,
                            })
            except Exception:
                pass

    if not episodes:
        for a in soup.find_all("a", href=True):
            text = a.get_text(strip=True)
            href = a["href"]
            if "الحلقة" in text and href:
                ep_info_div = a.select_one(".ep-info")
                title = ep_info_div.get_text(strip=True) if ep_info_div else text
                if title and href not in [ep["vid"] for ep in episodes]:
                    episodes.append({
                        "vid": href,
                        "title": title,
                        "url": href,
                    })

    episodes.sort(key=lambda x: get_episode_number(x["title"]))
    return episodes


def download_episode(site_key, ep, show_name, counter, total):
    print(f"\n  [{counter}/{total}] {ep['title']}")

    if is_downloaded(ep["vid"]):
        print("    Already downloaded")
        return True

    if find_existing_file(ep["title"]):
        print("    File exists - skipping")
        mark_downloaded(ep["vid"])
        return True

    src = get_source(site_key, ep["vid"])
    if not src:
        print("    No source found")
        return False

    folder = os.path.join("series_downloads", safe(show_name))
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, safe(ep["title"]) + ".mp4")

    print(f"    Source: {src['type'].upper()}")
    ok = download_file(src["url"], out, src["type"])

    if ok and os.path.exists(out) and os.path.getsize(out) > 1024 * 1024:
        mb = os.path.getsize(out) / 1024 / 1024
        print(f"    Done! {mb:.1f} MB")
        mark_downloaded(ep["vid"])
        return True
    else:
        print("    Failed - partial file saved, retry to resume")
        return False


def prompt(msg):
    return input(f"  {msg}: ").strip()


def main_menu():
    print("")
    print("  ==========================================")
    print("         Series Downloader")
    print("  ==========================================")
    print("")
    print("  [1] Search Series")
    print("  [2] Browse by Category")
    print("  [3] Resume Last Download")
    print("  [4] Show Status")
    print("  [5] Reset History")
    print("  [0] Exit")
    print("")
    print("  ==========================================")
    return prompt("Choose a number")


def site_menu():
    print("")
    print("  --- Select Site ---")
    print("")
    print("  [1] VioLa (hd.vio-la.com)")
    print("  [2] TopCinema (topcinemaa.top)")
    print("  [0] Back")
    print("")
    return prompt("Choose site")


def category_menu(site_key):
    site = SITES[site_key]
    cats = site.get("categories", {})
    if not cats:
        return None
    print("")
    print(f"  --- {site['name']} Categories ---")
    print("")
    for k, v in cats.items():
        print(f"  [{k:>2}] {v[1]}")
    print("")
    return prompt("Choose category number")


def browse_category(site_key):
    cat = category_menu(site_key)
    if not cat:
        return
    site = SITES[site_key]
    cats = site.get("categories", {})
    if cat not in cats:
        print("  Unknown category")
        return

    slug, name = cats[cat]
    h = load_history()
    last_page = h.get("last_page", 1) if h.get("last_site") == site_key else 1

    print(f"\n  Browsing: {name} (from page {last_page})")

    if site_key == "1":
        url = f"{site['base']}/category.php?cat={slug}&page={last_page}"
        html = http_get(url)
        if not html:
            print("  Failed to load page")
            return
        soup = BeautifulSoup(html, "html.parser")
        items = soup.select("ul.pm-ul-browse-videos li, ul#pm-grid li")
        results = []
        seen = set()
        for li in items:
            a = li.find("a", href=re.compile(r"watch\.php\?vid="))
            if not a:
                continue
            vid_m = re.search(r"vid=([a-f0-9]+)", a["href"])
            if not vid_m:
                continue
            vid = vid_m.group(1)
            if vid in seen:
                continue
            seen.add(vid)
            title_el = li.select_one("div.caption a") or li.find("a", title=True)
            title = title_el.get("title") or title_el.get_text(strip=True) if title_el else vid
            results.append({"vid": vid, "title": title, "url": a["href"]})
    else:
        url = f"{site['base']}/series/?cat={slug}"
        html = http_get(url)
        if not html:
            print("  Failed to load page")
            return
        soup = BeautifulSoup(html, "html.parser")
        items = soup.select(".Small--Box")
        results = []
        seen = set()
        for item in items:
            a = item if item.name == "a" else item.find("a", href=True)
            if not a:
                continue
            href = a["href"]
            if href in seen:
                continue
            seen.add(href)
            title_el = item.select_one("span.title") or item.select_one(".Title") or item.find(["h2", "h3"])
            title = title_el.get_text(strip=True) if title_el else a.get_text(strip=True)
            title = re.sub(r'^\d+ موسم.*?(HD|WEB-DL|BluRay| HDCAM| HDRip| HDTC| HDTS| HDTV| WEBSCR| HC WEB-DL| WEBRip|WEB| hdts| web)', '', title).strip()
            title = re.sub(r'^(دراما|اكشن|اثارة|رومانسي|رعب|كوميدي| تاريخي| جريمة| حربي| خيال علمي| فانتازيا| غموض| كرتون| مغامرة| موسيقي| وثائقي| ويسترن| رياضي| سيرة ذاتية| عائلي| قصير| Game-Show| Music| Reality-TV| Talk-Show)\s*', '', title).strip()
            if not title:
                title = href.split("/")[-1].replace("-", " ")
            if title:
                results.append({"vid": href, "title": title, "url": href})

    if not results:
        print("  No results found")
        return

    print(f"\n  Found {len(results)} series:")
    for i, r in enumerate(results[:20], 1):
        print(f"  {i:>3}. {r['title'][:60]}")

    choice = prompt(f"\n  Select number (1-{min(len(results), 20)}) or Enter to skip")
    if not choice:
        return

    try:
        idx = int(choice) - 1
        if 0 <= idx < len(results):
            selected = results[idx]
            series_name = extract_series_name(selected["title"])
            print(f"\n  Selected: {series_name}")
            if site_key == "1":
                all_episodes = get_series_episodes_viola(selected["url"])
            else:
                all_episodes = get_series_episodes_topcinma(selected["url"])
            episodes = [ep for ep in all_episodes if extract_series_name(ep["title"]) == series_name or series_name in ep["title"]]
            if not episodes:
                episodes = all_episodes
            if not episodes:
                print("  No episodes found. Trying to get source directly...")
                episodes = [selected]

            print(f"  Found {len(episodes)} episode(s)")
            for i, ep in enumerate(episodes[:30], 1):
                status = "[x]" if is_downloaded(ep["vid"]) else "[ ]"
                print(f"  {i:>3}. {status} {ep['title'][:60]}")

            sel = prompt(f"  Select episodes (1-{len(episodes)}) or Enter for ALL")
            if not sel:
                chosen = episodes
            else:
                idxs = []
                for p in sel.split(","):
                    p = p.strip()
                    if "-" in p:
                        try:
                            s, e = p.split("-", 1)
                            idxs.extend(range(int(s) - 1, int(e)))
                        except:
                            pass
                    else:
                        try:
                            idxs.append(int(p) - 1)
                        except:
                            pass
                chosen = [episodes[i] for i in idxs if 0 <= i < len(episodes)]

            print(f"\n  Downloading {len(chosen)} episode(s) to: series_downloads/{safe(series_name)}/")
            for i, ep in enumerate(chosen, 1):
                download_episode(site_key, ep, series_name, i, len(chosen))
                time.sleep(1)

            h = load_history()
            h["last_site"] = site_key
            h["last_page"] = last_page + 1
            save_history(h)
    except ValueError:
        print("  Invalid input")


def search_series():
    site_key = site_menu()
    if site_key == "0" or site_key not in SITES:
        return

    query = prompt("Search for series")
    if not query:
        print("  Please enter a search query")
        return

    print(f"\n  Searching {SITES[site_key]['name']}: {query}...")

    if site_key == "1":
        results = search_viola(query)
    else:
        results = search_topcinema(query)

    if not results:
        print("  No results found")
        return

    print(f"\n  Found {len(results)} result(s):")
    for i, r in enumerate(results[:20], 1):
        print(f"  {i:>3}. {r['title'][:60]}")

    choice = prompt(f"\n  Select number (1-{min(len(results), 20)}) or Enter to skip")
    if not choice:
        return

    try:
        idx = int(choice) - 1
        if 0 <= idx < len(results):
            selected = results[idx]
            series_name = extract_series_name(selected["title"])
            print(f"\n  Selected: {series_name}")

            if site_key == "1":
                all_episodes = get_series_episodes_viola(selected.get("url", f"{SITES[site_key]['base']}/watch.php?vid={selected['vid']}"))
                episodes = [ep for ep in all_episodes if extract_series_name(ep["title"]) == series_name or series_name in ep["title"]]
                if not episodes:
                    episodes = all_episodes
            else:
                episodes = get_series_episodes_topcinma(selected["url"])
                if not episodes:
                    episodes = [selected]

            if not episodes:
                print("  No episodes found. Using direct source...")
                episodes = [selected]

            print(f"  Episodes: {len(episodes)}")
            for i, ep in enumerate(episodes[:50], 1):
                status = "[x]" if is_downloaded(ep["vid"]) else "[ ]"
                print(f"  {i:>3}. {status} {ep['title'][:60]}")

            sel = prompt(f"  Select episodes (e.g. 1,3,5-8) or Enter for ALL")
            if not sel:
                chosen = episodes
            else:
                idxs = []
                for p in sel.split(","):
                    p = p.strip()
                    if "-" in p:
                        try:
                            s, e = p.split("-", 1)
                            idxs.extend(range(int(s) - 1, int(e)))
                        except:
                            pass
                    else:
                        try:
                            idxs.append(int(p) - 1)
                        except:
                            pass
                chosen = [episodes[i] for i in idxs if 0 <= i < len(episodes)]

            print(f"\n  Downloading {len(chosen)} episode(s) to: series_downloads/{safe(series_name)}/")
            for i, ep in enumerate(chosen, 1):
                download_episode(site_key, ep, series_name, i, len(chosen))
                time.sleep(1)
    except ValueError:
        print("  Invalid input")


def show_status():
    h = load_history()
    downloaded = len(h["downloaded"])
    last_site = h.get("last_site", "None")
    last_page = h.get("last_page", 1)

    files = globmod.glob("series_downloads/**/*.mp4", recursive=True)
    total_size = sum(os.path.getsize(f) for f in files) / 1024 / 1024 / 1024

    print("\n  --- Status ---")
    print(f"  Downloaded episodes: {downloaded}")
    print(f"  Files on disk: {len(files)} ({total_size:.2f} GB)")

    if last_site in SITES:
        print(f"  Last site: {SITES[last_site]['name']}")
    else:
        print(f"  Last site: None")
    print(f"  Last page: {last_page}")

    if files:
        print("\n  Folders:")
        dirs = {}
        for f in files:
            d = os.path.dirname(f)
            if d not in dirs:
                dirs[d] = 0
            dirs[d] += 1
        for d, count in sorted(dirs.items()):
            print(f"    {d}: {count} file(s)")


def main():
    if len(sys.argv) >= 2:
        cmd = sys.argv[1]
        if cmd == "search" and len(sys.argv) >= 4:
            site_key = sys.argv[2]
            query = " ".join(sys.argv[3:])
            if site_key in SITES:
                print(f"  Searching {SITES[site_key]['name']}: {query}...")
                if site_key == "1":
                    results = search_viola(query)
                else:
                    results = search_topcinema(query)
                for i, r in enumerate(results[:20], 1):
                    print(f"  {i:>3}. {r['title'][:60]}")
        elif cmd == "status":
            show_status()
        elif cmd == "reset":
            save_history({"downloaded": [], "last_site": "", "last_page": 1})
            print("  History cleared")
        return

    while True:
        choice = main_menu()

        if choice == "1":
            search_series()
        elif choice == "2":
            site_key = site_menu()
            if site_key != "0" and site_key in SITES:
                browse_category(site_key)
        elif choice == "3":
            h = load_history()
            last_site = h.get("last_site", "")
            if last_site in SITES:
                print(f"  Resuming from {SITES[last_site]['name']}...")
                browse_category(last_site)
            else:
                print("  No previous download found")
        elif choice == "4":
            show_status()
        elif choice == "5":
            save_history({"downloaded": [], "last_site": "", "last_page": 1})
            print("  History cleared")
        elif choice == "0":
            print("  Goodbye!")
            break
        else:
            print("  Unknown option")


if __name__ == "__main__":
    main()
