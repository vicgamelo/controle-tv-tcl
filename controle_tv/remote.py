"""Conexão de controle (porta 6466): envia teclas e acompanha o estado da TV."""
import queue
import select
import socket
import ssl
import threading
import time

from .protocol import fb, first, frame, fv, parse, pop_frame

PORT = 6466
FEATURES = 615  # ping | teclas | ime (app em primeiro plano) | power | volume | links de app
SHORT = 3       # toque simples (1 e 2 seriam pressionar e soltar)

# nomes usados pela interface -> KeyEvent do Android
KEYS = {
    "home": 3, "back": 4, "up": 19, "down": 20, "left": 21, "right": 22,
    "ok": 23, "vol_up": 24, "vol_down": 25, "power": 26, "menu": 82,
    "mute": 164, "play_pause": 85, "stop": 86, "next": 87, "prev": 88,
    "rewind": 89, "forward": 90, "ch_up": 166, "ch_down": 167,
    "input": 178, "settings": 176, "info": 165, "guide": 172,
    "enter": 66, "del": 67,
    **{str(d): 7 + d for d in range(10)},
}
CHARS = {" ": 62, ".": 56, ",": 55, "-": 69, "@": 77, "/": 76, "\n": 66,
         **{chr(97 + i): 29 + i for i in range(26)},
         **{str(d): 7 + d for d in range(10)}}


def log(text):
    print(time.strftime("%H:%M:%S"), text, flush=True)


class Remote(threading.Thread):
    def __init__(self, host, identity, state, port=PORT):
        super().__init__(daemon=True)
        self.host = host
        self.port = port
        self.identity = identity
        self.state = state
        self.out = queue.Queue()
        self.wake_r, self.wake_w = socket.socketpair()
        self.repaired = threading.Event()
        self.connected = False
        self.needs_pairing = not state.get("paired")
        self.error = None
        self.refusals = 0
        self.retry_delay = 2
        self.features = FEATURES
        self.info = {"on": None, "volume": None, "volume_max": None, "muted": None,
                     "app": None, "model": None}

    def status(self):
        return {"host": self.host, "connected": self.connected,
                "needs_pairing": self.needs_pairing, "error": self.error, **self.info}

    def send(self, msg, wait=3):
        # a TV derruba a conexão de vez em quando e a reconexão leva uma fração
        # de segundo: vale esperar um pouco em vez de perder o comando
        deadline = time.time() + wait
        while not self.connected:
            if self.needs_pairing or time.time() >= deadline:
                return False
            time.sleep(0.05)
        self.out.put(msg)
        try:
            self.wake_w.send(b"x")
        except OSError:
            pass
        return True

    def key(self, code, direction=SHORT):
        return self.send(fb(10, fv(1, code) + fv(2, direction)))

    def open_link(self, link):
        return self.send(fb(90, fb(1, link.encode())))

    def wait_app(self, package, timeout=6):
        """Espera a TV reportar `package` em primeiro plano."""
        deadline = time.time() + timeout
        while self.info["app"] != package and time.time() < deadline:
            time.sleep(0.1)
        return self.info["app"] == package

    def paired(self):
        self.state.set("paired", True)
        self.needs_pairing = False
        self.repaired.set()

    def run(self):
        while True:
            if self.needs_pairing:
                self.repaired.wait()
                self.repaired.clear()
            got_message = False
            sock = None
            try:
                sock = self.identity.connect(self.host, self.port)
                sock.settimeout(5)
                buf = bytearray()
                last_rx = time.time()
                while True:
                    while not self.out.empty():
                        sock.sendall(frame(self.out.get_nowait()))
                    if not sock.pending():
                        ready, _, _ = select.select([sock, self.wake_r], [], [], 1)
                        if self.wake_r in ready:
                            self.wake_r.recv(4096)
                        if sock not in ready:
                            if time.time() - last_rx > 30:  # a TV manda ping a cada ~5 s
                                raise TimeoutError("sem resposta da TV")
                            continue
                    chunk = sock.recv(4096)
                    if not chunk:
                        raise ConnectionError("a TV fechou a conexão")
                    last_rx = time.time()
                    buf += chunk
                    while True:
                        msg = pop_frame(buf)
                        if msg is None:
                            break
                        got_message = True
                        self.handle(sock, parse(msg))
            except Exception as exc:  # noqa: BLE001 - qualquer falha derruba e reconecta
                refused = isinstance(exc, (ssl.SSLError, ConnectionError)) and not isinstance(
                    exc, (ConnectionRefusedError, TimeoutError))
                self.refusals = self.refusals + 1 if refused and not got_message else 0
                if self.refusals >= 3:
                    # a TV corta o TLS de um certificado que ela não conhece; só
                    # depois de repetir é que vale pedir um novo pareamento
                    self.refusals = 0
                    self.needs_pairing = True
                    self.error = None
                    self.state.set("paired", False)
                else:
                    self.error = "TV inacessível em %s (%s)" % (self.host, exc)
                if got_message:
                    log("conexão com a TV caiu (%s), reconectando" % exc)
            finally:
                self.connected = False
                if sock:
                    try:
                        sock.close()
                    except OSError:
                        pass
                while not self.out.empty():
                    self.out.get_nowait()
            if not self.needs_pairing:
                # sessão que estava funcionando reconecta na hora; se nem chegou
                # a conectar (TV desligada), espera antes de tentar de novo
                time.sleep(0.2 if got_message else self.retry_delay)

    def handle(self, sock, fields):
        if 1 in fields:  # remote_configure: a TV diz o que suporta e quem é
            config = parse(fields[1][0])
            self.features = (first(config, 1, FEATURES) & FEATURES) or FEATURES
            device = parse(first(config, 2, b""))
            names = [first(device, n, b"").decode("utf-8", "replace") for n in (2, 1)]
            self.info["model"] = " ".join(n for n in names if n) or None
            me = fv(3, 1) + fb(4, b"1") + fb(5, b"atvremote") + fb(6, b"1.0.0")
            sock.sendall(frame(fb(1, fv(1, self.features) + fb(2, me))))
        elif 2 in fields:  # remote_set_active: conexão pronta para comandos
            sock.sendall(frame(fb(2, fv(1, self.features))))
            self.connected = True
            self.error = None
            self.state.set("paired", True)
        elif 8 in fields:  # ping
            sock.sendall(frame(fb(9, fv(1, first(parse(fields[8][0]), 1, 0)))))
        elif 20 in fields:  # app em primeiro plano
            app = first(parse(first(parse(fields[20][0]), 1, b"")), 12, b"")
            if app:
                self.info["app"] = app.decode("utf-8", "replace")
        elif 40 in fields:  # ligada / em espera
            self.info["on"] = bool(first(parse(fields[40][0]), 1, 0))
        elif 50 in fields:  # volume
            volume = parse(fields[50][0])
            self.info["volume_max"] = first(volume, 6)
            self.info["volume"] = first(volume, 7, 0)
            self.info["muted"] = bool(first(volume, 8, 0))
