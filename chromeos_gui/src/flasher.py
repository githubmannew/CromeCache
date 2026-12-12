import json, os, platform, plistlib, subprocess, urllib.request, zipfile
from pathlib import Path
from urllib.parse import urlparse

OS, CH = platform.system(), 4 << 20
SH = 'd=$1; shift; for p; do umount "$p" 2>/dev/null; done; exec dd of="$d" bs=4M conv=fsync status=none'
CACHE = Path.home() / ".cache" / "usb_flasher"


def run(*a):
    return subprocess.run(a, capture_output=True, check=True).stdout


def list_drives():
    """USB-attached disks (sticks and USB NVMe enclosures): [{id, name, size}]"""
    if OS == "Linux":
        ds = json.loads(run("lsblk", "-Jbd", "-o", "PATH,SIZE,MODEL,TRAN,TYPE"))["blockdevices"]
        return [dict(id=d["path"], name=(d["model"] or "USB drive").strip(), size=int(d["size"]))
                for d in ds if d["tran"] == "usb" and d["type"] == "disk" and int(d["size"] or 0)]
    if OS == "Windows":
        out = run("powershell", "-NoProfile", "-Command",
                  "ConvertTo-Json -InputObject @(Get-Disk | Where BusType -eq USB | Select Number,FriendlyName,Size)")
        return [dict(id=rf"\\.\PhysicalDrive{d['Number']}", name=d["FriendlyName"], size=d["Size"])
                for d in json.loads(out or "[]") if d["Size"]]
    if OS == "Darwin":
        out = []
        for d in plistlib.loads(run("diskutil", "list", "-plist", "external", "physical"))["AllDisksAndPartitions"]:
            i = plistlib.loads(run("diskutil", "info", "-plist", d["DeviceIdentifier"]))
            if i.get("BusProtocol") == "USB":
                out.append(dict(id="/dev/" + d["DeviceIdentifier"], name=i.get("MediaName", "USB drive"), size=d["Size"]))
        return out
    return []


def _prepare(dev):
    """Unmount / release the drive so the raw write isn't blocked."""
    if OS == "Darwin":
        run("diskutil", "unmountDisk", dev)
    elif OS == "Windows":
        n = dev.split("PhysicalDrive")[1]
        subprocess.run(["diskpart"], input=f"select disk {n}\nclean\n", text=True, capture_output=True, check=True)


def flash(url, drive, progress):
    """Download (cached) the recovery zip and stream its .bin onto the drive. progress(stage, 0..1)"""
    CACHE.mkdir(parents=True, exist_ok=True)
    zp = CACHE / Path(urlparse(url).path).name
    if not zp.exists():
        tmp = zp.with_suffix(".part")
        with urllib.request.urlopen(url, timeout=30) as r, open(tmp, "wb") as f:
            total, done = int(r.headers.get("Content-Length") or 0), 0
            while b := r.read(CH):
                f.write(b)
                done += len(b)
                progress("Downloading...", done / total if total else 0)
        tmp.replace(zp)
    with zipfile.ZipFile(zp) as z:
        m = max(z.infolist(), key=lambda i: i.file_size)    # the .bin
        if m.file_size > drive["size"]:
            raise ValueError(f"Drive too small ({m.file_size / 1e9:.1f} GB image)")
        dev = drive["id"]
        if OS == "Linux":   # polkit password prompt; dd runs as root and we pipe the image into it
            parts = run("lsblk", "-lno", "PATH", dev).decode().split()
            p = subprocess.Popen(["pkexec", "sh", "-c", SH, "sh", dev, *parts],
                                 stdin=subprocess.PIPE, stderr=subprocess.PIPE)
            dst = p.stdin
        else:
            _prepare(dev)
            p, dst = None, open(dev.replace("/dev/disk", "/dev/rdisk"), "wb", buffering=0)
        try:
            with z.open(m) as src:
                done = 0
                while b := src.read(CH):
                    done += len(b)
                    if len(b) % 512:                        # raw devices need sector-aligned writes
                        b += b"\0" * (512 - len(b) % 512)
                    dst.write(b)
                    progress("Flashing... don't unplug", done / m.file_size)
            progress("Syncing...", 1)
            if p is None:
                os.fsync(dst.fileno())
        except (BrokenPipeError, OSError):                  # auth cancelled / dd died (checked below)
            if p is None:
                raise
        finally:
            try:
                dst.close()
            except (BrokenPipeError, OSError):
                pass
        if p and p.wait():
            raise RuntimeError(p.stderr.read().decode().strip() or "authentication failed or was cancelled")
