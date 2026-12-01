import socket
import struct
import unittest

from controle_tv.discovery import PTR, SERVICE, build_query, encode_name, parse_response, read_name, tvs_in


def record(name, rtype, rdata):
    return name + struct.pack("!HHIH", rtype, 0x8001, 120, len(rdata)) + rdata


def pointer(offset):
    return struct.pack("!H", 0xC000 | offset)


def announcement(with_address=True, name="TV do quarto"):
    """Resposta mDNS como a de uma Android TV, com compressão de nomes."""
    packet = bytearray(struct.pack("!6H", 0, 0x8400, 0, 1, 0, 2 if with_address else 1))
    service_at = len(packet)
    instance_at = service_at + len(encode_name(SERVICE)) + 10
    packet += record(encode_name(SERVICE), PTR, bytes([len(name.encode())]) + name.encode() + pointer(service_at))
    srv_data_at = len(packet) + 2 + 10
    packet += record(pointer(instance_at), 33, struct.pack("!3H", 0, 0, 6466) + encode_name("Android.local"))
    if with_address:
        packet += record(pointer(srv_data_at + 6), 1, socket.inet_aton("192.168.18.11"))
    return bytes(packet)


class DiscoveryTest(unittest.TestCase):
    def test_query_asks_for_the_remote_service_with_unicast_reply(self):
        query = build_query()
        labels, end = read_name(query, 12)
        self.assertEqual(".".join(labels), SERVICE)
        self.assertEqual(struct.unpack("!2H", query[end:end + 4]), (PTR, 0x8001))
        self.assertEqual(struct.unpack("!2H", build_query(unicast=False)[end:end + 4]), (PTR, 1))

    def test_announcement_with_compressed_names(self):
        self.assertEqual(tvs_in(announcement(), "10.0.0.9"),
                         [{"name": "TV do quarto", "host": "192.168.18.11", "port": 6466}])

    def test_without_address_record_uses_sender(self):
        self.assertEqual(tvs_in(announcement(with_address=False), "10.0.0.9"),
                         [{"name": "TV do quarto", "host": "10.0.0.9", "port": 6466}])

    def test_accents_in_tv_name(self):
        self.assertEqual(tvs_in(announcement(name="Televisão da sala"), "x")[0]["name"], "Televisão da sala")

    def test_other_services_and_garbage_are_ignored(self):
        other = bytearray(struct.pack("!6H", 0, 0x8400, 0, 1, 0, 0))
        other += record(encode_name("_googlecast._tcp.local"), PTR, encode_name("Sala._googlecast._tcp.local"))
        self.assertEqual(tvs_in(bytes(other), "x"), [])
        for junk in (b"", b"\x00" * 5, announcement()[:40], b"\xff" * 64):
            self.assertEqual(tvs_in(junk, "x"), [])

    def test_pointer_loop_is_rejected(self):
        packet = struct.pack("!6H", 0, 0x8400, 0, 1, 0, 0) + pointer(12)
        with self.assertRaises(ValueError):
            read_name(packet, 12)
        self.assertEqual(tvs_in(packet + b"\x00" * 10, "x"), [])

    def test_parse_response_skips_questions(self):
        question = encode_name(SERVICE) + struct.pack("!2H", PTR, 1)
        answer = record(encode_name(SERVICE), PTR, encode_name("Sala." + SERVICE))
        packet = struct.pack("!6H", 0, 0x8400, 1, 1, 0, 0) + question + answer
        self.assertEqual(parse_response(packet), [(PTR, SERVICE.split("."), ["Sala"] + SERVICE.split("."))])
        self.assertEqual(tvs_in(packet, "10.0.0.9"), [{"name": "Sala", "host": "10.0.0.9", "port": 6466}])


if __name__ == "__main__":
    unittest.main()
