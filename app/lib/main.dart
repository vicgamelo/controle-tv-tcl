import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'src/remote_page.dart';
import 'src/setup_page.dart';
import 'src/store.dart';
import 'src/theme.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  SystemChrome.setPreferredOrientations([DeviceOrientation.portraitUp]);
  final store = await Store.open();
  runApp(ControleApp(store: store));
}

class ControleApp extends StatelessWidget {
  const ControleApp({super.key, required this.store});
  final Store store;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Controle TV',
      debugShowCheckedModeBanner: false,
      theme: buildTheme(),
      home: store.host == null ? SetupPage(store: store) : RemotePage(store: store),
    );
  }
}
