import requests
from bs4 import BeautifulSoup
import re
import os
import sys
import json
import subprocess
import time
from urllib.parse import urlparse, unquote, urljoin


BASE = "https://a.qfilm.tv"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept-Language": "ar,en;q=0.9",
}

CATEGORIES = {
    "1": ("english-movies", "أفلام أجنبي"),
    "2": ("arabic-movies", "أفلام عربي"),
    "3": ("2026-movies", "أفلام 2026"),
    "4": ("indian-movies", "أفلام هندي"),
    "5": ("asian-movies", "أفلام آسيوية"),
    "6": ("turkish-movies", "أفلام تركية"),
    "7": ("anime-movies", "أفلام أنيميشن"),
    "8": ("dubbed-movies", "أفلام مدبلجة"),
    "9": ("action-movies", "أكشن"),
    "10": ("drama-movies", "دراما"),
    "11": ("comedy-movies", "كوميدي"),
    "12": ("horror-movies", "رعب"),
    "13": ("thriller-movies", "تشويق وإثارة"),
    "14": ("sci-fi-movies", "خيال علمي"),
    "15": ("war-movies", "حروب"),
    "16": ("romance-movies", "رومانسي"),
    "17": ("adventure-movies", "مغامرات"),
    "18": ("crime-movies", "جريمة"),
    "19": ("family-movies", "عائلي"),
    "20": ("documentary-movies", "وثائقي"),
}

QUEUE_FILE = "download_queue.json"
HISTORY_FILE = "download_history.json"


def get_page(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=20)
        r.raise_for_status()
        r.encoding = "utf-8"
        return r.text
    except Exception as e:
        print(f"  [!] خطأ: {e}")
        return None


def scrape_category(cat_slug, page=1):
    url = f"{BASE}/category.php?cat={cat_slug}&page={page}"
    html = get_page(url)
    if not html:
        return [], False

    soup = BeautifulSoup(html, "html.parser")
    movies = []

    items = soup.select("ul#pm-grid li, ul.pm-ul-browse-videos li")
    for li in items:
        a = li.find("a", href=re.compile(r"watch\.php\?vid="))
        if not a:
            continue
        href = a.get("href", "")
        vid_m = re.search(r"vid=([a-f0-9]+)", href)
        vid = vid_m.group(1) if vid_m else ""

        h3 = li.find("h3", class_="caption")
        title = h3.get_text(strip=True) if h3 else ""
        title = re.sub(r"^فيلم\s*", "", title)

        dur_span = li.find("span", class_="pm-label-duration")
        duration = dur_span.get_text(strip=True) if dur_span else ""

        img = li.find("img")
        thumb = ""
        if img:
            thumb = img.get("data-echo") or img.get("src", "")
            if "echo-lzld" in thumb:
                thumb = ""

        movies.append({
            "vid": vid,
            "title": title,
            "duration": duration,
            "thumb": thumb,
            "url": f"{BASE}/watch.php?vid={vid}" if vid else "",
        })

    has_next = bool(re.search(r'page=' + str(page + 1), html))
    return movies, has_next


def search_movies(query):
    url = f"{BASE}/search.php?keywords={requests.utils.quote(query)}"
    html = get_page(url)
    if not html:
        return []

    soup = BeautifulSoup(html, "html.parser")
    movies = []

    items = soup.select("ul.pm-ul-browse-videos li, ul#pm-grid li")
    for li in items:
        a = li.find("a", href=re.compile(r"watch\.php\?vid="))
        if not a:
            continue
        href = a.get("href", "")
        vid_m = re.search(r"vid=([a-f0-9]+)", href)
        vid = vid_m.group(1) if vid_m else ""

        h3 = li.find("h3", class_="caption")
        title = h3.get_text(strip=True) if h3 else ""
        title = re.sub(r"^فيلم\s*", "", title)

        dur_span = li.find("span", class_="pm-label-duration")
        duration = dur_span.get_text(strip=True) if dur_span else ""

        if vid:
            movies.append({
                "vid": vid,
                "title": title,
                "duration": duration,
                "url": f"{BASE}/watch.php?vid={vid}",
            })

    return movies


