"""Conexão de controle (porta 6466): envia teclas e acompanha o estado da TV."""
import os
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


IME_DEBUG = bool(os.environ.get("CONTROLE_TV_IME_DEBUG"))


def describe_ime(fields):
    """Estrutura de uma mensagem de teclado com os textos trocados pelo tamanho."""
    def walk(data, depth=0):
        out = {}
        for num, values in parse(data).items():
            shown = []
            for value in values:
                if isinstance(value, bytes):
                    inner = walk(value, depth + 1) if depth < 4 and value and value[0] in (8, 10, 16, 18, 24, 26, 34, 42, 48, 50, 98) else None
                    shown.append(inner if inner else "<%d bytes>" % len(value))
                else:
                    shown.append(value)
            out[num] = shown if len(shown) > 1 else shown[0]
        return out
    return {num: walk(fields[num][0]) for num in (20, 21, 22) if num in fields}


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
                     "app": None, "model": None, "keyboard": False, "field_label": None, "field_length": None}
        # contadores do campo de texto em foco na TV; o texto só é aceito com eles
        self.ime_counter = None
        self.field_counter = None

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

    def send_text(self, text):
        """Escreve o texto exato (maiúsculas, acentos, símbolos) no campo em foco na TV.

        Usa o mesmo caminho do teclado do celular no app oficial. Só funciona
        com um campo de texto aberto na TV; o texto nunca é registrado em log.
        """
        if self.field_counter is None:
            return False
        size = len(text)
        if IME_DEBUG:
            log("ime -> contadores %s/%s, %d caracteres" % (self.ime_counter, self.field_counter, size))
        edit = fv(1, 1) + fb(2, fv(1, size) + fv(2, size) + fb(3, text.encode("utf-8")))
        return self.send(fb(21, fv(1, self.ime_counter or 0) + fv(2, self.field_counter) + fb(3, edit)))

    def _text_field(self, status, ime_counter=None):
        """Guarda o estado do campo de texto que a TV informou (sem guardar o conteúdo)."""
        if ime_counter:
            self.ime_counter = ime_counter
        counter = first(status, 1)
        if counter is not None:
            self.field_counter = counter
        self.info["keyboard"] = True
        label = first(status, 6, b"").decode("utf-8", "replace")
        if label:
            self.info["field_label"] = label
        value = first(status, 2)
        if value is not None:
            self.info["field_length"] = len(value.decode("utf-8", "replace"))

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
        if IME_DEBUG and any(n in fields for n in (20, 21, 22)):
            log("ime <- %s" % describe_ime(fields))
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
        elif 20 in fields:  # app em primeiro plano e, se houver, o campo de texto em foco
            inject = parse(fields[20][0])
            app_info = parse(first(inject, 1, b""))
            app = first(app_info, 12, b"").decode("utf-8", "replace")
            if app:
                self.info["app"] = app
            if 2 in inject:
                self._text_field(parse(inject[2][0]), first(app_info, 1))
            else:  # sem campo: o teclado fechou ou mudou de app
                self.info.update(keyboard=False, field_label=None, field_length=None)
                self.ime_counter = self.field_counter = None
        elif 21 in fields:  # a TV mandou o conteúdo atual do campo
            # os contadores daqui só valem se o campo ainda não foi informado:
            # a TV manda 1/1 logo depois do campo real (ex.: 62), e usar esse
            # 1 faz ela ignorar o texto
            edit = parse(fields[21][0])
            if self.ime_counter is None:
                self.ime_counter = first(edit, 1)
            if self.field_counter is None:
                self.field_counter = first(edit, 2)
            for info in edit.get(3, []):
                value = first(parse(first(parse(info), 2, b"")), 3)
                if value is not None:
                    self.info["field_length"] = len(value.decode("utf-8", "replace"))
        elif 22 in fields:  # a TV abriu o teclado num campo de texto
            self._text_field(parse(first(parse(fields[22][0]), 2, b"")))
        elif 40 in fields:  # ligada / em espera
            self.info["on"] = bool(first(parse(fields[40][0]), 1, 0))
        elif 50 in fields:  # volume
            volume = parse(fields[50][0])
            self.info["volume_max"] = first(volume, 6)
            self.info["volume"] = first(volume, 7, 0)
            self.info["muted"] = bool(first(volume, 8, 0))
