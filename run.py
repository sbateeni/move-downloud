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
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept-Language": "ar,en;q=0.9",
}

CATEGORIES = {
    "1": ("english-movies", "افلام اجنبي"),
    "2": ("arabic-movies", "افلام عربي"),
    "3": ("2026-movies", "افلام 2026"),
    "4": ("action-movies", "اكشن"),
    "5": ("drama-movies", "دراما"),
    "6": ("comedy-movies", "كوميدي"),
    "7": ("horror-movies", "رعب"),
    "8": ("sci-fi-movies", "خيال علمي"),
    "9": ("war-movies", "حروب"),
    "10": ("turkish-movies", "افلام تركية"),
    "11": ("anime-movies", "افلام انمي"),
    "12": ("thriller-movies", "تشويق وإثارة"),
    "13": ("indian-movies", "افلام هندي"),
    "14": ("asian-movies", "افلام آسيوية"),
    "15": ("adventure-movies", "مغامرات"),
    "16": ("fantasy-movies", "فانتازيا"),
    "17": ("crime-movies", "جريمة"),
    "18": ("romance-movies", "رومانسي"),
}

HISTORY_FILE = "history.json"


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
        f"downloads/{category}/{safe(title)}*.mp4",
        f"downloads/*/{safe(title)}*.mp4",
        f"downloads/{safe(title)}*.mp4",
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
            title = re.sub(r"^فيلم\s*", "", title)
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
            title = re.sub(r"^فيلم\s*", "", title)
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
            r = requests.get(url, headers=HEADERS, stream=True, timeout=120)
            r.raise_for_status()
            total = int(r.headers.get("content-length", 0))
            dl = 0
            start = time.time()
            with open(path, "wb") as f:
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


def auto_download(cat, limit=10):
    if cat not in CATEGORIES:
        print("  تصنيف غير معروف")
        return

    slug, name = CATEGORIES[cat]
    h = load_history()

    last_page = 1
    if h.get("last_cat") == cat:
        last_page = h.get("last_page", 1)

    print(f"\n  جاري جلب أفلام: {name} (من الصفحة {last_page})")
    movies = scrape(slug, pages=3, start_page=last_page)

    if not movies:
        print("  لا توجد أفلام جديدة.")
        return

    new_movies = []
    for m in movies:
        if m["vid"] not in h["downloaded"]:
            if not find_existing_file(m["title"], name):
                new_movies.append(m)

    if not new_movies:
        print(f"  جميع الأفلام محمّلة مسبقاً!")
        print(f"  آخر صفحة: {last_page}")
        return

    print(f"  أفلام جديدة: {len(new_movies)} (محمّلة مسبقاً: {len(movies) - len(new_movies)})")

    for i, m in enumerate(new_movies[:limit], 1):
        if i > limit:
            break

        print(f"\n  [{i}/{min(limit, len(new_movies))}] {m['title']} ({m['duration']})")

        if find_existing_file(m["title"], name):
            print(f"  موجود مسبقاً - تخطي")
            mark_downloaded(m["vid"])
            continue

        src = get_source(m["vid"])
        if not src:
            print(f"  لا يوجد مصدر - تخطي")
            continue

        folder = os.path.join("downloads", name)
        os.makedirs(folder, exist_ok=True)
        out = os.path.join(folder, safe(m["title"]) + ".mp4")

        print(f"  المصدر: {src['type'].upper()}")
        ok = download(src["url"], out, src["type"])

        if ok and os.path.exists(out) and os.path.getsize(out) > 1024 * 1024:
            mb = os.path.getsize(out) / 1024 / 1024
            print(f"  تم! {mb:.1f} MB")
            mark_downloaded(m["vid"])
        else:
            if os.path.exists(out):
                os.remove(out)
            print(f"  فشل")

        time.sleep(1)

    h = load_history()
    h["last_cat"] = cat
    h["last_page"] = last_page + 3
    save_history(h)

    print(f"\n  انتهى! آخر صفحة: {h['last_page']}")


def search_and_download(query, limit=0):
    print(f"\n  جاري البحث: {query}...")
    movies = search(query)

    if not movies:
        print("  لا توجد نتائج.")
        return

    h = load_history()
    new_movies = [m for m in movies if m["vid"] not in h["downloaded"]]

    print(f"\n  نتائج: {len(movies)} | جديد: {len(new_movies)} | محمل: {len(movies) - len(new_movies)}")

    for i, m in enumerate(new_movies[:30], 1):
        status = "✓" if m["vid"] in h["downloaded"] else " "
        exists = find_existing_file(m["title"])
        if exists:
            status = "✓"
        print(f"  {i:>3}. [{status}] {m['title'][:50]:<50} | {m['duration']}")

    if not new_movies:
        print("\n  جميع النتائج محمّلة مسبقاً.")
        return

    sel = input(f"\n  اختر أرقام (1-{min(len(new_movies), 30)}) أو Enter للتحميل التلقائي: ").strip()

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

    print(f"\n  تحميل {len(chosen)} فيلم...")

    for i, m in enumerate(chosen, 1):
        print(f"\n  [{i}/{len(chosen)}] {m['title']}")

        if find_existing_file(m["title"]):
            print(f"  موجود مسبقاً")
            mark_downloaded(m["vid"])
            continue

        src = get_source(m["vid"])
        if not src:
            print(f"  لا يوجد مصدر")
            continue

        os.makedirs("downloads", exist_ok=True)
        out = os.path.join("downloads", safe(m["title"]) + ".mp4")

        ok = download(src["url"], out, src["type"])
        if ok and os.path.exists(out):
            mb = os.path.getsize(out) / 1024 / 1024
            print(f"  تم! {mb:.1f} MB")
            mark_downloaded(m["vid"])
        else:
            print(f"  فشل")

        time.sleep(1)


