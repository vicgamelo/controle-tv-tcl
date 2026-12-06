// TV de mentira para os testes: TLS exigindo o certificado do controle.
import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:controle_tv/src/cert.dart';
import 'package:controle_tv/src/protocol.dart';

class TvConn {
  TvConn(this.socket) : _msgs = StreamIterator(messages(socket));
  final SecureSocket socket;
  final StreamIterator<Uint8List> _msgs;

  Future<Uint8List> next() async {
    if (!await _msgs.moveNext().timeout(const Duration(seconds: 5))) throw StateError('controle fechou');
    return _msgs.current;
  }

  void send(List<int> msg) => socket.add(frame(msg));

  List<int>? get peerDer => socket.peerCertificate?.der;
}

class FakeTv {
  FakeTv._(this._server, this.done);
  final SecureServerSocket _server;
  final Future<void> done;
  int get port => _server.port;

  /// Atende [sessions] conexões seguidas, rodando [script] em cada uma.
  static Future<FakeTv> start(Identity tv, Identity client, Future<void> Function(TvConn) script, {int sessions = 1}) async {
    final ctx = SecurityContext(withTrustedRoots: false)
      ..useCertificateChainBytes(utf8.encode(tv.certPem))
      ..usePrivateKeyBytes(utf8.encode(tv.keyPem))
      ..setTrustedCertificatesBytes(utf8.encode(client.certPem));
    final server = await SecureServerSocket.bind('127.0.0.1', 0, ctx, requireClientCertificate: true);
    final done = Completer<void>();
    var served = 0;
    late StreamSubscription<SecureSocket> sub;
    sub = server.listen((sock) async {
      try {
        await script(TvConn(sock));
        await sock.flush();
        await sock.close();
      } catch (e, st) {
        if (!done.isCompleted) done.completeError(e, st);
      }
      if (++served >= sessions) {
        await sub.cancel();
        await server.close();
        if (!done.isCompleted) done.complete();
      }
    });
    return FakeTv._(server, done.future.timeout(const Duration(seconds: 10)));
  }
}

Uint8List cat2(int status) => cat([fv(1, 2), fv(2, status)]);
Uint8List fbEmpty(int n) => fb(n, const []);
Fields msgOf(List<int> msg, int n) => msgField(parse(msg), n);
Fields msgOf2(Object? fields, int n) => msgField(fields as Fields, n);
Uint8List? bytesOf(Fields f, int n) => bytesField(f, n);
String? textOf(Object? f, int n) => textField(f as Fields, n);
int? intOf(Fields f, int n) => intField(f, n);
String hex(List<int> b) => b.map((x) => x.toRadixString(16).padLeft(2, '0')).join();
