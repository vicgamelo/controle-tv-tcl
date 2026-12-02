"""TV de mentira para os testes: fala TLS e o enquadramento do protocolo."""
import socket
import ssl
import threading

from controle_tv.protocol import frame, pop_frame


class FakeTV:
    """Aceita uma conexão TLS exigindo o certificado do cliente e roda `script(conn)`."""

    def __init__(self, identity, client_identity, script, sessions=1):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(identity.cert, identity.key)
        ctx.verify_mode = ssl.CERT_REQUIRED
        ctx.load_verify_locations(client_identity.cert)
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.port = self.listener.getsockname()[1]
        self.ctx, self.script, self.error, self.sessions = ctx, script, None, sessions
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        try:
            for _ in range(self.sessions):
                raw, _ = self.listener.accept()
                with self.ctx.wrap_socket(raw, server_side=True) as conn:
                    conn.settimeout(5)
                    self.script(Conn(conn))
        except Exception as exc:  # noqa: BLE001 - o teste confere self.error
            self.error = exc
        finally:
            self.listener.close()

    def join(self):
        self.thread.join(5)
        if self.error:
            raise self.error


class Conn:
    def __init__(self, sock):
        self.sock = sock
        self.buf = bytearray()

    def send(self, msg):
        self.sock.sendall(frame(msg))

    def recv(self):
        while True:
            msg = pop_frame(self.buf)
            if msg is not None:
                return msg
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("cliente fechou")
            self.buf += chunk

    def peer_der(self):
        return self.sock.getpeercert(binary_form=True)
