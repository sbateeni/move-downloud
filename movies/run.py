import os
import sys
import time
import json
import re
import subprocess
import glob as globmod
import requests
from bs4 import BeautifulSoup


BASE = "https://a.qfilm.tv"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept-Language": "ar,en;q=0.9",
}

CATEGORIES = {
    "1": ("english-movies", "English Movies"),
    "2": ("arabic-movies", "Arabic Movies"),
    "3": ("2026-movies", "2026 Movies"),
    "4": ("action-movies", "Action"),
    "5": ("drama-movies", "Drama"),
    "6": ("comedy-movies", "Comedy"),
    "7": ("horror-movies", "Horror"),
    "8": ("sci-fi-movies", "Sci-Fi"),
    "9": ("war-movies", "War"),
    "10": ("turkish-movies", "Turkish Movies"),
    "11": ("anime-movies", "Anime"),
    "12": ("thriller-movies", "Thriller"),
    "13": ("indian-movies", "Indian Movies"),
    "14": ("asian-movies", "Asian Movies"),
    "15": ("adventure-movies", "Adventure"),
    "16": ("fantasy-movies", "Fantasy"),
    "17": ("crime-movies", "Crime"),
    "18": ("romance-movies", "Romance"),
}

HISTORY_FILE = os.path.join(ROOT, "movie_history.json")


def get(url):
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
    return {"downloaded": [], "last_cat": "", "last_page": 1}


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


def find_existing_file(title, category=""):
    patterns = [
        os.path.join(ROOT, "downloads", category, safe(title) + "*.mp4"),
        os.path.join(ROOT, "downloads", "*", safe(title) + "*.mp4"),
        os.path.join(ROOT, "downloads", safe(title) + "*.mp4"),
    ]
    for pat in patterns:
        files = globmod.glob(pat)
        for f in files:
            if os.path.exists(f) and os.path.getsize(f) > 1024 * 1024:
                return f
    return None


def scrape(cat_slug, pages=3, start_page=1):
    movies = []
    for page in range(start_page, start_page + pages):
        url = f"{BASE}/category.php?cat={cat_slug}&page={page}"
        html = get(url)
        if not html:
            break
        soup = BeautifulSoup(html, "html.parser")
        items = soup.select("ul#pm-grid li, ul.pm-ul-browse-videos li")
        for li in items:
            a = li.find("a", href=re.compile(r"watch\.php\?vid="))
            if not a:
                continue
            vid_m = re.search(r"vid=([a-f0-9]+)", a["href"])
            if not vid_m:
                continue
            vid = vid_m.group(1)
            h3 = li.find("h3", class_="caption")
            title = h3.get_text(strip=True) if h3 else vid
            dur = li.find("span", class_="pm-label-duration")
            movies.append({
                "vid": vid,
                "title": title,
                "duration": dur.get_text(strip=True) if dur else "",
            })
        if len(items) < 20:
            break
    return movies


def search(q, pages=5):
    all_movies = []
    seen_vids = set()
    for page in range(1, pages + 1):
        url = f"{BASE}/search.php?keywords={requests.utils.quote(q)}&page={page}"
        html = get(url)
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
            if vid in seen_vids:
                continue
            seen_vids.add(vid)
            h3 = li.find("h3", class_="caption")
            title = h3.get_text(strip=True) if h3 else vid
            dur = li.find("span", class_="pm-label-duration")
            all_movies.append({
                "vid": vid,
                "title": title,
                "duration": dur.get_text(strip=True) if dur else "",
            })
    return all_movies


def get_source(vid):
    html = get(f"{BASE}/embed.php?vid={vid}")
    if not html:
        return None
    soup = BeautifulSoup(html, "html.parser")
    select = soup.find("select", id="server-select")
    if not select:
        return None

    for opt in select.find_all("option"):
        val = opt.get("value", "")
        if not val:
            continue
        srv_html = get(val)
        if not srv_html:
            continue

        hls = re.search(r'file\s*:\s*["\']([^"\']+\.m3u8[^"\']*)', srv_html)
        if hls:
            return {"type": "hls", "url": hls.group(1)}

        mp4s = re.findall(r'(https?://[^"\'\s]+\.mp4(?:\?[^"\'\s]*)?)', srv_html)
        if mp4s:
            return {"type": "mp4", "url": max(mp4s, key=len)}

    return None


def download(url, path, ftype="mp4"):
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


def safe(name):
    return re.sub(r"[\\/:*?\"<>|]", "", re.sub(r"\s+", " ", name).strip())[:100]


def get_year(title):
    m = re.search(r'(\d{4})', title)
    if m:
        y = int(m.group(1))
        if 1900 <= y <= 2030:
            return y
    return 0


