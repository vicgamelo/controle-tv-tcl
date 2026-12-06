// Estado salvo no celular: TV escolhida, pareamento e apps que não abriram.
import 'dart:convert';
import 'dart:io';

import 'package:path_provider/path_provider.dart';

import 'cert.dart';

class Store {
  Store(this.dir, this.data);

  final Directory dir;
  final Map<String, dynamic> data;

  static Future<Store> open([Directory? dir]) async {
    final base = dir ?? await getApplicationSupportDirectory();
    final file = File('${base.path}/estado.json');
    Map<String, dynamic> data = {};
    try {
      data = jsonDecode(await file.readAsString()) as Map<String, dynamic>;
    } catch (_) {}
    return Store(base, data);
  }

  Future<Identity> identity() => Identity.load(dir);

  String? get host => data['host'] as String?;
  String? get name => data['name'] as String?;

  Future<void> chooseTv(String host, String? name) {
    data['host'] = host;
    data['name'] = name;
    return _save();
  }

  Future<void> forgetTv() {
    data.remove('host');
    data.remove('name');
    return _save();
  }

  bool paired(String host) => (data['paired'] as Map?)?[host] == true;

  Future<void> setPaired(String host, bool value) {
    (data['paired'] ??= <String, dynamic>{})[host] = value;
    return _save();
  }

  List<String> missing(String host) => List<String>.from((data['missing'] as Map?)?[host] ?? const []);

  Future<void> addMissing(String host, String package) {
    final list = missing(host)..add(package);
    (data['missing'] ??= <String, dynamic>{})[host] = list.toSet().toList();
    return _save();
  }

  Future<void> _save() async {
    final tmp = File('${dir.path}/estado.json.tmp');
    await tmp.writeAsString(jsonEncode(data), flush: true);
    await tmp.rename('${dir.path}/estado.json');
  }
}
