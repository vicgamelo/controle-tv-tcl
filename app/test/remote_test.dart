import 'dart:io';
import 'dart:typed_data';

import 'package:controle_tv/src/cert.dart';
import 'package:controle_tv/src/protocol.dart';
import 'package:controle_tv/src/remote.dart';
import 'package:flutter_test/flutter_test.dart';

import 'fake_tv.dart';

Identity fixture(String name) => Identity(
      File('test/fixtures/$name-cert.pem').readAsStringSync(),
      File('test/fixtures/$name-key.pem').readAsStringSync(),
    );

final configure = fb(1, cat([fv(1, 639), fb(2, cat([fs(1, 'UnionTV'), fs(2, 'TCL')]))]));

Uint8List fieldMsg({required int imeCounter, required int fieldCounter, String package = 'com.google.android.gms'}) =>
    fb(20, cat([fb(1, cat([fv(1, imeCounter), fv(2, 145), fs(12, package)])), fb(2, cat([fv(1, fieldCounter), fv(5, 1)]))]));

Future<bool> waitFor(bool Function() check, {Duration timeout = const Duration(seconds: 3)}) async {
  final end = DateTime.now().add(timeout);
  while (!check() && DateTime.now().isBefore(end)) {
    await Future.delayed(const Duration(milliseconds: 20));
  }
  return check();
}

void main() {
  final client = fixture('controle'), tv = fixture('tv');

  group('mensagens da TV', () {
    late Remote remote;
    late List<Uint8List> written;

    setUp(() {
      remote = Remote('tv', client, paired: false);
      written = [];
      remote.onWrite = written.add;
    });

    test('configure negocia recursos e lê o modelo', () {
      remote.handle(parse(configure));
      final reply = msgOf(written.single, 1);
      expect(intField(reply, 1), 639 & features);
      expect(textField(msgField(reply, 2), 5), 'atvremote');
      expect(remote.model, 'TCL UnionTV');
    });

    test('set_active conecta e marca como pareado', () {
      final changes = <bool>[];
      final r = Remote('tv', client, paired: false, onPairedChanged: changes.add)..onWrite = written.add;
      r.handle(parse(fb(2, const [])));
      expect(intField(msgOf(written.single, 2), 1), features);
      expect((r.connected, r.paired), (true, true));
      expect(changes, [true]);
    });

    test('ping respondido com o mesmo valor', () {
      remote.handle(parse(fb(8, fv(1, 42))));
      expect(intField(msgOf(written.single, 9), 1), 42);
    });

    test('estado: app, ligada, volume', () {
      remote.handle(parse(fb(20, fb(1, fs(12, 'com.netflix.ninja')))));
      remote.handle(parse(fb(40, fv(1, 1))));
      remote.handle(parse(fb(50, cat([fv(6, 100), fv(7, 25), fv(8, 1)]))));
      expect((remote.app, remote.on, remote.volume, remote.muted), ('com.netflix.ninja', true, 25, true));
      remote.handle(parse(fb(40, const []))); // proto3 omite o false
      expect(remote.on, false);
    });

    test('campo de texto: o contador do campo vale, não o 1/1 que vem depois', () {
      // sequência real da TCL com o campo de senha aberto
      remote.handle(parse(fieldMsg(imeCounter: 1, fieldCounter: 62)));
      remote.handle(parse(fb(21, cat([fv(1, 1), fv(2, 1)]))));
      expect((remote.imeCounter, remote.fieldCounter, remote.keyboard), (1, 62, true));
    });

    test('show_request e conteúdo do campo sem guardar o texto', () {
      remote.handle(parse(fb(22, fb(2, cat([fv(1, 9), fs(2, 'Sénha1')])))));
      expect((remote.fieldCounter, remote.fieldLength), (9, 6));
    });

    test('batch_edit sozinho preenche contadores desconhecidos', () {
      remote.handle(parse(fb(21, cat([fv(1, 5), fv(2, 8)]))));
      expect((remote.imeCounter, remote.fieldCounter), (5, 8));
    });

    test('teclado fechado esquece o campo', () {
      remote.handle(parse(fieldMsg(imeCounter: 3, fieldCounter: 82, package: 'com.a')));
      remote.handle(parse(fb(20, fb(1, fs(12, 'com.a')))));
      expect((remote.fieldCounter, remote.keyboard, remote.app), (null, false, 'com.a'));
    });

    test('texto exige campo aberto e vai exatamente como digitado', () async {
      remote.handle(parse(fb(2, const [])));
      written.clear();
      expect(await remote.sendText('abc'), false);
      remote.handle(parse(fieldMsg(imeCounter: 3, fieldCounter: 7)));
      expect(await remote.sendText('Ab#ç 9'), true);
      final edit = msgOf(written.single, 21);
      expect((intField(edit, 1), intField(edit, 2)), (3, 7));
      final info = msgField(edit, 3), obj = msgField(info, 2);
      expect((intField(info, 1), intField(obj, 1), intField(obj, 2), textField(obj, 3)), (1, 6, 6, 'Ab#ç 9'));
    });

    test('sem conexão o comando falha depois de esperar', () async {
      remote.paired = true;
      final start = DateTime.now();
      expect(await remote.send(fv(1, 1), wait: const Duration(milliseconds: 200)), false);
      expect(DateTime.now().difference(start).inMilliseconds, greaterThanOrEqualTo(150));
    });
  });

  group('conexão com a TV de mentira', () {
    test('sessão completa, e tecla durante a reconexão chega', () async {
      final keysSeen = <int?>[];
      var sessions = 0;
      final server = await FakeTv.start(tv, client, (conn) async {
        sessions++;
        conn.send(configure);
        await conn.next();
        conn.send(fb(2, const []));
        await conn.next();
        if (sessions == 1) return; // a TV derruba logo a primeira conexão
        conn.send(fieldMsg(imeCounter: 2, fieldCounter: 40));
        keysSeen.add(intField(msgOf(await conn.next(), 10), 1));
        conn.send(fb(8, fv(1, 7)));
        expect(intField(msgOf(await conn.next(), 9), 1), 7);
      }, sessions: 2);
      final remote = Remote('127.0.0.1', client, port: server.port, paired: true);
      remote.start();
      expect(await waitFor(() => sessions == 1 && !remote.connected), true);
      expect(await remote.key(3), true);
      await server.done;
      await remote.stop();
      expect(keysSeen, [3]);
      expect(remote.fieldCounter, 40);
      expect(remote.needsPairing, false);
    });

    test('TV que corta sempre pede novo pareamento', () async {
      final ctxServer = await ServerSocket.bind('127.0.0.1', 0);
      ctxServer.listen((s) => s.destroy());
      final changes = <bool>[];
      final remote = Remote('127.0.0.1', client, port: ctxServer.port, paired: true, onPairedChanged: changes.add)
        ..retryDelay = const Duration(milliseconds: 20);
      remote.start();
      expect(await waitFor(() => remote.needsPairing, timeout: const Duration(seconds: 5)), true);
      expect(changes, [false]);
      await remote.stop();
      await ctxServer.close();
    });

    test('TV desligada continua tentando sem pedir pareamento', () async {
      final closed = await ServerSocket.bind('127.0.0.1', 0);
      final port = closed.port;
      await closed.close();
      final remote = Remote('127.0.0.1', client, port: port, paired: true)..retryDelay = const Duration(milliseconds: 20);
      remote.start();
      expect(await waitFor(() => remote.error != null), true);
      await Future.delayed(const Duration(milliseconds: 300));
      expect(remote.needsPairing, false);
      expect(remote.error, contains('inacessível'));
      await remote.stop();
    });
  });
}
