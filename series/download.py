import os
import time
import subprocess
import requests
from series.config import HEADERS, safe, is_downloaded, mark_downloaded, find_existing_file, get_project_root
from series.sources import get_source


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

    if src["type"] == "iframe":
        print(f"    Embedded player: {src['url'][:80]}")
        print("    Host requires a browser - download not possible via requests")
        print("    Try opening the URL in a browser to download manually")
        return False

    folder = os.path.join(get_project_root(), "series_downloads", safe(show_name))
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
