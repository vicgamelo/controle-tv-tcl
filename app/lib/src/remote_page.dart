import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'apps.dart';
import 'cert.dart';
import 'pairing.dart';
import 'remote.dart';
import 'setup_page.dart';
import 'store.dart';
import 'theme.dart';
import 'widgets.dart';

/// Os botões de volume do celular mudam o volume da TV (ver MainActivity.kt).
const _volumeChannel = MethodChannel('controle_tv/volume');

class RemotePage extends StatefulWidget {
  const RemotePage({super.key, required this.store});
  final Store store;

  @override
  State<RemotePage> createState() => _RemotePageState();
}

class _RemotePageState extends State<RemotePage> with WidgetsBindingObserver {
  Remote? _remote;
  Identity? _identity;
  String? _loadError;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _load();
    _volumeChannel.setMethodCallHandler((call) async {
      if (call.method == 'volume') _key(call.arguments == 'up' ? 'vol_up' : 'vol_down');
    });
  }

  Future<void> _load() async {
    try {
      final identity = await widget.store.identity();
      final host = widget.store.host!;
      final remote = Remote(
        host,
        identity,
        paired: widget.store.paired(host),
        onPairedChanged: (value) => widget.store.setPaired(host, value),
      )..addListener(_changed);
      setState(() {
        _identity = identity;
        _remote = remote;
      });
      remote.start();
    } catch (e) {
      setState(() => _loadError = 'Não consegui preparar o controle ($e)');
    }
  }

  void _changed() {
    if (mounted) setState(() {});
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // fora da tela a conexão fecha; ao voltar, reconecta
    if (state == AppLifecycleState.paused) _remote?.stop();
    if (state == AppLifecycleState.resumed) _remote?.start();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _volumeChannel.setMethodCallHandler(null);
    _remote?.removeListener(_changed);
    _remote?.stop();
    super.dispose();
  }

  Future<void> _key(String name) async {
    final remote = _remote;
    if (remote == null) return;
    if (!await remote.key(keys[name]!) && mounted) {
      toast(context, remote.error ?? 'Sem conexão com a TV');
    }
  }

  Future<void> _changeTv() async {
    await _remote?.stop();
    await widget.store.forgetTv();
    if (!mounted) return;
    Navigator.of(context).pushReplacement(MaterialPageRoute(builder: (_) => SetupPage(store: widget.store)));
  }

  String _status(Remote r) {
    if (r.needsPairing) return 'Precisa parear';
    if (!r.connected) return r.error ?? 'Conectando…';
    if (r.on == false) return 'Conectada · em espera';
    final label = appLabel(r.app);
    return label == null ? 'Conectada' : 'Conectada · $label';
  }

  @override
  Widget build(BuildContext context) {
    final r = _remote;
    if (r == null) {
      return Scaffold(
        body: Center(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              if (_loadError == null) const CircularProgressIndicator(),
              const SizedBox(height: 16),
              Text(_loadError ?? 'Preparando o controle…', textAlign: TextAlign.center, style: const TextStyle(color: C.muted)),
            ]),
          ),
        ),
      );
    }
    final name = widget.store.name ?? r.model ?? 'TV';
    return Scaffold(
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
          children: [
            _header(r, name),
            if (r.needsPairing) ...[const SizedBox(height: 14), PairingCard(host: r.host, identity: _identity!, onPaired: r.markPaired)],
            const SizedBox(height: 18),
            _DPad(onKey: _key),
            const SizedBox(height: 18),
            Row(children: [
              Expanded(child: KeyButton(icon: Icons.undo_rounded, label: 'Voltar', onPress: () => _key('back'))),
              const SizedBox(width: 10),
              Expanded(child: KeyButton(icon: Icons.home_outlined, label: 'Início', onPress: () => _key('home'))),
              const SizedBox(width: 10),
              Expanded(child: KeyButton(icon: Icons.menu_rounded, label: 'Menu', onPress: () => _key('menu'))),
            ]),
            const SizedBox(height: 10),
            SizedBox(
              height: 128,
              child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                Expanded(flex: 100, child: _Rocker(label: r.volume == null ? 'VOL' : (r.muted ? 'MUDO' : 'VOL ${r.volume}'), up: 'vol_up', down: 'vol_down', upIcon: Icons.add, downIcon: Icons.remove, onKey: _key)),
                const SizedBox(width: 10),
                Expanded(
                  flex: 115,
                  child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                    Expanded(child: KeyButton(icon: Icons.volume_off_outlined, label: 'Mudo', active: r.muted, onPress: () => _key('mute'), height: double.infinity)),
                    const SizedBox(height: 10),
                    Expanded(child: KeyButton(icon: Icons.input_rounded, label: 'Entrada', onPress: () => _key('input'), height: double.infinity)),
                  ]),
                ),
                const SizedBox(width: 10),
                Expanded(flex: 100, child: _Rocker(label: 'CANAL', up: 'ch_up', down: 'ch_down', upIcon: Icons.keyboard_arrow_up, downIcon: Icons.keyboard_arrow_down, onKey: _key)),
              ]),
            ),
            const SizedBox(height: 10),
            Row(children: [
              for (final (icon, key, label) in const [
                (Icons.fast_rewind_rounded, 'rewind', 'Retroceder'),
                (Icons.play_arrow_rounded, 'play_pause', 'Reproduzir ou pausar'),
                (Icons.fast_forward_rounded, 'forward', 'Avançar'),
                (Icons.tune_rounded, 'settings', 'Configurações'),
              ]) ...[
                if (key != 'rewind') const SizedBox(width: 10),
                Expanded(child: PressButton(onPress: () => _key(key), height: 52, semantics: label, child: Icon(icon, color: C.text))),
              ],
            ]),
            const SizedBox(height: 18),
            AppsCard(remote: r, store: widget.store),
            const SizedBox(height: 14),
            TextCard(remote: r, onKey: _key),
          ],
        ),
      ),
    );
  }

  Widget _header(Remote r, String name) {
    final dot = r.needsPairing ? C.muted : (r.connected ? C.ok : C.danger);
    return Row(children: [
      Expanded(
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(name, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w700)),
          const SizedBox(height: 3),
          Row(children: [
            Container(width: 8, height: 8, decoration: BoxDecoration(color: dot, shape: BoxShape.circle)),
            const SizedBox(width: 7),
            Flexible(child: Text(_status(r), maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(color: C.muted, fontSize: 13))),
          ]),
        ]),
      ),
      IconButton(onPressed: _changeTv, tooltip: 'Trocar de TV', icon: const Icon(Icons.swap_horiz_rounded, color: C.muted)),
      const SizedBox(width: 4),
      SizedBox(
        width: 48,
        height: 48,
        child: PressButton(
          onPress: () => _key('power'),
          shape: BoxShape.circle,
          color: const Color(0x24FF6B6B),
          pressedColor: const Color(0x47FF6B6B),
          semantics: 'Ligar ou desligar',
          child: const Icon(Icons.power_settings_new_rounded, color: C.danger),
        ),
      ),
    ]);
  }
}

