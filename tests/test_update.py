import json

from apkit import update


def test_versions():
    assert update.parse_version("v0.2.0") == (0, 2, 0)
    assert update.is_newer("v0.10.0", "0.9.5") and not update.is_newer("v0.2.0", "0.2.0") and update.is_newer("1", "0.9")


def test_check_states():
    ok = lambda: (200, json.dumps({"tag_name": "v0.3.0", "html_url": "https://x/y"}))
    assert update.check("0.2.0", ok) == {"status": "newer", "code": 200, "tag": "v0.3.0", "url": "https://x/y"}
    assert update.check("0.3.0", ok)["status"] == "latest"
    assert update.check("0.2.0", lambda: (404, ""))["status"] == "unavailable"  # repositório privado
    assert update.check("0.2.0", lambda: (0, ""))["status"] == "unavailable"  # sem rede
    assert update.check("0.2.0", lambda: (200, "not json"))["status"] == "unavailable"
