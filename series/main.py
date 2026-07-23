import os
import sys
import time
import glob as globmod
from series.config import SITES, load_history, save_history, is_downloaded, safe, extract_series_name, prompt, get_project_root
from series.sources import search_viola, search_topcinema, get_series_episodes_viola, get_series_episodes_topcinma
from series.download import download_episode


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


def parse_episode_selection(sel, episodes):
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
    return [episodes[i] for i in idxs if 0 <= i < len(episodes)]


def show_episode_list(episodes, max_show=30):
    for i, ep in enumerate(episodes[:max_show], 1):
        status = "[x]" if is_downloaded(ep["vid"]) else "[ ]"
        print(f"  {i:>3}. {status} {ep['title'][:60]}")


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
    else:
        url = f"{site['base']}/series/?cat={slug}"

    from series.config import http_get
    from bs4 import BeautifulSoup
    import re

    html = http_get(url)
    if not html:
        print("  Failed to load page")
        return
    soup = BeautifulSoup(html, "html.parser")

    if site_key == "1":
        items = soup.select("ul.pm-ul-browse-videos li, ul#pm-grid li")
    else:
        items = soup.select(".Small--Box")

    results = []
    seen = set()

    for item in items:
        if site_key == "1":
            a = item.find("a", href=re.compile(r"watch\.php\?vid="))
            if not a:
                continue
            vid_m = re.search(r"vid=([a-f0-9]+)", a["href"])
            if not vid_m:
                continue
            vid = vid_m.group(1)
            if vid in seen:
                continue
            seen.add(vid)
            title_el = item.select_one("div.caption a") or item.find("a", title=True)
            title = title_el.get("title") or title_el.get_text(strip=True) if title_el else vid
            results.append({"vid": vid, "title": title, "url": a["href"]})
        else:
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
            show_episode_list(episodes)

            sel = prompt(f"  Select episodes (1-{len(episodes)}) or Enter for ALL")
            if not sel:
                chosen = episodes
            else:
                chosen = parse_episode_selection(sel, episodes)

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
            show_episode_list(episodes, max_show=50)

            sel = prompt(f"  Select episodes (e.g. 1,3,5-8) or Enter for ALL")
            if not sel:
                chosen = episodes
            else:
                chosen = parse_episode_selection(sel, episodes)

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

    sd = os.path.join(get_project_root(), "series_downloads")
    files = globmod.glob(os.path.join(sd, "**", "*.mp4"), recursive=True)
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
