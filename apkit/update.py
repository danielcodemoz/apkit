"""Verificação opcional de actualizações (só corre se o utilizador a activar; nunca instala nada)."""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

REPO = "danielcodemoz/apkit"
API = "https://api.github.com/repos/%s/releases/latest" % REPO


def parse_version(v: str) -> tuple:
    nums = re.findall(r"\d+", v or "")
    return tuple(int(n) for n in nums[:3]) + (0,) * (3 - len(nums[:3]))


def is_newer(latest: str, current: str) -> bool:
    return parse_version(latest) > parse_version(current)


def fetch(url: str = API, timeout: float = 8.0) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "APKit-update-check", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except (urllib.error.URLError, OSError, TimeoutError):
        return 0, ""


def check(current: str, fetcher=fetch) -> dict:
    """-> {status: newer|latest|unavailable, tag, url}. `unavailable` = sem rede, repositório privado (404) ou limite de pedidos."""
    code, body = fetcher()
    if code != 200:
        return {"status": "unavailable", "code": code, "tag": "", "url": ""}
    try:
        d = json.loads(body)
    except ValueError:
        return {"status": "unavailable", "code": code, "tag": "", "url": ""}
    tag = str(d.get("tag_name", ""))
    url = str(d.get("html_url", ""))
    return {"status": "newer" if is_newer(tag, current) else "latest", "code": 200, "tag": tag, "url": url}
