"""Descoberta da TV na rede por mDNS (serviço _androidtvremote2._tcp)."""
import select
import socket
import struct
import time

GROUP, MDNS_PORT = "224.0.0.251", 5353
SERVICE = "_androidtvremote2._tcp.local"
A, PTR, SRV = 1, 12, 33


def encode_name(name):
    return b"".join(bytes([len(p)]) + p for p in (part.encode() for part in name.split("."))) + b"\0"


def build_query(service=SERVICE, unicast=True):
    qclass = 1 | (0x8000 if unicast else 0)  # bit QU: pede resposta direta para quem perguntou
    return struct.pack("!6H", 0, 0, 1, 0, 0, 0) + encode_name(service) + struct.pack("!2H", PTR, qclass)


def read_name(buf, i):
    """Lê um nome DNS (com ponteiros de compressão); devolve (rótulos, próximo índice)."""
    labels, end, hops = [], None, 0
    while True:
        size = buf[i]
        if size & 0xC0 == 0xC0:
            if end is None:
                end = i + 2
            i = (size & 0x3F) << 8 | buf[i + 1]
            hops += 1
            if hops > 20:
                raise ValueError("ponteiros em laço")
            continue
        i += 1
        if size == 0:
            return labels, (end if end is not None else i)
        labels.append(bytes(buf[i:i + size]).decode("utf-8", "replace"))
        i += size


def parse_response(buf):
    """Registros de um pacote DNS como [(tipo, rótulos do nome, valor)]."""
    questions, *counts = struct.unpack("!4H", buf[4:12])
    i = 12
    for _ in range(questions):
        _, i = read_name(buf, i)
        i += 4
    records = []
    for _ in range(sum(counts)):
        name, i = read_name(buf, i)
        rtype, _, _, size = struct.unpack("!HHIH", buf[i:i + 10])
        i += 10
        if rtype == PTR:
            value, _ = read_name(buf, i)
        elif rtype == SRV:
            target, _ = read_name(buf, i + 6)
            value = (struct.unpack("!H", buf[i + 4:i + 6])[0], target)
        elif rtype == A and size == 4:
            value = socket.inet_ntoa(bytes(buf[i:i + 4]))
        else:
            value = None
        records.append((rtype, name, value))
        i += size
    return records


def tvs_in(buf, sender):
    """TVs anunciadas em um pacote mDNS; sem registro A, vale o IP de quem respondeu."""
    try:
        records = parse_response(buf)
    except (IndexError, ValueError, struct.error):
        return []
    service = SERVICE.split(".")
    found = []
    for rtype, name, instance in records:
        if rtype != PTR or [p.lower() for p in name] != service or not instance:
            continue
        port, target = next((v for t, n, v in records if t == SRV and n == instance), (6466, None))
        host = next((v for t, n, v in records if t == A and n == target), sender)
        found.append({"name": instance[0], "host": host, "port": port})
    return found


def discover(timeout=2.5):
    """Procura TVs na rede local; devolve [{"name", "host", "port"}]."""
    socks = []
    query = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    query.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
    socks.append(query)
    try:  # algumas TVs ignoram o QU e respondem só no grupo multicast
        listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if hasattr(socket, "SO_REUSEPORT"):
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        listener.bind(("", MDNS_PORT))
        listener.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                            socket.inet_aton(GROUP) + socket.inet_aton("0.0.0.0"))
        socks.append(listener)
    except OSError:
        pass
    found = {}
    try:
        deadline = time.time() + timeout
        next_query = 0
        while time.time() < deadline:
            if time.time() >= next_query:
                for unicast in (True, False):
                    try:
                        query.sendto(build_query(unicast=unicast), (GROUP, MDNS_PORT))
                    except OSError:
                        pass
                next_query = time.time() + 1
            ready, _, _ = select.select(socks, [], [], 0.25)
            for sock in ready:
                data, addr = sock.recvfrom(9000)
                for tv in tvs_in(data, addr[0]):
                    found.setdefault(tv["host"], tv)
            if found and time.time() > deadline - timeout + 1:
                break  # já achou e deu 1 s para outras TVs responderem
    finally:
        for sock in socks:
            sock.close()
    return list(found.values())
