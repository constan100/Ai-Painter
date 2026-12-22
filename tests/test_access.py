import json
import threading
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

import pytest

from painter_pipeline import studio
from painter_pipeline.access import Access


def test_direct_requests_are_never_gated_and_proxied_ones_are():
    access = Access(password="secret-pass")
    assert access.authorized({"Host": "127.0.0.1"})
    assert not access.authorized({"X-Forwarded-For": "1.2.3.4"})
    assert not access.authorized({"CF-Connecting-IP": "1.2.3.4"})
    assert Access().authorized({"X-Forwarded-For": "1.2.3.4"})  # no password set: nothing changes


def test_session_cookie_and_wrong_cookie():
    access = Access(password="secret-pass")
    good = {"X-Forwarded-For": "1.2.3.4", "Cookie": f"painter_session={access.session_value()}"}
    bad = {"X-Forwarded-For": "1.2.3.4", "Cookie": "painter_session=nope"}
    assert access.authorized(good) and not access.authorized(bad)


def test_password_check_locks_out_after_repeated_failures(monkeypatch):
    monkeypatch.setattr("painter_pipeline.access.time.sleep", lambda _s: None)
    access = Access(password="secret-pass")
    assert access.check_password("secret-pass", "a")[0]
    for _ in range(8):
        assert not access.check_password("wrong", "b")[0]
    assert "Too many" in access.check_password("secret-pass", "b")[1]
    assert access.check_password("secret-pass", "c")[0]


def test_cors_only_for_listed_origins_and_cookie_flags():
    access = Access.from_env({"PAINTER_STUDIO_PASSWORD": "x", "PAINTER_STUDIO_ORIGINS": "https://paint.example.com/"})
    assert access.cors_headers("https://paint.example.com")["Access-Control-Allow-Credentials"] == "true"
    assert access.cors_headers("https://evil.example.net") == {}
    cookie = access.cookie_header({"X-Forwarded-Proto": "https"})
    assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=None" in cookie
    assert "Max-Age=0" in access.cookie_header({}, clear=True)


class _Manager:
    settings = type("S", (), {"workspace": "."})()

    def snapshot(self):
        return {"ok": True}

    def is_public_file(self, relative):
        return False


@pytest.fixture()
def server(monkeypatch):
    monkeypatch.setattr("painter_pipeline.access.time.sleep", lambda _s: None)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), studio._StudioHandler)
    httpd.manager = _Manager()
    httpd.access = Access(password="secret-pass", origins=("https://paint.example.com",))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd.server_address[1]
    httpd.shutdown()


def _call(port, method, path, body=None, headers=None):
    conn = HTTPConnection("127.0.0.1", port, timeout=5)
    send = {"Content-Type": "application/json", **(headers or {})}
    conn.request(method, path, json.dumps(body) if body is not None else None, send)
    response = conn.getresponse()
    data = response.read()
    return response.status, dict(response.getheaders()), data


def test_internet_requests_need_login_then_work_with_the_cookie(server):
    tunnel = {"X-Forwarded-For": "9.9.9.9", "Origin": "https://paint.example.com"}
    status, _, _ = _call(server, "GET", "/api/preflight", headers=tunnel)
    assert status == 401
    status, _, data = _call(server, "GET", "/api/session", headers=tunnel)
    assert json.loads(data) == {"auth_required": True, "authenticated": False}
    status, _, _ = _call(server, "POST", "/api/login", {"password": "wrong"}, tunnel)
    assert status == 401
    status, headers, _ = _call(server, "POST", "/api/login", {"password": "secret-pass"}, tunnel)
    assert status == 200 and "painter_session=" in headers["Set-Cookie"]
    assert headers["Access-Control-Allow-Origin"] == "https://paint.example.com"
    cookie = headers["Set-Cookie"].split(";")[0]
    status, _, data = _call(server, "GET", "/api/session", headers={**tunnel, "Cookie": cookie})
    assert json.loads(data)["authenticated"] is True


def test_requests_from_this_pc_skip_the_login_and_preflight_is_answered(server):
    status, _, data = _call(server, "GET", "/api/session")
    assert json.loads(data) == {"auth_required": False, "authenticated": True}
    status, headers, _ = _call(server, "OPTIONS", "/api/run", headers={"Origin": "https://paint.example.com"})
    assert status == 204 and headers["Access-Control-Allow-Methods"].startswith("GET")
    status, _, _ = _call(server, "OPTIONS", "/api/run", headers={"Origin": "https://evil.example.net"})
    assert status == 403


# ---- the public examples gallery: favourites only, everything else needs the password ----------------------


@pytest.fixture()
def showcase_server(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from PIL import Image

    monkeypatch.setattr("painter_pipeline.access.time.sleep", lambda _s: None)
    runs = tmp_path / "runs"
    run = runs / "20260101-000000-fox"
    for concept in ("concept_1", "concept_2"):
        folder = run / "concepts" / concept
        folder.mkdir(parents=True)
        Image.new("RGB", (64, 48), (200, 80, 60)).save(folder / "final.png")
    (run / "notes.json").write_text("{}", encoding="utf-8")
    (run / "result.json").write_text(
        json.dumps(
            {
                "status": "complete",
                "subject": "a fox",
                "style": "pixel art",
                "concepts": [
                    {"concept_id": "concept_1", "status": "complete", "brief": {"title": "Fox one", "image_prompt": "a fox"}},
                    {"concept_id": "concept_2", "status": "complete", "brief": {"title": "Fox two", "image_prompt": "a fox 2"}},
                ],
            }
        ),
        encoding="utf-8",
    )
    cache = tmp_path / ".cache"
    cache.mkdir()
    (cache / "favorites.json").write_text(json.dumps(["20260101-000000-fox:concept_1"]), encoding="utf-8")
    settings = SimpleNamespace(runs_dir=runs, workspace=tmp_path, multi_sources="")
    manager = studio.StudioManager.read_only(settings)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), studio._StudioHandler)
    httpd.manager = manager
    httpd.access = Access(password="secret-pass")
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd.server_address[1]
    httpd.shutdown()


