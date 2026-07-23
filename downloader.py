import requests
from bs4 import BeautifulSoup
import re
import os
import sys
import json
import subprocess
import time
from urllib.parse import urlparse, unquote


HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept-Language": "ar,en;q=0.9",
    "Referer": "https://a.qfilm.tv/",
}


def get_page(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=20)
        r.raise_for_status()
        return r.text
    except Exception as e:
        print(f"  [!] خطأ في جلب الصفحة: {e}")
        return None


def extract_vid(url):
    m = re.search(r"vid=([a-f0-9]+)", url)
    return m.group(1) if m else None


def get_server_urls(vid):
    embed_url = f"https://a.qfilm.tv/embed.php?vid={vid}"
    html = get_page(embed_url)
    if not html:
        return []
    soup = BeautifulSoup(html, "html.parser")
    select = soup.find("select", id="server-select")
    if not select:
        return []
    options = select.find_all("option")
    servers = []
    for i, opt in enumerate(options, 1):
        val = opt.get("value", "")
        label = opt.get_text(strip=True) or f"سيرفر {i}"
        if val:
            servers.append({"label": label, "url": val})
    return servers


def extract_hls_url(html):
    patterns = [
        r'file\s*:\s*["\']([^"\']+\.m3u8[^"\']*)',
        r'source\s*:\s*["\']([^"\']+\.m3u8[^"\']*)',
        r'(https?://[^"\']+\.m3u8[^"\'&]*)',
    ]
    for pat in patterns:
        m = re.search(pat, html)
        if m:
            return m.group(1)
    return None


def extract_mp4_urls(html):
    urls = re.findall(
        r'(https?://[^"\'\s]+\.mp4(?:\?[^"\'\s]*)?)', html
    )
    return list(dict.fromkeys(urls))


def analyze_server(server_url):
    html = get_page(server_url)
    if not html:
        return {"hls": None, "mp4": []}

    domain = urlparse(server_url).hostname or ""
    result = {"hls": None, "mp4": [], "domain": domain}

    hls = extract_hls_url(html)
    if hls:
        result["hls"] = hls

    mp4s = extract_mp4_urls(html)
    if mp4s:
        result["mp4"] = mp4s

    return result


