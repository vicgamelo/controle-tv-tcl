// Conexão de controle (porta 6466): envia teclas e acompanha o estado da TV.
import 'dart:async';
import 'dart:io';

import 'package:flutter/foundation.dart';

import 'cert.dart';
import 'protocol.dart';

const remotePort = 6466;
const features = 615; // ping | teclas | ime | power | volume | links de app
const short = 3; // toque simples

/// Nomes usados na tela -> KeyEvent do Android.
const keys = <String, int>{
  'home': 3, 'back': 4, 'up': 19, 'down': 20, 'left': 21, 'right': 22,
  'ok': 23, 'vol_up': 24, 'vol_down': 25, 'power': 26, 'menu': 82,
  'mute': 164, 'play_pause': 85, 'rewind': 89, 'forward': 90,
  'ch_up': 166, 'ch_down': 167, 'input': 178, 'settings': 176, 'del': 67,
};

/// Caracteres que dá para mandar tecla a tecla, sem campo de texto aberto.
final Map<String, int> chars = {
  ' ': 62, '.': 56, ',': 55, '-': 69, '@': 77, '/': 76,
  for (var i = 0; i < 26; i++) String.fromCharCode(97 + i): 29 + i,
  for (var d = 0; d < 10; d++) '$d': 7 + d,
};

class Remote extends ChangeNotifier {
  Remote(this.host, this.identity, {this.port = remotePort, required this.paired, this.onPairedChanged});

  final String host;
  final Identity identity;
  final int port;
  bool paired;
  final void Function(bool paired)? onPairedChanged;

  Duration retryDelay = const Duration(seconds: 2);
  bool connected = false;
  String? error;
  int _features = features;
  int _refusals = 0;

  // estado que a TV informa
  bool? on;
  int? volume;
  bool muted = false;
  String? app;
  String? model;
  bool keyboard = false;
  int? fieldLength;
  // contadores do campo de texto em foco; o texto só é aceito com eles
  int? imeCounter;
  int? fieldCounter;

  bool get needsPairing => !paired;

  SecureSocket? _sock;
  bool _running = false;
  Completer<void>? _wake;
  DateTime _lastRx = DateTime.now();

  void start() {
    if (_running) return;
    _running = true;
    _loop();
  }

  Future<void> stop() async {
    _running = false;
    _wake?.complete();
    await _sock?.close();
    _sock?.destroy();
  }

  /// Chamado depois de um pareamento bem-sucedido.
  void markPaired() {
    _setPaired(true);
    final wake = _wake;
    if (wake != null && !wake.isCompleted) wake.complete();
  }

  void _setPaired(bool value) {
    if (paired == value) return;
    paired = value;
    onPairedChanged?.call(value);
    notifyListeners();
  }

  Future<void> _loop() async {
    _wake = Completer();
    while (_running) {
      if (!paired) {
        await _wake!.future;
        _wake = Completer();
        continue;
      }
      var gotMessage = false;
      var refused = false;
      try {
        final sock = await identity.connect(host, port);
        _sock = sock;
        _lastRx = DateTime.now();
        final watchdog = Timer.periodic(const Duration(seconds: 5), (_) {
          // a TV manda ping a cada ~5 s; sem nada por 30 s a conexão morreu
          if (DateTime.now().difference(_lastRx) > const Duration(seconds: 30)) sock.destroy();
        });
        try {
          await for (final msg in messages(sock)) {
            gotMessage = true;
            _lastRx = DateTime.now();
            handle(parse(msg));
          }
          refused = !gotMessage; // a TV aceita o TLS e corta logo um certificado que não conhece
        } finally {
          watchdog.cancel();
        }
      } on HandshakeException {
        refused = true;
      } on SocketException catch (e) {
        error = 'TV inacessível em $host (${e.osError?.message ?? e.message})';
      } on TlsException catch (e) {
        error = 'TV inacessível em $host (${e.message})';
      } catch (e) {
        error = 'TV inacessível em $host ($e)';
      }
      _sock = null;
      connected = false;
      _refusals = refused ? _refusals + 1 : 0;
      if (_refusals >= 3) {
        _refusals = 0;
        error = null;
        _setPaired(false); // a TV esqueceu este controle
      } else if (refused) {
        error = 'A TV recusou a conexão';
      }
      notifyListeners();
      if (!_running) break;
      if (paired) {
        // sessão que estava funcionando reconecta na hora; TV desligada espera
        await Future.any([Future.delayed(gotMessage ? const Duration(milliseconds: 200) : retryDelay), _wake!.future]);
        if (_wake!.isCompleted) _wake = Completer();
      }
    }
  }

