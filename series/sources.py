import re
import requests
from bs4 import BeautifulSoup
from series.config import SITES, HEADERS, http_get, get_episode_number, prompt, extract_series_name


def get_source(site_key, vid):
    site = SITES[site_key]

    if site_key == "2":
        watch_url = vid if vid.startswith("http") else f"{site['base']}/{vid}"
        if "/watch/" not in watch_url and "/download/" not in watch_url:
            watch_url = watch_url.rstrip("/") + "/watch/"

        html = http_get(watch_url)
        if not html:
            return None
        soup = BeautifulSoup(html, "html.parser")

        iframe = soup.select_one("div.player--iframe iframe[src], iframe[src]")
        if iframe:
            embed_url = iframe.get("src", "")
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
                if "Embeds disabled" in embed_html or len(embed_html) < 1000:
                    return {"type": "iframe", "url": embed_url}

        data_id = None
        li = soup.select_one(".server--item.active, .server--item")
        if li:
            data_id = li.get("data-id")

        if data_id:
            ajax_url = site.get("ajax_url", "")
            if ajax_url:
                try:
                    r = requests.post(ajax_url, headers=HEADERS,
                                      data={"id": data_id, "i": "0"}, timeout=15)
                    if r.status_code == 200 and r.text.strip():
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
                                if "Embeds disabled" in embed_html or len(embed_html) < 1000:
                                    return {"type": "iframe", "url": embed_url}
                except Exception:
                    pass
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
        items = soup.select(".Small--Box")
        if not items:
            items = soup.select("article, .post, .entry")
        if not items:
            items = soup.select("a[href*='series'], a[href*='episode']")
        for item in items:
            a = item if item.name == "a" else item.find("a", href=True)
            if not a or not a.get("href"):
                continue
            href = a["href"]
            if href in seen:
                continue
            seen.add(href)
            title_el = item.select_one("span.title") or item.select_one(".Title") or item.find(["h2", "h3", "h4", ".entry-title", ".post-title"])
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

    allep_links = soup.select(".allepcont a[href]")
    if allep_links:
        for a in allep_links:
            href = a["href"]
            h2 = a.select_one(".ep-info h2, h2")
            title = h2.get_text(strip=True) if h2 else a.get_text(strip=True)
            if not title:
                title = href.split("/")[-2].replace("-", " ")
            episodes.append({"vid": href, "title": title, "url": href})
        episodes.sort(key=lambda x: get_episode_number(x["title"]))
        return episodes

    season_links = soup.select(".Small--Box.Season a[href], .allseasonss a[href]")
    season_urls = []
    seen = set()
    for a in season_links:
        href = a["href"]
        if href in seen:
            continue
        seen.add(href)
        title_el = a.select_one(".title, h3")
        title = title_el.get_text(strip=True) if title_el else a.get_text(strip=True)
        epnum = a.select_one(".epnum")
        epnum_text = epnum.get_text(strip=True) if epnum else ""
        season_urls.append({"href": href, "title": title, "epnum": epnum_text})

    if season_urls:
        if len(season_urls) > 1:
            print(f"  Found {len(season_urls)} season(s)")
            for i, s in enumerate(season_urls, 1):
                print(f"    {i}. {s['title'][:50]}")
            sel = prompt("  Select season number or Enter for latest")
            if sel:
                try:
                    si = int(sel) - 1
                    if 0 <= si < len(season_urls):
                        target = season_urls[si]
                    else:
                        target = season_urls[0]
                except ValueError:
                    target = season_urls[0]
            else:
                target = season_urls[0]
        else:
            target = season_urls[0]

        season_html = http_get(target["href"])
        if season_html:
            season_soup = BeautifulSoup(season_html, "html.parser")
            for a in season_soup.select(".allepcont a[href]"):
                href = a["href"]
                h2 = a.select_one(".ep-info h2, h2")
                title = h2.get_text(strip=True) if h2 else a.get_text(strip=True)
                if not title:
                    title = href.split("/")[-2].replace("-", " ")
                episodes.append({"vid": href, "title": title, "url": href})

        if not episodes and season_urls:
            first_ep = None
            if season_html:
                first_a = season_soup.select_one(".allepcont a[href]")
                if first_a:
                    first_ep = first_a["href"]
            if not first_ep:
                search_name = extract_series_name(target["title"])
                search_eps = search_topcinema_episodes(search_name)
                if search_eps:
                    episodes = search_eps

    if not episodes:
        title_el = soup.select_one("h1.post-title, h1")
        series_name = title_el.get_text(strip=True) if title_el else ""
        series_name = re.sub(r"\s*مترجم[ة]?\s*$", "", series_name).strip()
        series_name = re.sub(r"\s*مدبلج[ة]?\s*$", "", series_name).strip()
        if series_name:
            episodes = search_topcinema_episodes(series_name)

    episodes.sort(key=lambda x: get_episode_number(x["title"]))
    return episodes


def search_topcinema_episodes(series_name):
    episodes = []
    search_name = re.sub(r"\s*الموسم\s+\d+.*", "", series_name).strip()
    search_name = re.sub(r"\s*مسلسل\s+", "", search_name).strip()
    if not search_name:
        return episodes

    url = SITES["2"]["search_url"].format(query=requests.utils.quote(search_name), page=1)
    html = http_get(url)
    if not html:
        return episodes

    soup = BeautifulSoup(html, "html.parser")
    for box in soup.select(".Small--Box"):
        a = box if box.name == "a" else box.find("a", href=True)
        if not a:
            continue
        href = a.get("href", "")
        title_el = box.select_one(".title, h2, h3")
        title = title_el.get_text(strip=True) if title_el else a.get_text(strip=True)
        if not title or "الحلقة" not in title:
            continue
        name_match = extract_series_name(title)
        if search_name not in name_match and name_match not in search_name:
            clean_search = search_name.lower().replace(" ", "")
            clean_match = name_match.lower().replace(" ", "")
            if clean_search not in clean_match and clean_match not in clean_search:
                continue
        if href and href not in [e["vid"] for e in episodes]:
            episodes.append({"vid": href, "title": title, "url": href})

    return episodes