def get_embed_servers(vid):
    url = f"{BASE}/embed.php?vid={vid}"
    html = get_page(url)
    if not html:
        return []

    soup = BeautifulSoup(html, "html.parser")
    select = soup.find("select", id="server-select")
    if not select:
        return []

    servers = []
    for opt in select.find_all("option"):
        val = opt.get("value", "")
        label = opt.get_text(strip=True)
        if val:
            servers.append({"label": label, "url": val})
    return servers


def extract_video_url(embed_url):
    html = get_page(embed_url)
    if not html:
        return None

    hls = re.search(r'file\s*:\s*["\']([^"\']+\.m3u8[^"\']*)', html)
    if hls:
        return {"type": "hls", "url": hls.group(1)}

    mp4s = re.findall(r'(https?://[^"\'\s]+\.mp4(?:\?[^"\'\s]*)?)', html)
    if mp4s:
        best = max(mp4s, key=lambda u: len(u))
        return {"type": "mp4", "url": best}

    return None


def download_file(url, output_path, file_type="mp4"):
    if file_type == "hls":
        cmd = [
            "ffmpeg", "-y",
            "-headers", f"User-Agent: {HEADERS['User-Agent']}\r\n"
                        f"Referer: {BASE}/\r\n",
            "-i", url,
            "-c", "copy",
            "-bsf:a", "aac_adtstoasc",
            output_path,
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            return proc.returncode == 0
        except Exception:
            return False
    else:
        try:
            r = requests.get(url, headers=HEADERS, stream=True, timeout=30)
            r.raise_for_status()
            with open(output_path, "wb") as f:
                for chunk in r.iter_content(1024 * 1024):
                    if chunk:
                        f.write(chunk)
            return True
        except Exception:
            return False


def find_best_source(vid):
    servers = get_embed_servers(vid)
    if not servers:
        return None

    for srv in servers:
        info = extract_video_url(srv["url"])
        if info:
            info["server"] = srv["label"]
            return info

    return None


def safe_filename(name):
    name = re.sub(r"[\\/:*?\"<>|]", "", name)
    name = re.sub(r"\s+", " ", name).strip()
    return name[:120] or "movie"


def load_json(path):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def add_to_queue(movies, category=""):
    queue = load_json(QUEUE_FILE)
    existing_vids = {m["vid"] for m in queue}

    added = 0
    for m in movies:
        if m["vid"] and m["vid"] not in existing_vids:
            m["category"] = category
            m["status"] = "pending"
            queue.append(m)
            existing_vids.add(m["vid"])
            added += 1

    save_json(QUEUE_FILE, queue)
    return added


def show_queue():
    queue = load_json(QUEUE_FILE)
    if not queue:
        print("\n  القائمة فارغة.")
        return

    pending = [m for m in queue if m.get("status") == "pending"]
    done = [m for m in queue if m.get("status") == "done"]
    failed = [m for m in queue if m.get("status") == "failed"]

    print(f"\n  إجمالي: {len(queue)} | معلّق: {len(pending)} | "
          f"مكتمل: {len(done)} | فاشل: {len(failed)}")
    print("-" * 55)

    for i, m in enumerate(pending[:30], 1):
        cat = m.get("category", "")
        dur = m.get("duration", "")
        print(f"  {i}. [{m['vid']}] {m['title']} | {dur} | {cat}")

    if len(pending) > 30:
        print(f"  ... و {len(pending) - 30} فيلم آخر")


def process_queue(limit=0):
    queue = load_json(QUEUE_FILE)
    pending = [m for m in queue if m.get("status") == "pending"]

    if not pending:
        print("\n  لا توجد أفلام معلّقة للتحميل.")
        return

    if limit > 0:
        pending = pending[:limit]

    print(f"\n  جاري تحميل {len(pending)} أفلام...")
    print("=" * 55)

    success_count = 0
    for i, movie in enumerate(pending, 1):
        title = movie["title"]
        vid = movie["vid"]
        cat = movie.get("category", "other")

        print(f"\n  [{i}/{len(pending)}] {title}")

        folder = os.path.join("downloads", safe_filename(cat))
        os.makedirs(folder, exist_ok=True)

        output = os.path.join(folder, safe_filename(title) + ".mp4")
        if os.path.exists(output):
            print(f"  [~] موجود مسبقاً،تخطي.")
            _update_status(vid, "done")
            success_count += 1
            continue

        print(f"  [1/3] جاري إيجاد المصدر...")
        source = find_best_source(vid)

        if not source:
            print(f"  [!] لم يتم إيجاد مصدر.")
            _update_status(vid, "failed")
            continue

        print(f"  [2/3] المصدر: {source['server']} ({source['type'].upper()})")
        print(f"  [3/3] جاري التحميل...")

        ok = download_file(source["url"], output, source["type"])

        if ok and os.path.exists(output):
            size_mb = os.path.getsize(output) / (1024 * 1024)
            print(f"  [✓] {title} ({size_mb:.1f} MB)")
            _update_status(vid, "done")
            success_count += 1
        else:
            print(f"  [✗] فشل: {title}")
            _update_status(vid, "failed")

        time.sleep(2)

    print(f"\n  انتهى: {success_count}/{len(pending)} نجح.")


def _update_status(vid, status):
    queue = load_json(QUEUE_FILE)
    for m in queue:
        if m["vid"] == vid:
            m["status"] = status
            break
    save_json(QUEUE_FILE, queue)


def interactive_mode():
    print("=" * 55)
    print("   QFilm TV - تحميل أفلام مجمّع")
    print("=" * 55)

    while True:
        print("\n  --- القائمة الرئيسية ---")
        print("  1. تصفح التصنيفات")
        print("  2. البحث عن فيلم")
        print("  3. إضافة فيلم بالرابط")
        print("  4. عرض قائمة التحميل")
        print("  5. بدء التحميل")
        print("  6. تحميل فيلم واحد فوري")
        print("  7. مسح السجل")
        print("  0. خروج")

        choice = input("\n  اختر: ").strip()

        if choice == "1":
            browse_categories()
        elif choice == "2":
            search_mode()
        elif choice == "3":
            add_by_url()
        elif choice == "4":
            show_queue()
        elif choice == "5":
            limit = input("  عدد الأفلام (0 = الكل): ").strip()
            process_queue(int(limit) if limit.isdigit() else 0)
        elif choice == "6":
            quick_download()
        elif choice == "7":
            save_json(HISTORY_FILE, [])
            save_json(QUEUE_FILE, [])
            print("  [✓] تم المسح.")
        elif choice == "0":
            print("  مع السلامة!")
            break


def browse_categories():
    print("\n  --- التصنيفات ---")
    for k, (_, name) in sorted(CATEGORIES.items(), key=lambda x: int(x[0])):
        print(f"  {k:>2}. {name}")

    cat_num = input("\n  رقم التصنيف: ").strip()
    if cat_num not in CATEGORIES:
        print("  [!] اختيار غير صحيح.")
        return

    cat_slug, cat_name = CATEGORIES[cat_num]
    print(f"\n  جاري جلب أفلام: {cat_name}...")

    all_movies = []
    page = 1
    while True:
        movies, has_next = scrape_category(cat_slug, page)
        all_movies.extend(movies)
        print(f"  الصفحة {page}: {len(movies)} فيلم")
        if not has_next or page >= 5:
            break
        page += 1

    if not all_movies:
        print("  لا توجد أفلام.")
        return

    print(f"\n  إجمالي: {len(all_movies)} فيلم\n")
    for i, m in enumerate(all_movies, 1):
        print(f"  {i:>3}. {m['title'][:50]:<50} | {m['duration']}")

    print(f"\n  أضف أفلام:")
    print(f"  - أرقام مفصولة بفاصلة: 1,3,5")
    print(f"  - نطاق: 1-10")
    print(f"  - الكل: all")

    sel = input("  اختر: ").strip()
    selected = parse_selection(sel, len(all_movies))
    chosen = [all_movies[i] for i in selected]

    added = add_to_queue(chosen, cat_name)
    print(f"  [✓] تمت إضافة {added} فيلم للقائمة.")


def search_mode():
    query = input("  ابحث عن فيلم: ").strip()
    if not query:
        return

    print(f"\n  جاري البحث: {query}...")
    movies = search_movies(query)

    if not movies:
        print("  لا توجد نتائج.")
        return

    print(f"\n  نتائج: {len(movies)} فيلم\n")
    for i, m in enumerate(movies, 1):
        print(f"  {i:>3}. {m['title'][:50]:<50} | {m['duration']}")

    sel = input("\n  اختر أرقام (أو Enter للتخطي): ").strip()
    if not sel:
        return

    selected = parse_selection(sel, len(movies))
    chosen = [movies[i] for i in selected]
    added = add_to_queue(chosen, "بحث")
    print(f"  [✓] تمت إضافة {added} فيلم.")


def add_by_url():
    url = input("  أدخل رابط الفيلم: ").strip()
    vid_m = re.search(r"vid=([a-f0-9]+)", url)
    if not vid_m:
        print("  [!] رابط غير صحيح.")
        return

    vid = vid_m.group(1)
    title = input("  اسم الفيلم: ").strip() or vid

    movie = {"vid": vid, "title": title, "duration": "", "url": url}
    add_to_queue([movie], "يدوي")
    print(f"  [✓] تمت الإضافة: {title}")


def quick_download():
    url = input("  أدخل رابط الفيلم: ").strip()
    vid_m = re.search(r"vid=([a-f0-9]+)", url)
    if not vid_m:
        print("  [!] رابط غير صحيح.")
        return

    vid = vid_m.group(1)
    print(f"\n  جاري تحميل الفيلم...")

    source = find_best_source(vid)
    if not source:
        print("  [!] لم يتم إيجاد مصدر.")
        return

    title = input("  اسم الملف: ").strip() or vid
    folder = "downloads"
    os.makedirs(folder, exist_ok=True)
    output = os.path.join(folder, safe_filename(title) + ".mp4")

    print(f"  المصدر: {source['server']} | النوع: {source['type'].upper()}")
    ok = download_file(source["url"], output, source["type"])

    if ok:
        size = os.path.getsize(output) / (1024 * 1024)
        print(f"\n  [✓] تم! {size:.1f} MB → {output}")
    else:
        print(f"\n  [✗] فشل التحميل.")


def parse_selection(text, max_val):
    result = []
    text = text.strip().lower()

    if text == "all":
        return list(range(max_val))

    for part in text.split(","):
        part = part.strip()
        if "-" in part:
            try:
                start, end = part.split("-", 1)
                s, e = int(start) - 1, int(end) - 1
                result.extend(range(s, min(e + 1, max_val)))
            except ValueError:
                pass
        else:
            try:
                idx = int(part) - 1
                if 0 <= idx < max_val:
                    result.append(idx)
            except ValueError:
                pass

    return sorted(set(result))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        cmd = sys.argv[1]
        if cmd == "browse":
            browse_categories()
        elif cmd == "search":
            search_mode()
        elif cmd == "download":
            process_queue()
        elif cmd == "queue":
            show_queue()
        elif cmd == "url":
            add_by_url()
        else:
            print(f"  أمر غير معروف: {cmd}")
    else:
        interactive_mode()