def show_status():
    h = load_history()
    downloaded = len(h["downloaded"])
    last_cat = h.get("last_cat", "لا يوجد")
    last_page = h.get("last_page", 1)

    files = globmod.glob("downloads/**/*.mp4", recursive=True)
    total_size = sum(os.path.getsize(f) for f in files) / 1024 / 1024 / 1024

    print(f"\n  --- الحالة ---")
    print(f"  أفلام محمّلة: {downloaded}")
    print(f"  ملفات في الديسك: {len(files)} ({total_size:.2f} GB)")
    print(f"  آخر تصنيف: {last_cat}")
    print(f"  آخر صفحة: {last_page}")

    if files:
        print(f"\n  المجلدات:")
        dirs = {}
        for f in files:
            d = os.path.dirname(f)
            if d not in dirs:
                dirs[d] = 0
            dirs[d] += 1
        for d, count in sorted(dirs.items()):
            print(f"    {d}: {count} ملف")


def main():
    if len(sys.argv) < 2:
        print("""
  QFilm Downloader

  الأوامر:
    python run.py auto [تصنيف] [عدد]     - تحميل تلقائي (يكمّل من حيث توقف)
    python run.py search [كلمة]          - بحث وتحميل
    python run.py dl [رابط] [اسم]       - تحميل فيلم واحد
    python run.py resume                 - استئناف آخر تصنيف
    python run.py status                 - عرض الحالة
    python run.py reset                  - مسح السجل

  التصنيفات:
    1=اجنبي  2=عربي  3=2026  4=اكشن  5=دراما  6=كوميدي
    7=رعب  8=خيال  9=حروب  10=تركي  11=انمي  12=اثارة
    13=هندي  14=اسيوي  15=مغامرات  16=فانتازيا  17=جريمة  18=رومانسي

  أمثلة:
    python run.py auto 1 10        - تحميل 10 أفلام أجنبي (يكمّل من حيث وقف)
    python run.py auto 3 20        - تحميل 20 فيلم 2026
    python run.py resume           - استئناف آخر تصنيف
    python run.py search "spider man" - بحث عن سبايدر مان
    python run.py search "the last of us" - بحث عن مسلسل
""")
        return

    cmd = sys.argv[1]

    if cmd == "auto":
        cat = sys.argv[2] if len(sys.argv) > 2 else "1"
        limit = int(sys.argv[3]) if len(sys.argv) > 3 else 10
        auto_download(cat, limit)

    elif cmd == "resume":
        h = load_history()
        cat = h.get("last_cat", "")
        if cat and cat in CATEGORIES:
            print(f"  استئناف: {CATEGORIES[cat][1]}")
            auto_download(cat, 10)
        else:
            print("  لا يوجد تصنيف سابق. استخدم: python run.py auto 1 10")

    elif cmd == "search":
        query = " ".join(sys.argv[2:])
        if query:
            search_and_download(query)
        else:
            print("  اكتب كلمة البحث")

    elif cmd == "dl":
        url = sys.argv[2] if len(sys.argv) > 2 else ""
        vid_m = re.search(r"vid=([a-f0-9]+)", url)
        if not vid_m:
            print("  رابط غير صحيح")
            return
        vid = vid_m.group(1)
        title = sys.argv[3] if len(sys.argv) > 3 else vid

        if is_downloaded(vid):
            print(f"  محمّل مسبقاً!")
            return

        print(f"  جاري تحميل {title}...")
        src = get_source(vid)
        if not src:
            print("  لا يوجد مصدر")
            return

        os.makedirs("downloads", exist_ok=True)
        out = os.path.join("downloads", safe(title) + ".mp4")
        ok = download(src["url"], out, src["type"])
        if ok:
            mb = os.path.getsize(out) / 1024 / 1024
            print(f"  تم! {mb:.1f} MB → {out}")
            mark_downloaded(vid)
        else:
            print("  فشل")

    elif cmd == "status":
        show_status()

    elif cmd == "reset":
        save_history({"downloaded": [], "last_cat": "", "last_page": 1})
        print("  تم مسح السجل")

    else:
        print(f"  أمر غير معروف: {cmd}")


if __name__ == "__main__":
    main()