def download_hls(url, output_path):
    print(f"\n  [*] جاري التحميل عبر ffmpeg (HLS)...")
    cmd = [
        "ffmpeg", "-y",
        "-headers", f"User-Agent: {HEADERS['User-Agent']}\r\n"
                    f"Referer: {HEADERS['Referer']}\r\n",
        "-i", url,
        "-c", "copy",
        "-bsf:a", "aac_adtstoasc",
        output_path,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode == 0:
            size = os.path.getsize(output_path)
            print(f"  [✓] تم التحميل بنجاح! ({size / (1024*1024):.1f} MB)")
            return True
        else:
            print(f"  [!] خطأ ffmpeg: {proc.stderr[-500:]}")
            return False
    except FileNotFoundError:
        print("  [!] ffmpeg غير مثبت. جرب تثبيته أو استخدام رابط MP4.")
        return False


def download_mp4(url, output_path):
    print(f"\n  [*] جاري التحميل (MP4)...")
    try:
        r = requests.get(url, headers=HEADERS, stream=True, timeout=30)
        r.raise_for_status()
        total = int(r.headers.get("content-length", 0))
        downloaded = 0
        start = time.time()

        with open(output_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)
                    downloaded += len(chunk)
                    elapsed = time.time() - start
                    speed = downloaded / elapsed if elapsed > 0 else 0
                    if total:
                        pct = (downloaded / total) * 100
                        mb_done = downloaded / (1024 * 1024)
                        mb_total = total / (1024 * 1024)
                        speed_mb = speed / (1024 * 1024)
                        print(f"\r  [{pct:5.1f}%] {mb_done:.1f}/{mb_total:.1f} MB "
                              f"| {speed_mb:.1f} MB/s", end="", flush=True)
                    else:
                        mb_done = downloaded / (1024 * 1024)
                        print(f"\r  [{mb_done:.1f} MB] تم التحميل", end="", flush=True)

        print()
        size = os.path.getsize(output_path)
        print(f"  [✓] تم التحميل بنجاح! ({size / (1024*1024):.1f} MB)")
        return True
    except Exception as e:
        print(f"\n  [!] خطأ في التحميل: {e}")
        return False


def get_safe_filename(title):
    title = re.sub(r"[\\/:*?\"<>|]", "", title)
    title = re.sub(r"\s+", " ", title).strip()
    return title[:100]


def select_from_list(items, prompt="اختر"):
    print(f"\n  {prompt}:")
    for i, item in enumerate(items, 1):
        print(f"    {i}. {item}")
    while True:
        try:
            choice = int(input(f"\n  رقم الخيار (1-{len(items)}): ").strip())
            if 1 <= choice <= len(items):
                return choice - 1
        except (ValueError, EOFError):
            pass
        print("  [!] اختيار غير صحيح")


def main():
    print("=" * 55)
    print("    مُحمِّل أفلام QFilm TV")
    print("=" * 55)

    url = input("\n  أدخل رابط الفيلم: ").strip()
    if not url:
        url = "https://a.qfilm.tv/watch.php?vid=80e4bc32d"
        print(f"  (استخدام الرابط الافتراضي: {url})")

    vid = extract_vid(url)
    if not vid:
        print("  [!] لم يتم العثور على معرّف الفيديو في الرابط.")
        sys.exit(1)

    print(f"\n  معرّف الفيديو: {vid}")
    print("  جاري استخراج السيرفرات...")

    servers = get_server_urls(vid)
    if not servers:
        print("  [!] لم يتم العثور على سيرفرات.")
        sys.exit(1)

    print(f"  تم العثور على {len(servers)} سيرفرات.\n")

    download_options = []

    for srv in servers:
        print(f"  تحليل {srv['label']} ({urlparse(srv['url']).hostname})...")
        info = analyze_server(srv["url"])

        if info["mp4"]:
            for link in info["mp4"]:
                domain = info["domain"]
                label_q = unquote(link).split("/")[-1][:40]
                download_options.append({
                    "label": f"{srv['label']} | MP4 | {domain}",
                    "type": "mp4",
                    "url": link,
                })

        if info["hls"]:
            download_options.append({
                "label": f"{srv['label']} | HLS | {info['domain']}",
                "type": "hls",
                "url": info["hls"],
            })

    if not download_options:
        print("\n  [!] لم يتم العثور على روابط تحميل.")
        print("  يمكنك استخدام yt-dlp مباشرة:")
        print(f"    yt-dlp {servers[0]['url']}")
        sys.exit(1)

    print("\n" + "=" * 55)
    print("  روابط التحميل المتاحة:")
    print("=" * 55)

    for i, opt in enumerate(download_options, 1):
        print(f"    {i}. [{opt['type'].upper()}] {opt['label']}")

    choice = select_from_list(
        [o["label"] for o in download_options],
        "اختر رابط التحميل"
    )

    selected = download_options[choice]

    title_input = input("\n  اسم الفيلم (أو Enter للتلقائي): ").strip()
    if not title_input:
        title_input = "Warfare_2025"

    filename = get_safe_filename(title_input)
    ext = ".mp4"
    output_path = filename + ext

    counter = 1
    while os.path.exists(output_path):
        output_path = f"{filename}_{counter}{ext}"
        counter += 1

    print(f"\n  ملف الإخراج: {output_path}")
    print(f"  نوع الرابط: {selected['type'].upper()}")

    success = False
    if selected["type"] == "hls":
        success = download_hls(selected["url"], output_path)
    else:
        success = download_mp4(selected["url"], output_path)

    if success:
        print(f"\n  انتهى! الملف محفوظ في: {os.path.abspath(output_path)}")
    else:
        print("\n  فشل التحميل.")
        print("  جرب يدوياً:")
        print(f"    yt-dlp -o '{output_path}' '{servers[0]['url']}'")


if __name__ == "__main__":
    main()