def auto_download(cat, limit=10):
    if cat not in CATEGORIES:
        print("  Unknown category")
        return

    slug, name = CATEGORIES[cat]
    h = load_history()

    last_page = 1
    if h.get("last_cat") == cat:
        last_page = h.get("last_page", 1)

    print(f"\n  Fetching movies: {name} (from page {last_page})")
    movies = scrape(slug, pages=5, start_page=last_page)

    if not movies:
        print("  No new movies found.")
        return

    new_movies = []
    for m in movies:
        if m["vid"] not in h["downloaded"]:
            if not find_existing_file(m["title"], name):
                new_movies.append(m)

    if not new_movies:
        print("  All movies already downloaded!")
        print(f"  Last page: {last_page}")
        return

    new_movies.sort(key=lambda x: get_year(x["title"]), reverse=True)

    print(f"  New movies: {len(new_movies)} | Already downloaded: {len(movies) - len(new_movies)}")
    print(f"  Sorting: newest first ({get_year(new_movies[0]['title'])} -> {get_year(new_movies[-1]['title'])})")

    for i, m in enumerate(new_movies[:limit], 1):
        if i > limit:
            break

        print(f"\n  [{i}/{min(limit, len(new_movies))}] {m['title']} ({m['duration']})")

        if find_existing_file(m["title"], name):
            print("  Already exists - skipping")
            mark_downloaded(m["vid"])
            continue

        src = get_source(m["vid"])
        if not src:
            print("  No source - skipping")
            continue

        folder = os.path.join(ROOT, "downloads", name)
        os.makedirs(folder, exist_ok=True)
        out = os.path.join(folder, safe(m["title"]) + ".mp4")

        print(f"  Source: {src['type'].upper()}")
        ok = download(src["url"], out, src["type"])

        if ok and os.path.exists(out) and os.path.getsize(out) > 1024 * 1024:
            mb = os.path.getsize(out) / 1024 / 1024
            print(f"  Done! {mb:.1f} MB")
            mark_downloaded(m["vid"])
        else:
            print("  Failed - partial file saved, retry to resume")

        time.sleep(1)

    h = load_history()
    h["last_cat"] = cat
    h["last_page"] = last_page + 5
    save_history(h)

    print(f"\n  Finished! Last page: {h['last_page']}")


def search_and_download(query, limit=0):
    print(f"\n  Searching: {query}...")
    movies = search(query)

    if not movies:
        print("  No results found.")
        return

    h = load_history()
    new_movies = [m for m in movies if m["vid"] not in h["downloaded"]]

    print(f"\n  Results: {len(movies)} | New: {len(new_movies)} | Downloaded: {len(movies) - len(new_movies)}")

    for i, m in enumerate(new_movies[:30], 1):
        status = "[x]" if m["vid"] in h["downloaded"] else "[ ]"
        exists = find_existing_file(m["title"])
        if exists:
            status = "[x]"
        print(f"  {i:>3}. {status} {m['title'][:50]:<50} | {m['duration']}")

    if not new_movies:
        print("\n  All results already downloaded.")
        return

    sel = input(f"\n  Select numbers (1-{min(len(new_movies), 30)}) or Enter for auto-download: ").strip()

    if not sel:
        chosen = new_movies[:limit] if limit > 0 else new_movies[:5]
    else:
        idxs = []
        for p in sel.split(","):
            p = p.strip()
            if "-" in p:
                try:
                    s, e = p.split("-", 1)
                    idxs.extend(range(int(s)-1, int(e)))
                except:
                    pass
            else:
                try:
                    idxs.append(int(p)-1)
                except:
                    pass
        chosen = [new_movies[i] for i in idxs if 0 <= i < len(new_movies)]

    print(f"\n  Downloading {len(chosen)} movie(s)...")

    for i, m in enumerate(chosen, 1):
        print(f"\n  [{i}/{len(chosen)}] {m['title']}")

        if find_existing_file(m["title"]):
            print("  Already exists")
            mark_downloaded(m["vid"])
            continue

        src = get_source(m["vid"])
        if not src:
            print("  No source")
            continue

        os.makedirs(os.path.join(ROOT, "downloads"), exist_ok=True)
        out = os.path.join(ROOT, "downloads", safe(m["title"]) + ".mp4")

        ok = download(src["url"], out, src["type"])
        if ok and os.path.exists(out):
            mb = os.path.getsize(out) / 1024 / 1024
            print(f"  Done! {mb:.1f} MB")
            mark_downloaded(m["vid"])
        else:
            print("  Failed")

        time.sleep(1)


def show_status():
    h = load_history()
    downloaded = len(h["downloaded"])
    last_cat = h.get("last_cat", "None")
    last_page = h.get("last_page", 1)

    files = globmod.glob(os.path.join(ROOT, "downloads", "**", "*.mp4"), recursive=True)
    total_size = sum(os.path.getsize(f) for f in files) / 1024 / 1024 / 1024

    print("\n  --- Status ---")
    print(f"  Downloaded movies: {downloaded}")
    print(f"  Files on disk: {len(files)} ({total_size:.2f} GB)")
    cat_name = CATEGORIES.get(last_cat, ("", last_cat))[1] if last_cat else "None"
    print(f"  Last category: {cat_name}")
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


