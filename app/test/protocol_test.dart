import 'dart:typed_data';

import 'package:controle_tv/src/protocol.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('varint ida e volta', () {
    for (final n in [0, 1, 127, 128, 300, 622, 1 << 32]) {
      final enc = varint(n);
      expect(readVarint(enc, 0), (n, enc.length));
    }
    expect(varint(300), [0xAC, 0x02]);
  });

  test('tecla HOME igual ao que o app oficial manda', () {
    expect(fb(10, cat([fv(1, 3), fv(2, 3)])), [82, 4, 8, 3, 16, 3]);
  });

  test('lê mensagem aninhada e campos repetidos', () {
    final msg = cat([fb(1, cat([fv(1, 622), fb(2, fs(5, 'atvremote'))])), fv(7, 1), fv(7, 2)]);
    final f = parse(msg);
    expect(f[7], [1, 2]);
    final inner = msgField(f, 1);
    expect(intField(inner, 1), 622);
    expect(textField(msgField(inner, 2), 5), 'atvremote');
    expect(intField(inner, 99), isNull);
  });

  test('mensagem cortada não quebra', () {
    final msg = fb(1, [1, 2, 3, 4, 5, 6]);
    for (var cut = 0; cut < msg.length; cut++) {
      parse(msg.sublist(0, cut));
    }
    expect(parse([0x0a, 0x10, 1, 2, 3]), isEmpty);
  });

  test('FrameReader junta pedaços e separa mensagens', () {
    final a = frame(Uint8List(200)..fillRange(0, 200, 7)), b = frame([1, 2, 3]);
    final r = FrameReader();
    expect(r.add(a.sublist(0, 50)), isEmpty);
    final got = r.add([...a.sublist(50), ...b.sublist(0, 2)]);
    expect(got.single.length, 200);
    expect(r.add(b.sublist(2)).single, [1, 2, 3]);
  });
}
