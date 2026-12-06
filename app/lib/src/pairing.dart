// Pareamento (porta 6467): a TV mostra um código e o controle prova que o leu.
import 'dart:async';
import 'dart:io';
import 'dart:typed_data';

import 'package:pointycastle/digests/sha256.dart';

import 'cert.dart';
import 'protocol.dart';

const pairingPort = 6467;
final _hex6 = fb(1, cat([fv(1, 3), fv(2, 6)])); // hexadecimal, 6 símbolos

class PairingError implements Exception {
  PairingError(this.message);
  final String message;
  @override
  String toString() => message;
}

Uint8List _hexBytes(BigInt n) {
  var text = n.toRadixString(16);
  if (text.length.isOdd) text = '0$text';
  return Uint8List.fromList([for (var i = 0; i < text.length; i += 2) int.parse(text.substring(i, i + 2), radix: 16)]);
}

/// Segredo que confirma o código: SHA-256 das duas chaves públicas + código.
///
/// O primeiro byte do código confere o próprio hash, então um código digitado
/// errado é recusado antes de mandar qualquer coisa para a TV.
Uint8List pairingSecret(List<int> clientDer, List<int> serverDer, String code) {
  final clean = code.replaceAll(RegExp(r'[^0-9a-zA-Z]'), '').toUpperCase();
  if (clean.length != 6 || !RegExp(r'^[0-9A-F]{6}$').hasMatch(clean)) {
    throw PairingError('O código tem 6 caracteres (0-9, A-F)');
  }
  final check = int.parse(clean.substring(0, 2), radix: 16);
  final tail = [for (var i = 2; i < 6; i += 2) int.parse(clean.substring(i, i + 2), radix: 16)];
  final input = BytesBuilder();
  for (final der in [clientDer, serverDer]) {
    final (mod, exp) = rsaPublic(der);
    input.add(_hexBytes(mod));
    input.add(_hexBytes(exp));
  }
  input.add(tail);
  final secret = SHA256Digest().process(input.toBytes());
  if (secret[0] != check) throw PairingError('Código incorreto, confira o que aparece na TV');
  return secret;
}

class Pairing {
  Pairing(this.host, this.identity, {this.port = pairingPort});

  final String host;
  final Identity identity;
  final int port;
  SecureSocket? _sock;
  StreamIterator<Uint8List>? _msgs;

  bool get started => _sock != null;

  Future<void> _send(List<int> body) async {
    _sock!.add(frame(cat([fv(1, 2), fv(2, 200), body])));
    await _sock!.flush();
  }

  Future<void> _recv() async {
    final ok = await _msgs!.moveNext().timeout(const Duration(seconds: 15), onTimeout: () => false);
    if (!ok) throw PairingError('A TV não respondeu ao pareamento');
    final status = intField(parse(_msgs!.current), 2) ?? 0;
    if (status != 200) throw PairingError('A TV recusou o pareamento (status $status)');
  }

  Future<void> close() async {
    final sock = _sock;
    _sock = null;
    _msgs = null;
    await sock?.close();
  }

  /// Pede o pareamento; ao terminar, a TV está mostrando o código.
  Future<void> start() async {
    await close();
    try {
      _sock = await identity.connect(host, port);
      _msgs = StreamIterator(messages(_sock!));
      await _send(fb(10, cat([fs(1, 'atvremote'), fs(2, 'Controle TV (Android)')])));
      await _recv();
      await _send(fb(20, cat([_hex6, fv(3, 1)])));
      await _recv();
      await _send(fb(30, cat([_hex6, fv(2, 1)])));
      await _recv();
    } on SocketException catch (e) {
      await close();
      throw PairingError('Não consegui falar com a TV (${e.message})');
    } catch (_) {
      await close();
      rethrow;
    }
  }

  Future<void> finish(String code) async {
    final sock = _sock;
    if (sock == null) throw PairingError('Inicie o pareamento primeiro');
    final serverDer = sock.peerCertificate?.der;
    if (serverDer == null) throw PairingError('A TV não mandou o certificado dela');
    final secret = pairingSecret(identity.der, serverDer, code); // código errado: sessão continua aberta
    try {
      await _send(fb(40, fb(1, secret)));
      await _recv();
    } finally {
      await close();
    }
  }
}
