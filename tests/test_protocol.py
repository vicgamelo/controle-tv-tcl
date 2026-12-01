import unittest

from controle_tv.protocol import fb, first, frame, fv, parse, pop_frame, read_varint, varint


class ProtocolTest(unittest.TestCase):
    def test_varint_roundtrip(self):
        for n in (0, 1, 127, 128, 300, 622, 2 ** 32, 2 ** 63):
            self.assertEqual(read_varint(varint(n), 0), (n, len(varint(n))))

    def test_known_encoding(self):
        # tecla HOME (3), toque simples (3): os mesmos bytes que o app oficial manda
        self.assertEqual(fb(10, fv(1, 3) + fv(2, 3)), bytes([82, 4, 8, 3, 16, 3]))
        self.assertEqual(varint(300), b"\xac\x02")

    def test_parse_nested_and_repeated(self):
        msg = fb(1, fv(1, 622) + fb(2, fb(5, b"atvremote"))) + fv(7, 1) + fv(7, 2)
        fields = parse(msg)
        self.assertEqual(fields[7], [1, 2])
        inner = parse(fields[1][0])
        self.assertEqual(first(inner, 1), 622)
        self.assertEqual(first(parse(first(inner, 2)), 5), b"atvremote")
        self.assertIsNone(first(inner, 99))

    def test_parse_truncated_does_not_raise(self):
        msg = fb(1, b"abcdef")
        for cut in range(len(msg)):
            parse(msg[:cut])
        self.assertEqual(parse(b"\x0a\x10abc"), {})  # tamanho maior que o que veio

    def test_pop_frame_handles_partial_and_multiple(self):
        a, b = frame(b"x" * 200), frame(b"segunda")
        buf = bytearray(a[:50])
        self.assertIsNone(pop_frame(buf))
        buf += a[50:] + b[:3]
        self.assertEqual(pop_frame(buf), b"x" * 200)
        self.assertIsNone(pop_frame(buf))
        buf += b[3:]
        self.assertEqual(pop_frame(buf), b"segunda")
        self.assertEqual(buf, b"")
        self.assertIsNone(pop_frame(bytearray()))


if __name__ == "__main__":
    unittest.main()
