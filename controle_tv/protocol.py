"""Protobuf mínimo e enquadramento do protocolo Android TV Remote v2.

As mensagens do protocolo são protobuf simples; aqui só existe o necessário
para montar e ler os poucos campos usados, sem depender da lib `protobuf`.
"""


def varint(n):
    out = bytearray()
    while True:
        byte = n & 0x7F
        n >>= 7
        out.append(byte | (0x80 if n else 0))
        if not n:
            return bytes(out)


def fv(num, value):
    """Campo inteiro (wire type 0)."""
    return varint(num << 3) + varint(value)


def fb(num, data):
    """Campo de bytes, string ou submensagem (wire type 2)."""
    return varint(num << 3 | 2) + varint(len(data)) + data


def read_varint(buf, i):
    shift = n = 0
    while True:
        byte = buf[i]
        i += 1
        n |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return n, i
        shift += 7


def parse(buf):
    """Lê uma mensagem em {número do campo: [valores]}; para no primeiro campo inválido."""
    out, i = {}, 0
    try:
        while i < len(buf):
            tag, i = read_varint(buf, i)
            num, wire = tag >> 3, tag & 7
            if wire == 0:
                value, i = read_varint(buf, i)
            elif wire == 2:
                size, i = read_varint(buf, i)
                if i + size > len(buf):
                    break
                value, i = bytes(buf[i:i + size]), i + size
            elif wire == 5:
                value, i = bytes(buf[i:i + 4]), i + 4
            elif wire == 1:
                value, i = bytes(buf[i:i + 8]), i + 8
            else:
                break
            out.setdefault(num, []).append(value)
    except IndexError:
        pass
    return out


def first(fields, num, default=None):
    return fields.get(num, [default])[0]


def frame(msg):
    """Cada mensagem vai precedida do seu tamanho em varint."""
    return varint(len(msg)) + msg


def pop_frame(buf):
    """Tira uma mensagem completa do início do bytearray, ou devolve None."""
    try:
        size, i = read_varint(buf, 0)
    except IndexError:
        return None
    if len(buf) < i + size:
        return None
    msg = bytes(buf[i:i + size])
    del buf[:i + size]
    return msg