_TUNNEL = {"X-Forwarded-For": "9.9.9.9"}
_RUN = "20260101-000000-fox"


def test_visitors_see_only_favourite_paintings(showcase_server):
    status, _, data = _call(showcase_server, "GET", "/api/gallery", headers=_TUNNEL)
    shown = json.loads(data)["artworks"]
    assert status == 200 and [item["concept_id"] for item in shown] == ["concept_1"]
    status, _, data = _call(showcase_server, "GET", f"/api/run/{_RUN}", headers=_TUNNEL)
    run = json.loads(data)["run"]
    assert status == 200 and [c["concept_id"] for c in run["concepts"]] == ["concept_1"]
    assert run["concepts"][0]["candidates"] == [] and run["links"] == {}


def test_visitors_get_only_images_of_favourites(showcase_server):
    ok, _, _ = _call(showcase_server, "GET", f"/files/{_RUN}/concepts/concept_1/final.png", headers=_TUNNEL)
    other, _, _ = _call(showcase_server, "GET", f"/files/{_RUN}/concepts/concept_2/final.png", headers=_TUNNEL)
    private, _, _ = _call(showcase_server, "GET", f"/files/{_RUN}/notes.json", headers=_TUNNEL)
    escape, _, _ = _call(showcase_server, "GET", f"/files/{_RUN}/concepts/concept_1/../../notes.json", headers=_TUNNEL)
    thumb, _, _ = _call(showcase_server, "GET", f"/thumb/{_RUN}/concepts/concept_1/final.png?w=240", headers=_TUNNEL)
    assert (ok, other, private, thumb) == (200, 404, 404, 200) and escape in {403, 404}


def test_visitors_cannot_act_but_signed_in_users_see_everything(showcase_server):
    assert _call(showcase_server, "POST", "/api/run", {"subject": "x"}, _TUNNEL)[0] == 401
    assert _call(showcase_server, "POST", "/api/favorite", {"artwork_id": "a:b", "favorite": True}, _TUNNEL)[0] == 401
    assert _call(showcase_server, "GET", "/api/preflight", headers=_TUNNEL)[0] == 401
    status, headers, _ = _call(showcase_server, "POST", "/api/login", {"password": "secret-pass"}, _TUNNEL)
    cookie = headers["Set-Cookie"].split(";")[0]
    status, _, data = _call(showcase_server, "GET", "/api/gallery", headers={**_TUNNEL, "Cookie": cookie})
    assert len(json.loads(data)["artworks"]) == 2


def test_showcase_export_writes_only_favourites_with_site_relative_links(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from painter_pipeline import showcase

    workspace = tmp_path / "ws"
    run = workspace / "runs" / _RUN
    for concept in ("concept_1", "concept_2"):
        folder = run / "concepts" / concept
        folder.mkdir(parents=True)
        from PIL import Image

        Image.new("RGB", (2000, 1500), (10, 120, 200)).save(folder / "final.png")
    (run / "result.json").write_text(
        json.dumps({"status": "complete", "subject": "a fox", "style": "pixel art", "concepts": [
            {"concept_id": "concept_1", "status": "complete", "brief": {"title": "One", "image_prompt": "p"}},
            {"concept_id": "concept_2", "status": "complete", "brief": {"title": "Two", "image_prompt": "p"}}]}),
        encoding="utf-8",
    )
    (workspace / ".cache").mkdir()
    (workspace / ".cache" / "favorites.json").write_text(json.dumps([f"{_RUN}:concept_2"]), encoding="utf-8")
    settings = SimpleNamespace(runs_dir=workspace / "runs", workspace=workspace, multi_sources="")
    monkeypatch.setattr(showcase, "load_settings", lambda: settings)
    monkeypatch.setattr(studio.StudioManager, "visitor_snapshot", lambda self: {"visitor": True, "styles": ["oil"], "defaults": {}})
    out = tmp_path / "site" / "showcase"
    meta = showcase.export_showcase(out)
    assert meta["paintings"] == 1
    gallery = json.loads((out / "gallery.json").read_text(encoding="utf-8"))["artworks"]
    assert gallery[0]["concept_id"] == "concept_2" and gallery[0]["favorite"] is False
    assert gallery[0]["final_url"] == f"showcase:img/{_RUN}__concept_2__full.jpg"
    assert gallery[0]["thumb_url"].endswith("__720.jpg")
    names = sorted(path.name for path in (out / "img").iterdir())
    assert names == [f"{_RUN}__concept_2__{size}.jpg" for size in ("240", "720", "full")]
    from PIL import Image as _Image

    assert max(_Image.open(out / "img" / names[2]).size) == 1600
    detail = json.loads((out / "runs" / f"{_RUN}.json").read_text(encoding="utf-8"))["run"]  # same shape as /api/run/<id>
    assert [c["concept_id"] for c in detail["concepts"]] == ["concept_2"]
    assert detail["concepts"][0]["final"]["url"].startswith("showcase:img/")
