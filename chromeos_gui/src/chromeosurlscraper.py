import json, threading, urllib.request, urllib.error
from pathlib import Path

URLS = [
    "https://raw.githubusercontent.com/MercuryWorkshop/chromeos-releases-data/main/data.json",
    "https://cdn.jsdelivr.net/gh/MercuryWorkshop/chromeos-releases-data/data.json",  # fallback, can lag
]
CACHE = Path.home() / ".cache" / "usb_flasher" / "data.json"
ETAG = CACHE.with_suffix(".etag")
INTERVAL = 600  # 10 minutes


class ReleaseData:
    def __init__(self, on_update=None):
        self.data = None
        self.on_update = on_update      # called with new data after a change
        self._stop = threading.Event()
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        if CACHE.exists():              # works offline from last good copy
            try:
                self.data = json.loads(CACHE.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                pass

    def fetch_once(self):
        for url in URLS:
            req = urllib.request.Request(url, headers={"User-Agent": "usb-flasher"})
            if ETAG.exists() and "raw.githubusercontent" in url:
                req.add_header("If-None-Match", ETAG.read_text())
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    body = r.read()
                    etag = r.headers.get("ETag")
            except urllib.error.HTTPError as e:
                if e.code == 304:       # unchanged
                    return False
                continue
            except OSError:
                continue
            new = json.loads(body)      # validate before overwriting cache
            tmp = CACHE.with_suffix(".tmp")
            tmp.write_bytes(body)
            tmp.replace(CACHE)          # atomic swap
            if etag:
                ETAG.write_text(etag)
            changed = new != self.data
            self.data = new
            if changed and self.on_update:
                self.on_update(new)
            return changed
        return False

    def _loop(self):
        while True:
            try:
                self.fetch_once()
            except Exception as e:      # never let the thread die
                print("release fetch failed:", e)
            if self._stop.wait(INTERVAL):
                return

    def start(self):
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self):
        self._stop.set()