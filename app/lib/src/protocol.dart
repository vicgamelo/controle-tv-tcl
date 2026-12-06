// Protobuf mínimo e enquadramento do protocolo Android TV Remote v2.
//
// Mesma ideia do protocol.py do servidor: só o necessário para montar e ler
// os poucos campos usados, sem depender de um gerador de protobuf.
import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

Uint8List varint(int n) {
  final out = BytesBuilder();
  var v = n;
  while (true) {
    final byte = v & 0x7F;
    v = v >>> 7;
    out.addByte(byte | (v != 0 ? 0x80 : 0));
    if (v == 0) return out.toBytes();
  }
}

/// Campo inteiro (wire type 0).
Uint8List fv(int num, int value) => _join([varint(num << 3), varint(value)]);

/// Campo de bytes, texto ou submensagem (wire type 2).
Uint8List fb(int num, List<int> data) => _join([varint(num << 3 | 2), varint(data.length), data]);

/// Campo de texto em UTF-8.
Uint8List fs(int num, String text) => fb(num, utf8.encode(text));

Uint8List cat(List<List<int>> parts) => _join(parts);

Uint8List _join(List<List<int>> parts) {
  final out = BytesBuilder(copy: false);
  for (final p in parts) {
    out.add(p);
  }
  return out.toBytes();
}

/// Lê um varint a partir de [i]; devolve (valor, próximo índice) ou null se faltar byte.
(int, int)? readVarint(List<int> buf, int i) {
  var shift = 0;
  var n = 0;
  while (true) {
    if (i >= buf.length || shift > 63) return null;
    final byte = buf[i++];
    n |= (byte & 0x7F) << shift;
    if (byte & 0x80 == 0) return (n, i);
    shift += 7;
  }
}

/// Campos de uma mensagem: número -> valores (int ou Uint8List).
typedef Fields = Map<int, List<Object>>;

/// Lê uma mensagem; para no primeiro campo inválido em vez de lançar erro.
Fields parse(List<int> buf) {
  final out = <int, List<Object>>{};
  var i = 0;
  while (i < buf.length) {
    final tag = readVarint(buf, i);
    if (tag == null) break;
    final num = tag.$1 >> 3, wire = tag.$1 & 7;
    i = tag.$2;
    Object value;
    if (wire == 0) {
      final v = readVarint(buf, i);
      if (v == null) break;
      value = v.$1;
      i = v.$2;
    } else if (wire == 2) {
      final size = readVarint(buf, i);
      if (size == null || size.$2 + size.$1 > buf.length) break;
      value = Uint8List.fromList(buf.sublist(size.$2, size.$2 + size.$1));
      i = size.$2 + size.$1;
    } else if (wire == 5 || wire == 1) {
      final size = wire == 5 ? 4 : 8;
      if (i + size > buf.length) break;
      value = Uint8List.fromList(buf.sublist(i, i + size));
      i += size;
    } else {
      break;
    }
    out.putIfAbsent(num, () => []).add(value);
  }
  return out;
}

int? intField(Fields f, int num) {
  final v = f[num]?.first;
  return v is int ? v : null;
}

Uint8List? bytesField(Fields f, int num) {
  final v = f[num]?.first;
  return v is Uint8List ? v : null;
}

Fields msgField(Fields f, int num) => parse(bytesField(f, num) ?? Uint8List(0));

String? textField(Fields f, int num) {
  final v = bytesField(f, num);
  return v == null ? null : utf8.decode(v, allowMalformed: true);
}

/// Cada mensagem vai precedida do seu tamanho em varint.
Uint8List frame(List<int> msg) => _join([varint(msg.length), msg]);

/// Junta os pedaços que chegam do socket e devolve mensagens completas.
class FrameReader {
  final _buf = <int>[];

  List<Uint8List> add(List<int> data) {
    _buf.addAll(data);
    final out = <Uint8List>[];
    while (true) {
      final size = readVarint(_buf, 0);
      if (size == null || _buf.length < size.$2 + size.$1) return out;
      out.add(Uint8List.fromList(_buf.sublist(size.$2, size.$2 + size.$1)));
      _buf.removeRange(0, size.$2 + size.$1);
    }
  }
}

/// Transforma o fluxo de bytes do socket em fluxo de mensagens.
Stream<Uint8List> messages(Stream<List<int>> bytes) {
  final reader = FrameReader();
  return bytes.expand(reader.add);
}
