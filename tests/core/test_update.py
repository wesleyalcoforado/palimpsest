import json
import threading
import http.server
from functools import partial

import pytest

from palimpsest.core import update

V = update.parse_version


def _body(tag="v0.2.0", url="https://github.com/o/r/releases/tag/v0.2.0"):
    return json.dumps({"tag_name": tag, "html_url": url})


def test_parse_version():
    assert V("v1.2.3") == V("1.2.3") == (1, 2, 3)
    assert V("1.2") is None and V("1.2.3-beta") is None and V("") is None and V("x.y.z") is None
    assert V("0.10.0") > V("0.9.9")                     # numbers, not text


def test_new_uptodate_and_failed():
    assert update.evaluate((0, 1, 0), _body()).kind == "new"
    assert update.evaluate((0, 2, 0), _body()).kind == "uptodate"
    assert update.evaluate((0, 3, 0), _body()).kind == "uptodate"
    for bad in (None, "", "not json", "{}", _body(url="http://insecure/x"), _body(tag="nightly")):
        assert update.evaluate((0, 1, 0), bad).kind == "failed"


def test_notice_rules():
    new = update.evaluate((0, 1, 0), _body())
    assert update.notice(new, None, manual=False).kind == "show"
    assert update.notice(new, (0, 2, 0), manual=False).kind == "nothing"      # skipped
    assert update.notice(new, (0, 2, 0), manual=True).kind == "show"           # manual ignores the skip
    assert update.notice(new, (0, 1, 5), manual=False).kind == "show"          # a still newer version comes back
    up, fail = update.Check("uptodate"), update.Check("failed")
    assert update.notice(up, None, False).kind == "nothing" and update.notice(up, None, True).kind == "uptodate"
    assert update.notice(fail, None, False).kind == "nothing" and update.notice(fail, None, True).kind == "failed"


def test_due():
    assert update.due(None, 1000)
    assert not update.due(1000, 1000 + 3600)
    assert update.due(1000, 1000 + update.INTERVAL_SECS)
    assert update.due(5000, 1000)                       # a clock that went backwards must not silence the check forever


@pytest.fixture
def server(tmp_path):
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    handler.log_message = lambda *a, **k: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield tmp_path, f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def test_fetch_and_run_against_a_local_server(server, monkeypatch):
    root, url = server
    (root / "latest").write_text(_body())
    assert update.fetch(url + "/latest", "0.1.0") == _body()
    assert update.fetch(url + "/missing", "0.1.0") is None             # 404
    monkeypatch.setenv(update.ENV_URL, url + "/latest")
    check, notice = update.run((0, 1, 0), None, manual=False)
    assert check.kind == "new" and notice.kind == "show" and notice.release.url.startswith("https://")


def test_fetch_without_network_returns_none():
    assert update.fetch("http://127.0.0.1:1/x", "0.1.0") is None


def test_endpoint_override(monkeypatch):
    assert update.endpoint() == update.API_URL and "wesleyalcoforado/palimpsest" in update.API_URL
    monkeypatch.setenv(update.ENV_URL, "http://x/y")
    assert update.endpoint() == "http://x/y"