def prompt(msg):
    return input(f"  {msg}: ").strip()


def main_menu():
    print("")
    print("  ==========================================")
    print("           QFilm Downloader")
    print("  ==========================================")
    print("")
    print("  [1] Auto Download")
    print("  [2] Resume Last Category")
    print("  [3] Search & Download")
    print("  [4] Download Single Movie (URL)")
    print("  [5] Show Status")
    print("  [6] Reset History")
    print("  [0] Exit")
    print("")
    print("  ==========================================")
    choice = prompt("Choose a number")
    return choice


def category_menu():
    print("")
    print("  --- Select Category ---")
    print("")
    for k, v in CATEGORIES.items():
        print(f"  [{k:>2}] {v[1]}")
    print("")
    return prompt("Choose category number")


def handle_auto():
    cat = category_menu()
    if cat not in CATEGORIES:
        print("  Unknown category")
        return
    limit_str = prompt("Number of movies (Enter = 10)")
    limit = int(limit_str) if limit_str.isdigit() else 10
    auto_download(cat, limit)


def handle_search():
    query = prompt("Search query")
    if not query:
        print("  Please enter a search query")
        return
    search_and_download(query)


def handle_dl():
    url = prompt("Movie URL")
    vid_m = re.search(r"vid=([a-f0-9]+)", url)
    if not vid_m:
        print("  Invalid URL")
        return
    vid = vid_m.group(1)
    title = prompt("Movie name (Enter = auto)") or vid

    if is_downloaded(vid):
        print("  Already downloaded!")
        return

    print(f"  [1/1] Downloading {title}...")
    src = get_source(vid)
    if not src:
        print("  No source found")
        return

    os.makedirs(os.path.join(ROOT, "downloads"), exist_ok=True)
    out = os.path.join(ROOT, "downloads", safe(title) + ".mp4")
    ok = download(src["url"], out, src["type"])
    if ok:
        mb = os.path.getsize(out) / 1024 / 1024
        print(f"  [1/1] Done! {mb:.1f} MB")
        mark_downloaded(vid)
    else:
        print("  [1/1] Failed - try again to resume")


def handle_resume():
    h = load_history()
    cat = h.get("last_cat", "")
    if cat and cat in CATEGORIES:
        print(f"  Resuming: {CATEGORIES[cat][1]}")
        auto_download(cat, 10)
    else:
        print("  No previous category found.")


def main():
    if len(sys.argv) >= 2:
        cmd = sys.argv[1]

        if cmd == "auto":
            cat = sys.argv[2] if len(sys.argv) > 2 else "1"
            limit = int(sys.argv[3]) if len(sys.argv) > 3 else 10
            auto_download(cat, limit)
        elif cmd == "resume":
            handle_resume()
        elif cmd == "search":
            query = " ".join(sys.argv[2:])
            if query:
                search_and_download(query)
            else:
                print("  Please enter a search query")
        elif cmd == "dl":
            url = sys.argv[2] if len(sys.argv) > 2 else ""
            vid_m = re.search(r"vid=([a-f0-9]+)", url)
            if not vid_m:
                print("  Invalid URL")
                return
            vid = vid_m.group(1)
            title = sys.argv[3] if len(sys.argv) > 3 else vid
            if is_downloaded(vid):
                print("  Already downloaded!")
                return
            print(f"  [1/1] Downloading {title}...")
            src = get_source(vid)
            if not src:
                print("  No source found")
                return
            os.makedirs(os.path.join(ROOT, "downloads"), exist_ok=True)
            out = os.path.join(ROOT, "downloads", safe(title) + ".mp4")
            ok = download(src["url"], out, src["type"])
            if ok:
                mb = os.path.getsize(out) / 1024 / 1024
                print(f"  [1/1] Done! {mb:.1f} MB")
                mark_downloaded(vid)
            else:
                print("  [1/1] Failed - try again to resume")
        elif cmd == "status":
            show_status()
        elif cmd == "reset":
            save_history({"downloaded": [], "last_cat": "", "last_page": 1})
            print("  History cleared")
        else:
            print(f"  Unknown command: {cmd}")
        return

    while True:
        choice = main_menu()

        if choice == "1":
            handle_auto()
        elif choice == "2":
            handle_resume()
        elif choice == "3":
            handle_search()
        elif choice == "4":
            handle_dl()
        elif choice == "5":
            show_status()
        elif choice == "6":
            save_history({"downloaded": [], "last_cat": "", "last_page": 1})
            print("  History cleared")
        elif choice == "0":
            print("  Goodbye!")
            break
        else:
            print("  Unknown option")


if __name__ == "__main__":
    main()
