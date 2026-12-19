import hashlib
import http.server
import threading
from functools import partial

import pytest

from palimpsest.core import weights


@pytest.fixture
def server(tmp_path):
    root = tmp_path / "remote"
    root.mkdir()
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
    handler.log_message = lambda *a, **k: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield root, f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def _mgr(tmp_path, url, payload=b"x" * 200_000, good=True):
    sha = hashlib.sha256(payload).hexdigest() if good else "0" * 64
    return weights.Manager(tmp_path / "w", url, manifest={"m.pt": {"sha256": sha, "size": len(payload)}})


def test_download_requires_ack(tmp_path, server):
    root, url = server
    (root / "m.pt").write_bytes(b"x" * 200_000)
    m = _mgr(tmp_path, url)
    assert m.acknowledged() is False
    with pytest.raises(weights.AckRequired):
        m.download("m.pt", lambda f: None, threading.Event())
    m.acknowledge()
    assert m.acknowledged() is True
    path = m.download("m.pt", lambda f: None, threading.Event())
    assert path.read_bytes() == b"x" * 200_000 and m.status("m.pt") == "ready"


def test_ack_persists_across_instances(tmp_path, server):
    _, url = server
    _mgr(tmp_path, url).acknowledge()
    assert _mgr(tmp_path, url).acknowledged() is True


def test_checksum_mismatch_deletes_part_and_raises(tmp_path, server):
    root, url = server
    (root / "m.pt").write_bytes(b"x" * 200_000)
    m = _mgr(tmp_path, url, good=False)
    m.acknowledge()
    with pytest.raises(weights.ChecksumMismatch):
        m.download("m.pt", lambda f: None, threading.Event())
    assert list((tmp_path / "w").glob("m.pt*")) == []
    assert m.status("m.pt") == "missing"


def test_cancel_leaves_no_final_file(tmp_path, server):
    root, url = server
    (root / "m.pt").write_bytes(b"x" * 5_000_000)
    m = _mgr(tmp_path, url, payload=b"x" * 5_000_000)
    m.acknowledge()
    cancel = threading.Event()

    def progress(f):
        cancel.set()

    with pytest.raises(weights.Cancelled):
        m.download("m.pt", progress, cancel)
    assert list((tmp_path / "w").glob("m.pt*")) == []


def test_import_file_verifies_hash(tmp_path):
    payload = b"hello" * 1000
    m = _mgr(tmp_path, "http://unused", payload=payload)
    good = tmp_path / "good.bin"
    good.write_bytes(payload)
    bad = tmp_path / "bad.bin"
    bad.write_bytes(b"nope")
    with pytest.raises(weights.ChecksumMismatch):
        m.import_file("m.pt", bad)
    assert m.status("m.pt") == "missing"
    assert m.import_file("m.pt", good).read_bytes() == payload
    assert m.status("m.pt") == "ready"


def test_source_url_configurable(tmp_path, server):
    root, url = server
    (root / "m.pt").write_bytes(b"x" * 200_000)
    m = _mgr(tmp_path, "http://127.0.0.1:1")      # dead source
    m.acknowledge()
    with pytest.raises(Exception):
        m.download("m.pt", lambda f: None, threading.Event())
    m.source_base_url = url                         # user points to another source
    assert m.download("m.pt", lambda f: None, threading.Event()).exists()


def test_real_manifest_lists_the_single_checkpoint():
    m = weights.Manager.default_manifest()
    assert set(m) == {weights.FILENAME}
    assert all(len(v["sha256"]) == 64 for v in m.values())


def _catalog(root, files, schema=1):
    import json
    (root / "weights.json").write_text(json.dumps({"schema": schema, "files": files}))


def _cat_mgr(tmp_path, root_url, payload=b"x" * 200_000, good=True):
    sha = hashlib.sha256(payload).hexdigest() if good else "0" * 64
    return weights.Manager(tmp_path / "w", manifest={"m.pt": {"sha256": sha, "size": len(payload)}},
                           catalog_url=root_url + "/weights.json")


