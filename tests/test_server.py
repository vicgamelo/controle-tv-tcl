import json
import threading
import unittest
import urllib.error
import urllib.request

from controle_tv.__main__ import choose_tv
from controle_tv.apps import AppError
from controle_tv.server import Context, make_server


class FakeRemote:
    def __init__(self):
        self.connected = True
        self.error = None
        self.keys = []
        self.texts = []
        self.field_counter = None
        self.was_paired = False

    def send_text(self, text):
        self.texts.append(text)
        return self.connected

    def status(self):
        return {"host": "10.0.0.5", "connected": self.connected, "needs_pairing": False, "error": self.error,
                "on": True, "volume": 12, "volume_max": 100, "muted": False, "app": "com.x", "model": "TCL UnionTV"}

    def key(self, code, direction=3):
        if not self.connected:
            return False
        self.keys.append(code)
        return True

    def paired(self):
        self.was_paired = True


class FakePairing:
    def __init__(self):
        self.started = False
        self.codes = []

    def start(self):
        self.started = True

    def finish(self, code):
        self.codes.append(code)
        if code != "A1B2C3":
            raise RuntimeError("código incorreto, confira o que aparece na TV")


class FakeApps:
    def __init__(self):
        self.launched = []
        self.adb = True

    def entries(self):
        return [{"id": "com.x", "name": "X", "color": "#000", "initials": "X"}]

    def launch(self, package):
        if package != "com.x":
            raise AppError("app desconhecido")
        self.launched.append(package)

    def refresh(self):
        return self.adb


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.remote, self.pairing, self.apps = FakeRemote(), FakePairing(), FakeApps()
        self.server = make_server(Context(self.remote, self.pairing, self.apps, "TV do quarto"), "127.0.0.1", 0)
        self.base = "http://127.0.0.1:%d" % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def get(self, path):
        try:
            with urllib.request.urlopen(self.base + path) as res:
                return res.status, res.headers.get("Content-Type"), res.read()
        except urllib.error.HTTPError as err:
            return err.code, err.headers.get("Content-Type"), err.read()

    def post(self, path, body=None, content_type="application/json", raw=None):
        data = raw if raw is not None else json.dumps(body if body is not None else {}).encode()
        req = urllib.request.Request(self.base + path, data, {"Content-Type": content_type})
        try:
            with urllib.request.urlopen(req) as res:
                return res.status, json.loads(res.read())
        except urllib.error.HTTPError as err:
            return err.code, json.loads(err.read())

    def test_page_and_assets(self):
        status, ctype, body = self.get("/")
        self.assertEqual((status, ctype), (200, "text/html; charset=utf-8"))
        self.assertIn(b"/app.js", body)
        for path, expected in (("/style.css", "text/css"), ("/app.js", "text/javascript"),
                               ("/icon.svg", "image/svg+xml"), ("/manifest.webmanifest", "application/manifest+json")):
            status, ctype, body = self.get(path)
            self.assertEqual(status, 200, path)
            self.assertTrue(ctype.startswith(expected), path)
            self.assertTrue(body, path)

    def test_only_listed_files_are_served(self):
        for path in ("/../cert.py", "/server.py", "/web/index.html", "/%2e%2e/state.py", "/api/nada"):
            self.assertEqual(self.get(path)[0], 404, path)

    def test_status_has_name_apps_and_tv_state(self):
        status, _, body = self.get("/api/status")
        data = json.loads(body)
        self.assertEqual((status, data["name"], data["volume"], data["apps"][0]["id"]), (200, "TV do quarto", 12, "com.x"))

    def test_name_falls_back_to_model(self):
        self.assertEqual(Context(self.remote, None, self.apps).status()["name"], "TCL UnionTV")

    def test_key(self):
        self.assertEqual(self.post("/api/key", {"key": "home"}), (200, {"ok": True}))
        self.assertEqual(self.post("/api/key", {"key": "7"})[0], 200)
        self.assertEqual(self.remote.keys, [3, 14])
        self.assertEqual(self.post("/api/key", {"key": "explodir"})[0], 400)
        self.assertEqual(self.post("/api/key", {})[0], 400)

    def test_key_while_tv_is_unreachable(self):
        self.remote.connected, self.remote.error = False, "TV inacessível em 10.0.0.5"
        self.assertEqual(self.post("/api/key", {"key": "home"}), (503, {"error": "TV inacessível em 10.0.0.5"}))

    def test_post_must_be_json(self):
        # formulário de outro site não precisa de preflight; tem que ser recusado
        status, _ = self.post("/api/key", raw=b"key=power", content_type="application/x-www-form-urlencoded")
        self.assertEqual(status, 415)
        self.assertEqual(self.post("/api/key", raw=b'{"key": "power"}', content_type="text/plain")[0], 415)
        self.assertEqual(self.post("/api/key", raw=b"{nao e json")[0], 400)
        self.assertEqual(self.post("/api/key", raw=b'["power"]')[0], 400)
        self.assertEqual(self.remote.keys, [])

    def test_simple_text_without_open_field_goes_key_by_key(self):
        self.assertEqual(self.post("/api/text", {"text": "ola, tv 9"})[0], 200)
        # o l a , espaço t v espaço 9
        self.assertEqual(self.remote.keys, [43, 40, 29, 55, 62, 48, 50, 62, 16])
        self.assertEqual(self.remote.texts, [])

    def test_password_is_never_mangled_without_open_field(self):
        for text in ("Senha123", "olá", "a#b"):
            status, body = self.post("/api/text", {"text": text})
            self.assertEqual(status, 409, text)
            self.assertIn("campo de texto", body["error"])
        self.assertEqual((self.remote.keys, self.remote.texts), ([], []))

    def test_open_field_receives_exact_text(self):
        self.remote.field_counter = 7
        self.assertEqual(self.post("/api/text", {"text": "Ab#ç 9!"})[0], 200)
        self.assertEqual((self.remote.texts, self.remote.keys), (["Ab#ç 9!"], []))
        self.remote.connected, self.remote.error = False, "TV inacessível"
        self.assertEqual(self.post("/api/text", {"text": "x"}), (503, {"error": "TV inacessível"}))

    def test_empty_text(self):
        self.assertEqual(self.post("/api/text", {"text": ""})[0], 400)

    def test_app_launch_and_errors(self):
        self.assertEqual(self.post("/api/app", {"id": "com.x"})[0], 200)
        self.assertEqual(self.apps.launched, ["com.x"])
        self.assertEqual(self.post("/api/app", {"id": "com.y"}), (502, {"error": "app desconhecido"}))

    def test_refresh_apps(self):
        self.assertEqual(self.post("/api/apps/refresh")[0], 200)
        self.apps.adb = False
        self.assertEqual(self.post("/api/apps/refresh")[0], 503)

    def test_pairing_flow(self):
        self.assertEqual(self.post("/api/pair/start")[0], 200)
        self.assertTrue(self.pairing.started)
        status, body = self.post("/api/pair/finish", {"code": "000000"})
        self.assertEqual(status, 502)
        self.assertIn("incorreto", body["error"])
        self.assertFalse(self.remote.was_paired)
        self.assertEqual(self.post("/api/pair/finish", {"code": "A1B2C3"})[0], 200)
        self.assertTrue(self.remote.was_paired)

    def test_unknown_route(self):
        self.assertEqual(self.post("/api/desligar-tudo")[0], 404)