class _DPad extends StatelessWidget {
  const _DPad({required this.onKey});
  final void Function(String) onKey;

  @override
  Widget build(BuildContext context) {
    final size = (MediaQuery.of(context).size.width * 0.72).clamp(200.0, 270.0);
    final edge = size * 0.3;
    Widget arrow(String key, IconData icon, String label) => PressButton(
          onPress: () => onKey(key),
          repeat: true,
          color: Colors.transparent,
          pressedColor: const Color(0x0FFFFFFF),
          radius: size,
          semantics: label,
          child: Icon(icon, size: 30, color: C.muted),
        );
    return Center(
      child: Container(
        width: size,
        height: size,
        decoration: BoxDecoration(
          shape: BoxShape.circle,
          gradient: const RadialGradient(center: Alignment(0, -0.4), colors: [Color(0xFF252C3C), Color(0xFF171B26)]),
          border: Border.all(color: C.line),
          boxShadow: const [BoxShadow(color: Color(0x66000000), blurRadius: 34, offset: Offset(0, 14))],
        ),
        child: Stack(children: [
          Positioned(top: 0, left: size * 0.27, width: size * 0.46, height: edge, child: arrow('up', Icons.keyboard_arrow_up_rounded, 'Cima')),
          Positioned(bottom: 0, left: size * 0.27, width: size * 0.46, height: edge, child: arrow('down', Icons.keyboard_arrow_down_rounded, 'Baixo')),
          Positioned(left: 0, top: size * 0.27, width: edge, height: size * 0.46, child: arrow('left', Icons.keyboard_arrow_left_rounded, 'Esquerda')),
          Positioned(right: 0, top: size * 0.27, width: edge, height: size * 0.46, child: arrow('right', Icons.keyboard_arrow_right_rounded, 'Direita')),
          Positioned.fill(
            left: edge,
            top: edge,
            right: edge,
            bottom: edge,
            child: PressButton(
              onPress: () => onKey('ok'),
              shape: BoxShape.circle,
              color: C.surface,
              semantics: 'OK',
              child: const Text('OK', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
            ),
          ),
        ]),
      ),
    );
  }
}

class _Rocker extends StatelessWidget {
  const _Rocker({required this.label, required this.up, required this.down, required this.upIcon, required this.downIcon, required this.onKey});
  final String label, up, down;
  final IconData upIcon, downIcon;
  final void Function(String) onKey;

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(color: C.raised, borderRadius: BorderRadius.circular(24)),
      clipBehavior: Clip.antiAlias,
      child: Column(children: [
        Expanded(child: PressButton(onPress: () => onKey(up), repeat: true, radius: 0, semantics: '$label +', child: Icon(upIcon, color: C.text))),
        Text(label, style: const TextStyle(fontSize: 11, letterSpacing: 1, color: C.muted, fontFeatures: [FontFeature.tabularFigures()])),
        Expanded(child: PressButton(onPress: () => onKey(down), repeat: true, radius: 0, semantics: '$label −', child: Icon(downIcon, color: C.text))),
      ]),
    );
  }
}

