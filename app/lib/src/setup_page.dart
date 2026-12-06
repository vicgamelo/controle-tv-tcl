import 'dart:io';

import 'package:flutter/material.dart';

import 'discovery.dart';
import 'remote_page.dart';
import 'store.dart';
import 'theme.dart';
import 'widgets.dart';

/// Escolha da TV: procura na rede e aceita IP digitado.
class SetupPage extends StatefulWidget {
  const SetupPage({super.key, required this.store});
  final Store store;

  @override
  State<SetupPage> createState() => _SetupPageState();
}

class _SetupPageState extends State<SetupPage> {
  final _found = <FoundTv>[];
  final _ip = TextEditingController();
  bool _searching = false;
  String? _searchError;

  @override
  void initState() {
    super.initState();
    _search();
  }

  @override
  void dispose() {
    _ip.dispose();
    super.dispose();
  }

  Future<void> _search() async {
    setState(() {
      _searching = true;
      _searchError = null;
      _found.clear();
    });
    try {
      await discover(onFound: (tv) {
        if (mounted) setState(() => _found.add(tv));
      });
    } catch (e) {
      _searchError = 'Não consegui procurar na rede ($e)';
    }
    if (mounted) setState(() => _searching = false);
  }

  Future<void> _choose(String host, String? name) async {
    await widget.store.chooseTv(host, name);
    if (!mounted) return;
    Navigator.of(context).pushReplacement(MaterialPageRoute(builder: (_) => RemotePage(store: widget.store)));
  }

  void _manual() {
    final ip = _ip.text.trim();
    if (InternetAddress.tryParse(ip) == null) {
      toast(context, 'Digite um IP como 192.168.0.10');
      return;
    }
    _choose(ip, null);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(18, 24, 18, 32),
          children: [
            const Text('Escolha a TV', style: TextStyle(fontSize: 24, fontWeight: FontWeight.w700)),
            const SizedBox(height: 6),
            const Text('A TV precisa estar ligada e no mesmo Wi-Fi do celular.', style: TextStyle(color: C.muted)),
            const SizedBox(height: 22),
            Panel(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    children: [
                      const Expanded(child: Text('NA REDE', style: sectionTitle)),
                      if (_searching)
                        const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                      else
                        IconButton(onPressed: _search, icon: const Icon(Icons.refresh, color: C.muted), tooltip: 'Procurar de novo'),
                    ],
                  ),
                  const SizedBox(height: 6),
                  for (final tv in _found)
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      leading: const CircleAvatar(backgroundColor: C.raised, child: Icon(Icons.tv, color: C.accent)),
                      title: Text(tv.name),
                      subtitle: Text(tv.host, style: const TextStyle(color: C.muted)),
                      trailing: const Icon(Icons.chevron_right, color: C.muted),
                      onTap: () => _choose(tv.host, tv.name),
                    ),
                  if (_found.isEmpty)
                    Padding(
                      padding: const EdgeInsets.symmetric(vertical: 10),
                      child: Text(
                        _searchError ?? (_searching ? 'Procurando…' : 'Nenhuma TV encontrada. Confira o Wi-Fi ou digite o IP abaixo.'),
                        style: const TextStyle(color: C.muted),
                      ),
                    ),
                ],
              ),
            ),
            const SizedBox(height: 16),
            Panel(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const Text('PELO IP', style: sectionTitle),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: _ip,
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          decoration: const InputDecoration(hintText: '192.168.0.10'),
                          onSubmitted: (_) => _manual(),
                        ),
                      ),
                      const SizedBox(width: 8),
                      FilledButton(onPressed: _manual, child: const Text('Conectar')),
                    ],
                  ),
                  const SizedBox(height: 10),
                  const Text('O IP aparece nas configurações de rede da TV ou no app do roteador.',
                      style: TextStyle(color: C.muted, fontSize: 12.5)),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
