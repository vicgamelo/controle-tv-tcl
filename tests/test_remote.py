import shutil
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

from controle_tv.cert import Identity
from controle_tv.protocol import fb, first, fv, parse, pop_frame
from controle_tv.remote import FEATURES, Remote

from .fake_tv import FakeTV


class MemState:
    def __init__(self, **data):
        self.data = data

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value


class FakeSock:
    def __init__(self):
        self.buf = bytearray()

    def sendall(self, data):
        self.buf += data

    def message(self):
        return parse(pop_frame(self.buf))


def wait_until(check, timeout=3):
    deadline = time.time() + timeout
    while not check() and time.time() < deadline:
        time.sleep(0.02)
    return check()


CONFIGURE = fb(1, fv(1, 639) + fb(2, fb(1, b"UnionTV") + fb(2, b"TCL")))


class HandleTest(unittest.TestCase):
    def setUp(self):
        self.state = MemState()
        self.remote = self.make(self.state)
        self.sock = FakeSock()

    def make(self, state):
        remote = Remote("tv", None, state)
        self.addCleanup(remote.wake_r.close)
        self.addCleanup(remote.wake_w.close)
        return remote

    def test_starts_asking_for_pairing_until_state_says_paired(self):
        self.assertTrue(self.remote.needs_pairing)
        self.assertFalse(self.make(MemState(paired=True)).needs_pairing)

    def test_configure_negotiates_features_and_reads_model(self):
        self.remote.handle(self.sock, parse(CONFIGURE))
        reply = parse(first(self.sock.message(), 1))
        self.assertEqual(first(reply, 1), 639 & FEATURES)
        self.assertEqual(first(parse(first(reply, 2)), 5), b"atvremote")
        self.assertEqual(self.remote.info["model"], "TCL UnionTV")

    def test_set_active_marks_connected_and_paired(self):
        self.remote.handle(self.sock, parse(fb(2, b"")))
        self.assertEqual(first(parse(first(self.sock.message(), 2)), 1), FEATURES)
        self.assertTrue(self.remote.connected)
        self.assertTrue(self.state.get("paired"))

    def test_ping_is_answered_with_same_value(self):
        self.remote.handle(self.sock, parse(fb(8, fv(1, 42))))
        self.assertEqual(first(parse(first(self.sock.message(), 9)), 1), 42)

    def test_state_reports(self):
        self.remote.handle(self.sock, parse(fb(20, fb(1, fb(12, b"com.netflix.ninja")))))
        self.remote.handle(self.sock, parse(fb(40, fv(1, 1))))
        self.remote.handle(self.sock, parse(fb(50, fv(6, 100) + fv(7, 25) + fv(8, 1))))
        info = self.remote.status()
        self.assertEqual((info["app"], info["on"], info["volume"], info["volume_max"], info["muted"]),
                         ("com.netflix.ninja", True, 25, 100, True))
        self.remote.handle(self.sock, parse(fb(40, b"")))  # proto3 omite o false
        self.assertIs(self.remote.info["on"], False)

    def test_text_field_focus_is_tracked_without_keeping_the_text(self):
        self.remote.info["app"] = "com.google.android.gms"
        field = fb(2, fv(1, 7) + fb(2, "Sénha1".encode()) + fb(6, b"Senha"))
        self.remote.handle(self.sock, parse(fb(20, fb(1, fv(1, 3) + fb(12, b"com.google.android.gms")) + field)))
        self.assertEqual((self.remote.ime_counter, self.remote.field_counter), (3, 7))
        info = self.remote.status()
        self.assertEqual((info["keyboard"], info["field_label"], info["field_length"]), (True, "Senha", 6))
        self.assertNotIn("Sénha1", repr(info))

    def test_show_request_and_batch_edit_from_tv(self):
        self.remote.handle(self.sock, parse(fb(22, fb(2, fv(1, 9)))))
        self.assertEqual(self.remote.field_counter, 9)
        self.assertTrue(self.remote.info["keyboard"])
        echo = fb(21, fv(1, 4) + fv(2, 10) + fb(3, fv(1, 1) + fb(2, fv(1, 3) + fv(2, 3) + fb(3, b"abc"))))
        self.remote.handle(self.sock, parse(echo))
        self.assertEqual((self.remote.ime_counter, self.remote.field_counter, self.remote.info["field_length"]), (4, 9, 3))

    def test_batch_edit_after_field_does_not_replace_its_counter(self):
        # sequência real da TCL ao conectar com o campo de senha aberto
        field = fb(20, fb(1, fv(1, 1) + fv(2, 145) + fb(12, b"com.google.android.gms")) + fb(2, fv(1, 62) + fv(5, 1)))
        self.remote.handle(self.sock, parse(field))
        self.remote.handle(self.sock, parse(fb(21, fv(1, 1) + fv(2, 1))))
        self.assertEqual((self.remote.ime_counter, self.remote.field_counter), (1, 62))
        self.remote.connected = True
        self.remote.send_text("x")
        self.assertEqual(first(parse(first(parse(self.remote.out.get_nowait()), 21)), 2), 62)

    def test_batch_edit_alone_fills_unknown_counters(self):
        self.remote.handle(self.sock, parse(fb(21, fv(1, 5) + fv(2, 8))))
        self.assertEqual((self.remote.ime_counter, self.remote.field_counter), (5, 8))

    def test_closing_the_keyboard_forgets_the_text_field(self):
        # depois de confirmar a senha a TV manda só o app, sem o campo
        self.remote.handle(self.sock, parse(fb(20, fb(1, fv(1, 3) + fb(12, b"com.a")) + fb(2, fv(1, 82)))))
        self.remote.handle(self.sock, parse(fb(20, fb(1, fb(12, b"com.a")))))
        self.assertIsNone(self.remote.field_counter)
        self.assertFalse(self.remote.info["keyboard"])
        self.assertEqual(self.remote.info["app"], "com.a")

    def test_changing_app_forgets_the_text_field(self):
        self.remote.handle(self.sock, parse(fb(20, fb(1, fv(1, 3) + fb(12, b"com.a")) + fb(2, fv(1, 7)))))
        self.remote.handle(self.sock, parse(fb(20, fb(1, fb(12, b"com.b")))))
        self.assertIsNone(self.remote.field_counter)
        self.assertFalse(self.remote.info["keyboard"])

    def test_send_text_needs_an_open_field(self):
        self.remote.connected = True
        self.assertFalse(self.remote.send_text("abc"))

    def test_send_text_builds_batch_edit(self):
        self.remote.connected = True
        self.remote.ime_counter, self.remote.field_counter = 3, 7
        self.assertTrue(self.remote.send_text("Ab#ç 9"))
        edit = parse(first(parse(self.remote.out.get_nowait()), 21))
        self.assertEqual((first(edit, 1), first(edit, 2)), (3, 7))
        info = parse(first(edit, 3))
        obj = parse(first(info, 2))
        self.assertEqual((first(info, 1), first(obj, 1), first(obj, 2)), (1, 6, 6))
        self.assertEqual(first(obj, 3).decode(), "Ab#ç 9")

    def test_commands_are_refused_while_disconnected(self):
        self.assertFalse(self.remote.key(3))
        self.assertFalse(self.remote.open_link("https://www.youtube.com"))