def test_catalog_tells_where_to_download_from(tmp_path, server):
    root, url = server
    (root / "m.pt").write_bytes(b"x" * 200_000)
    m = _cat_mgr(tmp_path, url)
    _catalog(root, {"m.pt": {"url": "https://example.test/m.pt"}, "other.pt": {"url": "https://x/y"}})
    assert m.fetch_catalog() == {"m.pt": "https://example.test/m.pt"}    # unknown names are ignored
    assert m.url_for("m.pt") == "https://example.test/m.pt"


def test_catalog_ignores_plain_http_and_empty_addresses(tmp_path, server):
    root, url = server
    _catalog(root, {"m.pt": {"url": "http://insecure.test/m.pt"}})
    m = _cat_mgr(tmp_path, url)
    assert m.fetch_catalog() == {}
    with pytest.raises(weights.NotPublished):
        m.url_for("m.pt")
    _catalog(root, {"m.pt": {"url": ""}})
    with pytest.raises(weights.NotPublished):
        _cat_mgr(tmp_path, url).url_for("m.pt")


def test_catalog_with_an_unknown_schema_is_not_used(tmp_path, server):
    root, url = server
    _catalog(root, {"m.pt": {"url": "https://example.test/m.pt"}}, schema=99)
    with pytest.raises(weights.CatalogUnavailable):
        _cat_mgr(tmp_path, url).fetch_catalog()


def test_last_good_catalog_is_used_when_offline(tmp_path, server):
    root, url = server
    _catalog(root, {"m.pt": {"url": "https://example.test/m.pt"}})
    assert _cat_mgr(tmp_path, url).fetch_catalog()
    offline = weights.Manager(tmp_path / "w", manifest={"m.pt": {"sha256": "0" * 64, "size": 1}},
                              catalog_url="http://127.0.0.1:1/weights.json")
    assert offline.url_for("m.pt") == "https://example.test/m.pt"


def test_without_network_or_copy_the_error_is_clear(tmp_path):
    m = weights.Manager(tmp_path / "w", manifest={"m.pt": {"sha256": "0" * 64, "size": 1}},
                        catalog_url="http://127.0.0.1:1/weights.json")
    m.acknowledge()
    with pytest.raises(weights.CatalogUnavailable):
        m.download("m.pt", lambda f: None, threading.Event())


def test_download_through_the_catalog_still_checks_the_pinned_sha(tmp_path, server):
    """The catalog says where; only the bundled manifest says what the file must be."""
    root, url = server
    (root / "m.pt").write_bytes(b"x" * 200_000)
    _catalog(root, {"m.pt": {"url": "https://example.test/m.pt", "sha256": hashlib.sha256(b"x" * 200_000).hexdigest()}})
    m = _cat_mgr(tmp_path, url, good=False)           # manifest pins a different sha
    m.acknowledge()
    m.source_base_url = url                           # fetch the bytes from the local server
    with pytest.raises(weights.ChecksumMismatch):
        m.download("m.pt", lambda f: None, threading.Event())


def test_shipped_catalog_matches_the_bundled_manifest():
    import json
    from pathlib import Path
    data = json.loads((Path(__file__).parents[2] / "weights.json").read_text(encoding="utf-8"))
    assert data["schema"] == weights.CATALOG_SCHEMA
    assert set(data["files"]) == set(weights.Manager.default_manifest())
    assert all(v["url"] == "" or v["url"].startswith("https://") for v in data["files"].values())


# ---- the neural pack ---------------------------------------------------------------------------
import json  # noqa: E402
import os  # noqa: E402
import stat  # noqa: E402
import zipfile  # noqa: E402


