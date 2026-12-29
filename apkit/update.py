"""Windows update channel. Release metadata and assets are public, independent of the source repo."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

REPO = "danielcodemoz/apkit-site"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
LIMIT = 256 * 1024 * 1024


def parse_version(v: str) -> tuple:
    nums = re.findall(r"\d+", v or "")
    return tuple(int(n) for n in nums[:3]) + (0,) * (3 - len(nums[:3]))


def is_newer(latest: str, current: str) -> bool:
    return parse_version(latest) > parse_version(current)


def trusted(url):
    parsed = urlsplit(url)
    return parsed.scheme == "https" and parsed.netloc in {
        "api.github.com", "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"
    }


class ReleaseRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not trusted(newurl):
            raise ValueError("Unexpected redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": "APKit-Windows"})
    return urllib.request.build_opener(ReleaseRedirect()).open(req, timeout=timeout)


def fetch():
    try:
        with _open(API, 10) as r:
            return r.status, r.read(1024 * 1024)
    except urllib.error.HTTPError as e:
        return e.code, b""
    except (ValueError, OSError):
        return 0, b""


def asset_url(version):
    if not re.fullmatch(r"\d{1,5}\.\d{1,5}\.\d{1,5}", version):
        raise ValueError("Invalid version")
    return f"https://github.com/{REPO}/releases/download/setup-v{version}/APKit-{version}-Setup-x64.exe"


def check(current: str, fetcher=fetch) -> dict:
    code, body = fetcher()
    unavailable = {"status": "unavailable", "code": code}
    if code != 200:
        return unavailable
    try:
        release = json.loads(body)
        if release["draft"] is not False or release["prerelease"] is not False:
            return unavailable
        tag = release["tag_name"]
        if not tag.startswith("setup-v"):
            return unavailable
        v = tag[7:]
        url = asset_url(v)
        if not is_newer(v, current):
            return {"status": "latest" if parse_version(v) == parse_version(current) else "ahead"}
        asset, = [a for a in release["assets"] if a["name"] == url.split("/")[-1]]
        size = asset["size"]
        if (asset["state"] != "uploaded" or asset["browser_download_url"] != url
                or not re.fullmatch("sha256:[a-f0-9]{64}", asset["digest"])
                or type(size) is not int or not 0 < size <= LIMIT):
            return unavailable
        return {"status": "newer", "tag": v, "sha": asset["digest"][7:], "size": size}
    except (ValueError, TypeError, KeyError, AttributeError):
        return unavailable


def download(info, progress, stop, opener=_open):
    url = asset_url(info["tag"])
    folder = Path(tempfile.mkdtemp(prefix="APKit-update-"))
    target = folder / url.split("/")[-1]
    digest = hashlib.sha256()
    size = 0
    shown = -1
    try:
        with opener(url, 30) as response, target.open("xb") as out:
            if response.status != 200 or not trusted(response.url):
                raise ValueError("Invalid response")
            while chunk := response.read(262144):
                size += len(chunk)
                if stop.is_set() or size > min(info["size"], LIMIT):
                    raise ValueError("Cancelled or too large")
                digest.update(chunk)
                out.write(chunk)
                percent = size * 100 // info["size"]
                if percent != shown:
                    progress(percent)
                    shown = percent
        if size != info["size"] or digest.hexdigest() != info["sha"]:
            raise ValueError("Invalid package")
        return target
    except Exception:
        target.unlink(missing_ok=True)
        folder.rmdir()
        raise


def launch(path, info):
    with path.open("rb") as handle:
        sha = hashlib.sha256()
        while chunk := handle.read(262144):
            sha.update(chunk)
        if sha.hexdigest() != info["sha"]:
            raise ValueError("Invalid installer")
        return subprocess.Popen([str(path)], cwd=str(path.parent), shell=False)
