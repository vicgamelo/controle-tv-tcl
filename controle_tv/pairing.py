"""Pareamento (porta 6467): a TV mostra um código e o controle prova que o leu."""
import hashlib
import threading

from .cert import rsa_public
from .protocol import fb, frame, fv, parse, pop_frame

PORT = 6467
HEX_6 = fb(1, fv(1, 3) + fv(2, 6))  # codificação hexadecimal, 6 símbolos


def _hex_bytes(n):
    text = "%X" % n
    return bytes.fromhex(text if len(text) % 2 == 0 else "0" + text)


def pairing_secret(client_der, server_der, code):
    """Segredo que confirma o código: SHA-256 das duas chaves públicas + código.

    O primeiro byte do código é um verificador do próprio hash, então dá para
    recusar um código digitado errado antes de mandar qualquer coisa para a TV.
    """
    code = "".join(c for c in code if c.isalnum()).upper()
    try:
        if len(code) != 6:
            raise ValueError
        check, tail = int(code[:2], 16), bytes.fromhex(code[2:])
    except ValueError:
        raise ValueError("o código tem 6 caracteres (0-9, A-F)")
    digest = hashlib.sha256()
    for der in (client_der, server_der):
        modulus, exponent = rsa_public(der)
        digest.update(_hex_bytes(modulus))
        digest.update(_hex_bytes(exponent))
    digest.update(tail)
    secret = digest.digest()
    if secret[0] != check:
        raise ValueError("código incorreto, confira o que aparece na TV")
    return secret


class Pairing:
    def __init__(self, host, identity, port=PORT):
        self.host = host
        self.port = port
        self.identity = identity
        self.lock = threading.Lock()
        self.sock = None

    def _send(self, body):
        self.sock.sendall(frame(fv(1, 2) + fv(2, 200) + body))

    def _recv(self):
        buf = bytearray()
        while True:
            msg = pop_frame(buf)
            if msg is not None:
                status = parse(msg).get(2, [0])[0]
                if status != 200:
                    raise RuntimeError("a TV recusou o pareamento (status %s)" % status)
                return
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("a TV fechou a conexão de pareamento")
            buf += chunk

    def close(self):
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass
        self.sock = None

    def start(self):
        """Pede o pareamento; ao terminar, a TV está mostrando o código."""
        with self.lock:
            self.close()
            self.sock = self.identity.connect(self.host, self.port)
            self.sock.settimeout(10)
            self._send(fb(10, fb(1, b"atvremote") + fb(2, b"Controle TV")))
            self._recv()
            self._send(fb(20, HEX_6 + fv(3, 1)))
            self._recv()
            self._send(fb(30, HEX_6 + fv(2, 1)))
            self._recv()

    def finish(self, code):
        with self.lock:
            if not self.sock:
                raise RuntimeError("inicie o pareamento primeiro")
            try:
                secret = pairing_secret(self.identity.der(), self.sock.getpeercert(binary_form=True), code)
            except ValueError as exc:
                raise RuntimeError(str(exc))  # código errado: a sessão continua aberta
            try:
                self._send(fb(40, fb(1, secret)))
                self._recv()
            finally:
                self.close()