class PairingCard extends StatefulWidget {
  const PairingCard({super.key, required this.host, required this.identity, required this.onPaired});
  final String host;
  final Identity identity;
  final VoidCallback onPaired;

  @override
  State<PairingCard> createState() => _PairingCardState();
}

class _PairingCardState extends State<PairingCard> {
  late final _pairing = Pairing(widget.host, widget.identity);
  final _code = TextEditingController();
  bool _busy = false;

  @override
  void dispose() {
    _pairing.close();
    _code.dispose();
    super.dispose();
  }

  Future<void> _run(Future<void> Function() action) async {
    setState(() => _busy = true);
    try {
      await action();
    } on PairingError catch (e) {
      if (mounted) toast(context, e.message);
    } catch (e) {
      if (mounted) toast(context, 'Falha no pareamento: $e');
    }
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    final waiting = _pairing.started;
    return Panel(
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        const Text('PAREAR COM A TV', style: sectionTitle),
        const SizedBox(height: 10),
        Text(
          waiting ? 'Digite o código de 6 caracteres que apareceu na TV.' : 'Na primeira vez a TV precisa autorizar este celular. Toque em Parear e ela mostra um código na tela.',
          style: const TextStyle(color: C.muted, fontSize: 13.5),
        ),
        const SizedBox(height: 12),
        if (!waiting)
          FilledButton(onPressed: _busy ? null : () => _run(_pairing.start), child: Text(_busy ? 'Aguarde…' : 'Parear'))
        else
          Row(children: [
            Expanded(
              child: TextField(
                controller: _code,
                autofocus: true,
                maxLength: 6,
                textAlign: TextAlign.center,
                textCapitalization: TextCapitalization.characters,
                autocorrect: false,
                enableSuggestions: false,
                style: const TextStyle(fontSize: 20, letterSpacing: 6),
                decoration: const InputDecoration(hintText: 'A1B2C3', counterText: ''),
                onSubmitted: (_) => _confirm(),
              ),
            ),
            const SizedBox(width: 8),
            FilledButton(onPressed: _busy ? null : _confirm, child: const Text('Confirmar')),
          ]),
      ]),
    );
  }

  void _confirm() => _run(() async {
        await _pairing.finish(_code.text);
        widget.onPaired();
      });
}

class AppsCard extends StatefulWidget {
  const AppsCard({super.key, required this.remote, required this.store});
  final Remote remote;
  final Store store;

  @override
  State<AppsCard> createState() => _AppsCardState();
}

class _AppsCardState extends State<AppsCard> {
  String? _opening;

  Future<void> _open(TvApp app) async {
    final remote = widget.remote;
    setState(() => _opening = app.package);
    try {
      if (!await remote.openLink(app.link)) {
        if (mounted) toast(context, remote.error ?? 'Sem conexão com a TV');
      } else if (!await remote.waitApp(app.package)) {
        await widget.store.addMissing(remote.host, app.package); // some da lista
        if (mounted) toast(context, 'A TV não abriu o ${app.name} (parece não estar instalado)');
      }
    } finally {
      if (mounted) setState(() => _opening = null);
    }
  }

