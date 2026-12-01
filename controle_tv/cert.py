"""Certificado do cliente: a TV identifica o controle pareado por ele."""
import os
import socket
import ssl
import subprocess
from pathlib import Path


class Identity:
    def __init__(self, directory):
        self.dir = Path(directory)
        self.cert = self.dir / "cert.pem"
        self.key = self.dir / "key.pem"

    def ensure(self):
        """Gera um certificado RSA autoassinado na primeira execução."""
        if self.cert.exists() and self.key.exists():
            return
        self.dir.mkdir(parents=True, exist_ok=True)
        base = ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-sha256", "-days", "3650",
                "-keyout", str(self.key), "-out", str(self.cert), "-subj", "/CN=controle-tv"]
        for flag in ("-noenc", "-nodes"):  # -nodes saiu das versões novas do openssl
            try:
                done = subprocess.run(base + [flag], capture_output=True)
            except FileNotFoundError:
                raise SystemExit("O comando `openssl` é necessário para gerar o certificado.")
            if done.returncode == 0:
                os.chmod(self.key, 0o600)
                return
        raise SystemExit("Não consegui gerar o certificado com o openssl.")

    def der(self):
        return ssl.PEM_cert_to_DER_cert(self.cert.read_text())

    def connect(self, host, port, timeout=5):
        """Abre TLS com a TV apresentando o certificado do controle."""
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE  # a TV usa certificado autoassinado
        try:
            ctx.set_ciphers("DEFAULT:@SECLEVEL=0")
        except ssl.SSLError:
            pass
        ctx.load_cert_chain(self.cert, self.key)
        raw = socket.create_connection((host, port), timeout=timeout)
        try:
            return ctx.wrap_socket(raw)
        except Exception:
            raw.close()
            raise


def _tlv(data, i):
    tag, size = data[i], data[i + 1]
    i += 2
    if size & 0x80:
        n = size & 0x7F
        size = int.from_bytes(data[i:i + n], "big")
        i += n
    return tag, i, i + size


def rsa_public(der):
    """(módulo, expoente) da chave RSA de um certificado X.509 em DER."""
    _, start, _ = _tlv(der, 0)            # Certificate
    _, start, end = _tlv(der, start)      # tbsCertificate
    items, i = [], start
    while i < end:
        tag, cs, ce = _tlv(der, i)
        items.append((tag, cs, ce))
        i = ce
    if items[0][0] == 0xA0:               # versão explícita é opcional
        items = items[1:]
    spki = items[5]                       # serial, algoritmo, emissor, validade, sujeito, chave
    _, _, alg_end = _tlv(der, spki[1])
    _, bits, _ = _tlv(der, alg_end)       # BIT STRING
    _, key, _ = _tlv(der, bits + 1)       # pula o byte de bits não usados
    _, ns, ne = _tlv(der, key)
    _, es, ee = _tlv(der, ne)
    return int.from_bytes(der[ns:ne], "big"), int.from_bytes(der[es:ee], "big")
