// Certificado do controle: a TV identifica o controle pareado por ele.
import 'dart:convert';
import 'dart:io';
import 'dart:isolate';
import 'dart:typed_data';

import 'package:basic_utils/basic_utils.dart';

class Identity {
  Identity(this.certPem, this.keyPem);

  final String certPem;
  final String keyPem;

  static Future<Identity> load(Directory dir) async {
    final cert = File('${dir.path}/cert.pem'), key = File('${dir.path}/key.pem');
    if (await cert.exists() && await key.exists()) {
      return Identity(await cert.readAsString(), await key.readAsString());
    }
    // gerar RSA 2048 em Dart puro leva alguns segundos: fora da thread da tela
    final made = await Isolate.run(generate);
    await dir.create(recursive: true);
    await key.writeAsString(made.keyPem, flush: true);
    await cert.writeAsString(made.certPem, flush: true);
    return made;
  }

  static Identity generate() {
    final pair = CryptoUtils.generateRSAKeyPair(keySize: 2048);
    final priv = pair.privateKey as RSAPrivateKey, pub = pair.publicKey as RSAPublicKey;
    final csr = X509Utils.generateRsaCsrPem({'CN': 'controle-tv'}, priv, pub);
    final cert = X509Utils.generateSelfSignedCertificate(priv, csr, 3650);
    return Identity(cert, CryptoUtils.encodeRSAPrivateKeyToPemPkcs1(priv));
  }

  Uint8List get der => pemToDer(certPem);

  /// Abre TLS com a TV apresentando o certificado do controle.
  Future<SecureSocket> connect(String host, int port, {Duration timeout = const Duration(seconds: 5)}) {
    final ctx = SecurityContext(withTrustedRoots: false)
      ..useCertificateChainBytes(utf8.encode(certPem))
      ..usePrivateKeyBytes(utf8.encode(keyPem));
    // a TV usa certificado autoassinado
    return SecureSocket.connect(host, port, context: ctx, onBadCertificate: (_) => true, timeout: timeout);
  }
}

Uint8List pemToDer(String pem) {
  // o basic_utils gera PEM com \r\n
  final body = pem
      .split(RegExp(r'\r?\n'))
      .map((l) => l.trim())
      .where((l) => l.isNotEmpty && !l.startsWith('-----'))
      .join();
  return base64.decode(body);
}

(int, int, int) _tlv(List<int> d, int i) {
  final tag = d[i];
  var size = d[i + 1];
  i += 2;
  if (size & 0x80 != 0) {
    final n = size & 0x7F;
    size = 0;
    for (var k = 0; k < n; k++) {
      size = size << 8 | d[i + k];
    }
    i += n;
  }
  return (tag, i, i + size);
}

BigInt _uint(List<int> bytes) {
  var n = BigInt.zero;
  for (final b in bytes) {
    n = (n << 8) | BigInt.from(b);
  }
  return n;
}

/// (módulo, expoente) da chave RSA de um certificado X.509 em DER.
(BigInt, BigInt) rsaPublic(List<int> der) {
  final cert = _tlv(der, 0);
  final tbs = _tlv(der, cert.$2);
  final items = <(int, int, int)>[];
  var i = tbs.$2;
  while (i < tbs.$3) {
    final item = _tlv(der, i);
    items.add(item);
    i = item.$3;
  }
  final fields = items.first.$1 == 0xA0 ? items.sublist(1) : items; // versão explícita é opcional
  final spki = fields[5]; // serial, algoritmo, emissor, validade, sujeito, chave
  final alg = _tlv(der, spki.$2);
  final bits = _tlv(der, alg.$3);
  final key = _tlv(der, bits.$2 + 1); // pula o byte de bits não usados
  final mod = _tlv(der, key.$2);
  final exp = _tlv(der, mod.$3);
  return (_uint(der.sublist(mod.$2, mod.$3)), _uint(der.sublist(exp.$2, exp.$3)));
}