def _pack_zip(path, *, wrap="neural_pack", extra=None):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(f"{wrap}/torch/__init__.py", "")
        info = zipfile.ZipInfo(f"{wrap}/bin/tool")
        info.external_attr = (stat.S_IFREG | 0o755) << 16
        z.writestr(info, "#!/bin/sh\n")
        link = zipfile.ZipInfo(f"{wrap}/lib/libx.dylib")
        link.external_attr = (stat.S_IFLNK | 0o755) << 16
        z.writestr(link, "libx.1.dylib")
        z.writestr(f"{wrap}/lib/libx.1.dylib", "bits")
        for name, data in (extra or {}).items():
            z.writestr(name, data)


def _pack_mgr(tmp_path, root, url, sha):
    (root / "weights.json").write_text(json.dumps({"schema": 1, "files": {}, "pack": {
        weights.platform_key(): {"url": "https://example.test/pack.zip", "sha256": sha, "size": 1}}}))
    m = weights.Manager(tmp_path / "w", manifest={}, catalog_url=url + "/weights.json", pack_dir=tmp_path / "pack")
    m.acknowledge()
    return m


def _serve_pack(monkeypatch, zip_path):
    import io
    import urllib.request as ur
    real = ur.urlopen

    class R(io.BufferedReader):
        headers = {}
        def __enter__(self): return self
        def __exit__(self, *a): self.close()
    monkeypatch.setattr(weights.urllib.request, "urlopen",
                        lambda u, timeout=30: R(open(zip_path, "rb", buffering=0)) if str(u).endswith("pack.zip") else real(u, timeout=timeout))


def test_pack_downloads_verifies_and_unpacks(tmp_path, server, monkeypatch):
    root, url = server
    z = tmp_path / "pack.zip"
    _pack_zip(z)
    m = _pack_mgr(tmp_path, root, url, hashlib.sha256(z.read_bytes()).hexdigest())
    _serve_pack(monkeypatch, z)
    assert m.pack_status() == "missing"
    m.download_pack(lambda f: None, threading.Event())
    pack = tmp_path / "pack"
    assert m.pack_status() == "ready" and (pack / "torch" / "__init__.py").is_file()   # the wrapping folder is flattened
    if os.name != "nt":
        assert os.access(pack / "bin" / "tool", os.X_OK)                                  # executable bit kept
        assert (pack / "lib" / "libx.dylib").is_symlink()                                 # symlink kept
    assert not list((tmp_path / "w").glob("*.part")) and not (tmp_path / "pack.tmp").exists()


def test_pack_with_a_wrong_sha_is_rejected_and_nothing_is_left(tmp_path, server, monkeypatch):
    root, url = server
    z = tmp_path / "pack.zip"
    _pack_zip(z)
    m = _pack_mgr(tmp_path, root, url, "0" * 64)
    _serve_pack(monkeypatch, z)
    with pytest.raises(weights.ChecksumMismatch):
        m.download_pack(lambda f: None, threading.Event())
    assert m.pack_status() == "missing" and not (tmp_path / "pack").exists()
    assert not list((tmp_path / "w").glob("*.part"))


def test_pack_archive_cannot_escape_its_folder(tmp_path, server, monkeypatch):
    root, url = server
    z = tmp_path / "pack.zip"
    _pack_zip(z, extra={"../evil.txt": "x"})
    m = _pack_mgr(tmp_path, root, url, hashlib.sha256(z.read_bytes()).hexdigest())
    _serve_pack(monkeypatch, z)
    with pytest.raises(weights.ChecksumMismatch):
        m.download_pack(lambda f: None, threading.Event())
    assert not (tmp_path / "evil.txt").exists() and not (tmp_path / "pack").exists()


def test_pack_not_in_the_catalog_for_this_system(tmp_path, server):
    root, url = server
    (root / "weights.json").write_text(json.dumps({"schema": 1, "files": {}, "pack": {}}))
    m = weights.Manager(tmp_path / "w", manifest={}, catalog_url=url + "/weights.json", pack_dir=tmp_path / "pack")
    m.acknowledge()
    with pytest.raises(weights.NotPublished):
        m.download_pack(lambda f: None, threading.Event())


def test_running_from_source_needs_no_pack(tmp_path):
    assert weights.Manager(tmp_path / "w", manifest={}).pack_status() == "ready"