  @override
  Widget build(BuildContext context) {
    final missing = widget.store.missing(widget.remote.host);
    final apps = knownApps.where((a) => !missing.contains(a.package)).toList();
    return Panel(
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        const Text('APPS', style: sectionTitle),
        const SizedBox(height: 14),
        if (apps.isEmpty) const Text('Nenhum app conhecido abriu nesta TV.', style: TextStyle(color: C.muted)),
        Wrap(
          spacing: 6,
          runSpacing: 12,
          children: [
            for (final app in apps)
              SizedBox(
                width: 76,
                child: InkWell(
                  borderRadius: BorderRadius.circular(16),
                  onTap: _opening == null ? () => _open(app) : null,
                  child: Padding(
                    padding: const EdgeInsets.symmetric(vertical: 6),
                    child: Column(children: [
                      AnimatedOpacity(
                        opacity: _opening == app.package ? 0.45 : 1,
                        duration: const Duration(milliseconds: 150),
                        child: Container(
                          width: 54,
                          height: 54,
                          alignment: Alignment.center,
                          decoration: BoxDecoration(
                            color: Color(app.color),
                            borderRadius: BorderRadius.circular(17),
                            border: widget.remote.app == app.package ? Border.all(color: C.accent, width: 2) : null,
                          ),
                          child: Text(app.initials, style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 17, color: Colors.white)),
                        ),
                      ),
                      const SizedBox(height: 7),
                      Text(app.name, maxLines: 1, overflow: TextOverflow.ellipsis,
                          style: TextStyle(fontSize: 12, color: widget.remote.app == app.package ? C.text : C.muted)),
                    ]),
                  ),
                ),
              ),
          ],
        ),
      ]),
    );
  }
}

class TextCard extends StatefulWidget {
  const TextCard({super.key, required this.remote, required this.onKey});
  final Remote remote;
  final void Function(String) onKey;

  @override
  State<TextCard> createState() => _TextCardState();
}

class _TextCardState extends State<TextCard> {
  final _text = TextEditingController();
  bool _hidden = false;

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    final remote = widget.remote;
    final text = _text.text;
    if (text.isEmpty) return;
    bool ok;
    if (remote.fieldCounter != null) {
      ok = await remote.sendText(text); // campo aberto: vai exatamente como digitado
    } else if (text.split('').every(chars.containsKey)) {
      ok = true;
      for (final ch in text.split('')) {
        ok = await remote.key(chars[ch]!);
        if (!ok) break;
        await Future.delayed(const Duration(milliseconds: 40));
      }
    } else {
      // tecla a tecla não dá maiúscula, acento nem símbolo: melhor recusar
      // do que mandar uma senha diferente da digitada
      toast(context, 'Selecione o campo de texto na TV (OK) para enviar maiúsculas, acentos ou símbolos');
      return;
    }
    if (!mounted) return;
    if (ok) {
      _text.clear();
    } else {
      toast(context, remote.error ?? 'Sem conexão com a TV');
    }
  }

  @override
  Widget build(BuildContext context) {
    final r = widget.remote;
    final len = r.fieldLength;
    final state = !r.keyboard
        ? 'Selecione o campo de texto na TV e aperte OK.'
        : 'Campo aberto na TV${len == null ? '' : ' · $len ${len == 1 ? 'caractere' : 'caracteres'}'}';
    return Panel(
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        const Text('DIGITAR NA TV', style: sectionTitle),
        const SizedBox(height: 8),
        Text(state, style: TextStyle(fontSize: 13, color: r.keyboard ? C.ok : C.muted)),
        const SizedBox(height: 12),
        Row(children: [
          Expanded(
            child: TextField(
              controller: _text,
              obscureText: _hidden,
              autocorrect: false,
              enableSuggestions: false,
              textInputAction: TextInputAction.send,
              onSubmitted: (_) => _send(),
              decoration: InputDecoration(
                hintText: 'Texto, e-mail ou senha',
                suffixIcon: IconButton(
                  tooltip: _hidden ? 'Mostrar texto' : 'Ocultar texto',
                  icon: Icon(_hidden ? Icons.visibility_off_outlined : Icons.visibility_outlined, color: _hidden ? C.accent : C.muted),
                  onPressed: () => setState(() => _hidden = !_hidden),
                ),
              ),
            ),
          ),
          const SizedBox(width: 8),
          SizedBox(
            width: 48,
            height: 48,
            child: PressButton(onPress: () => widget.onKey('del'), repeat: true, radius: 14, semantics: 'Apagar na TV',
                child: const Icon(Icons.backspace_outlined, color: C.text, size: 20)),
          ),
          const SizedBox(width: 8),
          SizedBox(
            width: 48,
            height: 48,
            child: FilledButton(onPressed: _send, style: FilledButton.styleFrom(padding: EdgeInsets.zero),
                child: const Icon(Icons.arrow_forward_rounded)),
          ),
        ]),
      ]),
    );
  }
}
