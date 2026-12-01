import hashlib
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

from controle_tv.cert import Identity, rsa_public
from controle_tv.pairing import Pairing, pairing_secret
from controle_tv.protocol import fb, first, fv, parse

from .fake_tv import FakeTV


def openssl_modulus(cert):
    out = subprocess.run(["openssl", "x509", "-noout", "-modulus", "-in", str(cert)], capture_output=True, text=True)
    return int(out.stdout.strip().split("=")[1], 16)


@unittest.skipUnless(shutil.which("openssl"), "precisa do openssl")
class CertPairingTest(unittest.TestCase):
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

    def code_for(self, tail="BEEF"):
        """Código válido para o par de certificados, calculado de forma independente."""
        digest = hashlib.sha256()
        for identity in (self.client, self.tv):
            digest.update(bytes.fromhex("%X" % openssl_modulus(identity.cert)))
            digest.update(bytes.fromhex("010001"))
        digest.update(bytes.fromhex(tail))
        return "%02X%s" % (digest.digest()[0], tail), digest.digest()

    def test_identity_is_created_once_with_private_key_protected(self):
        self.assertEqual(stat.S_IMODE(self.client.key.stat().st_mode), 0o600)
        before = self.client.cert.read_bytes()
        self.client.ensure()
        self.assertEqual(self.client.cert.read_bytes(), before)

    def test_rsa_public_matches_openssl(self):
        modulus, exponent = rsa_public(self.client.der())
        self.assertEqual(modulus, openssl_modulus(self.client.cert))
        self.assertEqual(modulus.bit_length(), 2048)
        self.assertEqual(exponent, 65537)

    def test_secret_accepts_right_code_in_any_format(self):
        code, expected = self.code_for()
        for typed in (code, code.lower(), " %s-%s " % (code[:3], code[3:])):
            self.assertEqual(pairing_secret(self.client.der(), self.tv.der(), typed), expected)

    def test_secret_rejects_wrong_or_malformed_code(self):
        code, _ = self.code_for()
        wrong = "%02X%s" % ((int(code[:2], 16) + 1) % 256, code[2:])
        for typed in (wrong, "", "12345", "1234567", "ZZZZZZ"):
            with self.assertRaises(ValueError):
                pairing_secret(self.client.der(), self.tv.der(), typed)

    def test_full_pairing_against_fake_tv(self):
        code, expected = self.code_for("C0DE")
        seen = {}

        def script(conn):
            ok = fv(1, 2) + fv(2, 200)
            request = parse(conn.recv())
            seen["names"] = parse(first(request, 10))
            conn.send(ok + fb(11, b""))
            seen["options"] = parse(first(parse(conn.recv()), 20))
            conn.send(ok + fb(20, b""))
            seen["config"] = parse(first(parse(conn.recv()), 30))
            conn.send(ok + fb(31, b""))
            seen["secret"] = first(parse(first(parse(conn.recv()), 40)), 1)
            seen["client"] = conn.peer_der()
            conn.send(ok + fb(41, b""))

        tv = FakeTV(self.tv, self.client, script)
        pairing = Pairing("127.0.0.1", self.client, port=tv.port)
        pairing.start()
        with self.assertRaises(RuntimeError):  # código errado não derruba a sessão
            pairing.finish("000000" if code != "000000" else "111111")
        pairing.finish(code)
        tv.join()
        self.assertEqual(first(seen["names"], 1), b"atvremote")
        self.assertEqual(first(parse(first(seen["options"], 1)), 1), 3)   # hexadecimal
        self.assertEqual(first(parse(first(seen["config"], 1)), 2), 6)    # 6 símbolos
        self.assertEqual(seen["secret"], expected)
        self.assertEqual(seen["client"], self.client.der())

    def test_pairing_refused_by_tv(self):
        def script(conn):
            conn.recv()
            conn.send(fv(1, 2) + fv(2, 400))

        tv = FakeTV(self.tv, self.client, script)
        pairing = Pairing("127.0.0.1", self.client, port=tv.port)
        self.addCleanup(pairing.close)
        with self.assertRaises(RuntimeError):
            pairing.start()
        tv.join()

    def test_finish_without_start(self):
        with self.assertRaises(RuntimeError):
            Pairing("127.0.0.1", self.client, port=1).finish("ABCDEF")


if __name__ == "__main__":
    unittest.main()