  /// Nos testes, recebe o que seria escrito no socket.
  @visibleForTesting
  void Function(Uint8List msg)? onWrite;

  void _write(Uint8List msg) {
    if (onWrite != null) return onWrite!(msg);
    _sock?.add(frame(msg));
  }

  /// Manda uma mensagem; espera até [wait] pela reconexão em vez de perder o comando.
  Future<bool> send(Uint8List msg, {Duration wait = const Duration(seconds: 3)}) async {
    final deadline = DateTime.now().add(wait);
    while (!connected) {
      if (!paired || DateTime.now().isAfter(deadline)) return false;
      await Future.delayed(const Duration(milliseconds: 50));
    }
    try {
      _write(msg);
      return true;
    } catch (_) {
      return false;
    }
  }

  Future<bool> key(int code, {int direction = short}) => send(fb(10, cat([fv(1, code), fv(2, direction)])));

  Future<bool> openLink(String link) => send(fb(90, fs(1, link)));

  /// Escreve o texto exato (maiúsculas, acentos, símbolos) no campo em foco na TV.
  Future<bool> sendText(String text) {
    if (fieldCounter == null) return Future.value(false);
    final size = text.runes.length;
    final edit = cat([fv(1, 1), fb(2, cat([fv(1, size), fv(2, size), fs(3, text)]))]);
    return send(fb(21, cat([fv(1, imeCounter ?? 0), fv(2, fieldCounter!), fb(3, edit)])));
  }

  /// Espera a TV informar [package] em primeiro plano.
  Future<bool> waitApp(String package, {Duration timeout = const Duration(seconds: 6)}) async {
    final deadline = DateTime.now().add(timeout);
    while (app != package && DateTime.now().isBefore(deadline)) {
      await Future.delayed(const Duration(milliseconds: 100));
    }
    return app == package;
  }

  void _textField(Fields status, int? counter) {
    if (counter != null && counter != 0) imeCounter = counter;
    final c = intField(status, 1);
    if (c != null) fieldCounter = c;
    keyboard = true;
    final value = textField(status, 2);
    if (value != null) fieldLength = value.runes.length;
  }

  void _closeField() {
    keyboard = false;
    fieldLength = null;
    imeCounter = fieldCounter = null;
  }

  @visibleForTesting
  void handle(Fields f) {
    if (f.containsKey(1)) {
      // remote_configure: a TV diz o que suporta e quem é
      final config = msgField(f, 1);
      final supported = intField(config, 1) ?? features;
      _features = (supported & features) != 0 ? supported & features : features;
      final device = msgField(config, 2);
      final names = [textField(device, 2), textField(device, 1)].whereType<String>().where((n) => n.isNotEmpty);
      model = names.isEmpty ? null : names.join(' ');
      _write(fb(1, cat([fv(1, _features), fb(2, cat([fv(3, 1), fs(4, '1'), fs(5, 'atvremote'), fs(6, '1.0.0')]))])));
    } else if (f.containsKey(2)) {
      // remote_set_active: conexão pronta para comandos
      _write(fb(2, fv(1, _features)));
      connected = true;
      error = null;
      _setPaired(true);
    } else if (f.containsKey(8)) {
      _write(fb(9, fv(1, intField(msgField(f, 8), 1) ?? 0)));
      return; // ping não muda nada na tela
    } else if (f.containsKey(20)) {
      // app em primeiro plano e, se houver, o campo de texto em foco
      final inject = msgField(f, 20);
      final appInfo = msgField(inject, 1);
      final package = textField(appInfo, 12);
      if (package != null && package.isNotEmpty) app = package;
      if (inject.containsKey(2)) {
        _textField(msgField(inject, 2), intField(appInfo, 1));
      } else {
        _closeField(); // o teclado fechou ou mudou de app
      }
    } else if (f.containsKey(21)) {
      // os contadores daqui só valem se o campo ainda não foi informado: a TV
      // manda 1/1 logo depois do campo real, e usar esse 1 faz ela ignorar o texto
      final edit = msgField(f, 21);
      imeCounter ??= intField(edit, 1);
      fieldCounter ??= intField(edit, 2);
    } else if (f.containsKey(22)) {
      _textField(msgField(msgField(f, 22), 2), null);
    } else if (f.containsKey(40)) {
      on = (intField(msgField(f, 40), 1) ?? 0) != 0;
    } else if (f.containsKey(50)) {
      final v = msgField(f, 50);
      volume = intField(v, 7) ?? 0;
      muted = (intField(v, 8) ?? 0) != 0;
    } else {
      return;
    }
    notifyListeners();
  }
}
