import requests
from bs4 import BeautifulSoup
import re
import json
from urllib.parse import urljoin


class QFilmScraper:
    def __init__(self):
        self.base_url = "https://a.qfilm.tv"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept-Language": "ar,en;q=0.9",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }

    def get_page(self, url):
        try:
            response = requests.get(url, headers=self.headers, timeout=15)
            response.raise_for_status()
            response.encoding = "utf-8"
            return response.text
        except requests.RequestException as e:
            print(f"خطأ في الاتصال: {e}")
            return None

    def extract_movie_info(self, url):
        html = self.get_page(url)
        if not html:
            return None

        soup = BeautifulSoup(html, "html.parser")
        info = {"url": url}

        title_tag = soup.find("title")
        if title_tag:
            raw = title_tag.get_text(strip=True)
            match = re.search(r"فيلم\s+(.+?)\s+\d{4}", raw)
            info["title"] = match.group(1) if match else raw

        h1 = soup.find("h1")
        if h1:
            info["full_title"] = h1.get_text(strip=True)

        year_match = re.search(r"(\d{4})", info.get("full_title", "") or info.get("title", ""))
        if year_match:
            info["year"] = year_match.group(1)

        duration_tag = soup.find("span", class_=re.compile(r"duration|time", re.I))
        if not duration_tag:
            duration_tag = soup.find(text=re.compile(r"\d{1,2}:\d{2}:\d{2}"))
        if duration_tag:
            info["duration"] = duration_tag.get_text(strip=True) if hasattr(duration_tag, "get_text") else duration_tag.strip()

        desc_tag = soup.find("div", class_=re.compile(r"story|desc|content", re.I))
        if not desc_tag:
            desc_tag = soup.find("p")
        if desc_tag:
            info["description"] = desc_tag.get_text(strip=True)

        quality_tags = soup.find_all(text=re.compile(r"HD|720p|1080p|Blu-?ray|CAM|WEB-?DL", re.I))
        if quality_tags:
            info["quality"] = list(set(q.strip() for q in quality_tags))[:5]

        genre_links = soup.find_all("a", href=re.compile(r"/genre/|/category/"))
        if genre_links:
            info["genres"] = list(set(a.get_text(strip=True) for a in genre_links))

        img = soup.find("img", class_=re.compile(r"poster|thumb|cover", re.I))
        if not img:
            img = soup.find("meta", property="og:image")
        if img:
            info["poster"] = img.get("src") or img.get("content")

        video_tag = soup.find("video") or soup.find("source", type=re.compile(r"video"))
        if video_tag:
            info["video_url"] = video_tag.get("src")

        iframes = soup.find_all("iframe", src=True)
        if iframes:
            info["iframe_urls"] = [iframe["src"] for iframe in iframes]

        links = soup.find_all("a", href=re.compile(r"download|تحميل", re.I))
        if links:
            info["download_links"] = [
                {"text": a.get_text(strip=True), "url": a["href"]}
                for a in links
            ]

        return info

    def display_info(self, info):
        if not info:
            print("لم يتم العثور على معلومات.")
            return

        print("\n" + "=" * 50)
        print("       معلومات الفيلم")
        print("=" * 50)

        for key, value in info.items():
            if isinstance(value, list):
                value = ", ".join(str(v) for v in value)
            if isinstance(value, dict):
                value = json.dumps(value, ensure_ascii=False, indent=2)
            label = {
                "url": "الرابط",
                "title": "الاسم",
                "full_title": "الاسم الكامل",
                "year": "السنة",
                "duration": "المدة",
                "description": "القصة",
                "quality": "الجودة",
                "genres": "التصنيفات",
                "poster": "البوستر",
                "video_url": "رابط الفيديو",
                "iframe_urls": "روابط iframe",
                "download_links": "روابط التحميل",
            }.get(key, key)
            print(f"\n  {label}:")
            print(f"  {value}")

        print("\n" + "=" * 50)


def extract_vid_from_url(url):
    match = re.search(r"vid=([a-f0-9]+)", url)
    return match.group(1) if match else None


if __name__ == "__main__":
    scraper = QFilmScraper()

    url = input("أدخل رابط الفيلم (أو اضغط Enter لرابط Warfare 2025): ").strip()
    if not url:
        url = "https://a.qfilm.tv/watch.php?vid=80e4bc32d"

    vid = extract_vid_from_url(url)
    if vid:
        print(f"\n  معرّف الفيديو: {vid}")

    print("\n  جاري استخراج المعلومات...")
    movie_info = scraper.extract_movie_info(url)

    if movie_info:
        scraper.display_info(movie_info)

        with open("movie_info.json", "w", encoding="utf-8") as f:
            json.dump(movie_info, f, ensure_ascii=False, indent=2)
        print("\n  تم حفظ المعلومات في: movie_info.json")
    else:
        print("  فشل في استخراج المعلومات.")