class ChooseTvTest(unittest.TestCase):
    QUARTO = {"name": "TV do quarto", "host": "10.0.0.5", "port": 6466}
    SALA = {"name": "TV da sala", "host": "10.0.0.6", "port": 6466}

    def test_explicit_host_wins(self):
        self.assertEqual(choose_tv("10.0.0.6", {"host": "10.0.0.5"}, [self.QUARTO, self.SALA]), ("10.0.0.6", "TV da sala"))
        self.assertEqual(choose_tv("10.0.0.9", {}, []), ("10.0.0.9", None))

    def test_last_used_tv_is_found_by_name_even_with_new_ip(self):
        moved = dict(self.QUARTO, host="10.0.0.77")
        self.assertEqual(choose_tv(None, {"host": "10.0.0.5", "name": "TV do quarto"}, [self.SALA, moved]),
                         ("10.0.0.77", "TV do quarto"))

    def test_first_found_when_nothing_saved(self):
        self.assertEqual(choose_tv(None, {}, [self.SALA, self.QUARTO]), ("10.0.0.6", "TV da sala"))

    def test_saved_host_when_discovery_finds_nothing(self):
        self.assertEqual(choose_tv(None, {"host": "10.0.0.5", "name": "TV do quarto"}, []), ("10.0.0.5", "TV do quarto"))
        self.assertEqual(choose_tv(None, {}, []), (None, None))


if __name__ == "__main__":
    unittest.main()
