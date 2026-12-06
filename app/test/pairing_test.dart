import 'dart:convert';
import 'dart:io';

import 'package:basic_utils/basic_utils.dart' show X509Utils;
import 'package:controle_tv/src/cert.dart';
import 'package:controle_tv/src/pairing.dart';
import 'package:flutter_test/flutter_test.dart';

import 'fake_tv.dart';

Identity fixture(String name) => Identity(
      File('test/fixtures/$name-cert.pem').readAsStringSync(),
      File('test/fixtures/$name-key.pem').readAsStringSync(),
    );

void main() {
  // valores calculados pela implementação Python do servidor (controle_tv/pairing.py)
  final expected = jsonDecode(File('test/fixtures/esperado.json').readAsStringSync()) as Map<String, dynamic>;
  final client = fixture('controle'), tv = fixture('tv');

  test('chave pública lida do certificado bate com o openssl', () {
    final (mod, exp) = rsaPublic(client.der);
    expect(mod.toRadixString(16), expected['modulus']);
    expect(exp.toInt(), 65537);
  });

  test('segredo do pareamento igual ao do servidor Python', () {
    final codes = expected.keys.where((k) => k.length == 6);
    expect(codes, hasLength(2)); // um deles com zero à esquerda nos 2 últimos bytes
    for (final code in codes) {
      for (final typed in [code, code.toLowerCase(), ' ${code.substring(0, 3)}-${code.substring(3)} ']) {
        final secret = pairingSecret(client.der, tv.der, typed);
        expect(secret.map((b) => b.toRadixString(16).padLeft(2, '0')).join(), expected[code]);
      }
    }
  });

  test('código errado ou malformado é recusado', () {
    final code = expected.keys.firstWhere((k) => k.length == 6);
    final wrong = ((int.parse(code.substring(0, 2), radix: 16) + 1) % 256).toRadixString(16).padLeft(2, '0') + code.substring(2);
    for (final typed in [wrong, '', '12345', '1234567', 'ZZZZZZ']) {
      expect(() => pairingSecret(client.der, tv.der, typed), throwsA(isA<PairingError>()), reason: typed);
    }
  });

  test('certificado gerado no celular é válido e serve para TLS', () {
    final made = Identity.generate();
    final (mod, exp) = rsaPublic(made.der);
    expect(mod.bitLength, 2048);
    expect(exp.toInt(), 65537);
    expect(X509Utils.x509CertificateFromPem(made.certPem).tbsCertificate?.subject['2.5.4.3'], 'controle-tv');
    SecurityContext()
      ..useCertificateChainBytes(utf8.encode(made.certPem))
      ..usePrivateKeyBytes(utf8.encode(made.keyPem));
  }, timeout: const Timeout(Duration(minutes: 2)));

  test('pareamento completo contra uma TV de mentira', () async {
    final code = expected.keys.firstWhere((k) => k.length == 6);
    final seen = <String, Object?>{};
    final server = await FakeTv.start(tv, client, (conn) async {
      final ok = cat2(200);
      seen['names'] = msgOf(await conn.next(), 10);
      conn.send([...ok, ...fbEmpty(11)]);
      seen['options'] = msgOf(await conn.next(), 20);
      conn.send([...ok, ...fbEmpty(20)]);
      seen['config'] = msgOf(await conn.next(), 30);
      conn.send([...ok, ...fbEmpty(31)]);
      seen['secret'] = bytesOf(msgOf(await conn.next(), 40), 1);
      seen['client'] = conn.peerDer;
      conn.send([...ok, ...fbEmpty(41)]);
    });
    final pairing = Pairing('127.0.0.1', client, port: server.port);
    await pairing.start();
    await expectLater(pairing.finish('000000'), throwsA(isA<PairingError>())); // não derruba a sessão
    await pairing.finish(code);
    await server.done;
    expect(textOf(seen['names'], 1), 'atvremote');
    expect(intOf(msgOf2(seen['options'], 1), 1), 3); // hexadecimal
    expect(intOf(msgOf2(seen['config'], 1), 2), 6); // 6 símbolos
    expect(hex(seen['secret'] as List<int>), expected[code]);
    expect(seen['client'], client.der);
  });

  test('TV recusa o pareamento', () async {
    final server = await FakeTv.start(tv, client, (conn) async {
      await conn.next();
      conn.send(cat2(400));
    });
    final pairing = Pairing('127.0.0.1', client, port: server.port);
    await expectLater(pairing.start(), throwsA(isA<PairingError>()));
    await server.done;
  });
}