@unittest.skipUnless(shutil.which("openssl"), "precisa do openssl")
class ConnectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.client = Identity(Path(cls.tmp.name) / "controle")
        cls.tv = Identity(Path(cls.tmp.name) / "tv")
        cls.client.ensure()
        cls.tv.ensure()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_session_with_fake_tv(self):
        seen = {}

        def script(conn):
            conn.send(CONFIGURE)
            seen["configure"] = parse(conn.recv())
            conn.send(fb(2, b""))
            seen["active"] = parse(conn.recv())
            conn.send(fb(20, fb(1, fb(12, b"com.google.android.youtube.tv"))))
            seen["key"] = parse(first(parse(conn.recv()), 10))
            seen["link"] = parse(first(parse(conn.recv()), 90))
            conn.send(fb(8, fv(1, 7)))
            seen["pong"] = parse(first(parse(conn.recv()), 9))

        tv = FakeTV(self.tv, self.client, script)
        state = MemState(paired=True)
        remote = Remote("127.0.0.1", self.client, state, port=tv.port)
        remote.retry_delay = 0.05
        remote.start()
        self.assertTrue(wait_until(lambda: remote.connected))
        self.assertTrue(remote.wait_app("com.google.android.youtube.tv", 3))
        self.assertTrue(remote.key(3))
        self.assertTrue(remote.open_link("https://app.primevideo.com"))
        tv.join()
        self.assertEqual((first(seen["key"], 1), first(seen["key"], 2)), (3, 3))
        self.assertEqual(first(seen["link"], 1), b"https://app.primevideo.com")
        self.assertEqual(first(seen["pong"], 1), 7)
        self.assertTrue(wait_until(lambda: not remote.connected))  # a TV fechou: volta a reconectar
        self.assertFalse(remote.needs_pairing)

    def test_key_pressed_while_reconnecting_is_delivered(self):
        # a TV derruba a conexão de vez em quando; a tecla apertada nesse
        # intervalo tem que esperar a reconexão em vez de falhar
        keys, sessions = [], []

        def script(conn):
            sessions.append(len(sessions))
            conn.send(CONFIGURE)
            conn.recv()
            conn.send(fb(2, b""))
            conn.recv()
            if len(sessions) == 1:
                return  # primeira sessão: a TV fecha logo depois de conectar
            keys.append(first(parse(first(parse(conn.recv()), 10)), 1))

        tv = FakeTV(self.tv, self.client, script, sessions=2)
        remote = Remote("127.0.0.1", self.client, MemState(paired=True), port=tv.port)
        remote.start()
        self.assertTrue(wait_until(lambda: sessions and not remote.connected))
        self.assertTrue(remote.key(3))
        tv.join()
        self.assertEqual(keys, [3])
        self.assertFalse(remote.needs_pairing)

    def test_key_gives_up_when_tv_stays_unreachable(self):
        listener = socket.create_server(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        listener.close()
        remote = Remote("127.0.0.1", self.client, MemState(paired=True), port=port)
        remote.retry_delay = 0.05
        remote.start()
        started = time.time()
        self.assertFalse(remote.send(b"x", wait=0.3))
        self.assertLess(time.time() - started, 1)

    def test_repeated_refusal_asks_for_new_pairing(self):
        listener = socket.create_server(("127.0.0.1", 0))

        def slam():
            while True:
                try:
                    listener.accept()[0].close()
                except OSError:
                    return

        threading.Thread(target=slam, daemon=True).start()
        state = MemState(paired=True)
        remote = Remote("127.0.0.1", self.client, state, port=listener.getsockname()[1])
        remote.retry_delay = 0.05
        remote.start()
        try:
            self.assertTrue(wait_until(lambda: remote.needs_pairing, 5))
            self.assertFalse(state.get("paired"))
        finally:
            listener.close()

    def test_tv_off_keeps_retrying_without_asking_pairing(self):
        listener = socket.create_server(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        listener.close()  # porta fechada = TV desligada
        state = MemState(paired=True)
        remote = Remote("127.0.0.1", self.client, state, port=port)
        remote.retry_delay = 0.05
        remote.start()
        self.assertTrue(wait_until(lambda: remote.error is not None))
        time.sleep(0.5)
        self.assertFalse(remote.needs_pairing)
        self.assertTrue(state.get("paired"))
        self.assertIn("inacessível", remote.error)


if __name__ == "__main__":
    unittest.main()
