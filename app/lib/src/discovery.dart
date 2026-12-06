// Descoberta da TV na rede (serviço _androidtvremote2._tcp) pelo NSD do Android.
import 'dart:async';
import 'dart:io';

import 'package:nsd/nsd.dart' as nsd;

class FoundTv {
  const FoundTv(this.name, this.host);
  final String name;
  final String host;
}

/// Procura TVs por [timeout]; chama [onFound] a cada TV nova.
Future<List<FoundTv>> discover({Duration timeout = const Duration(seconds: 6), void Function(FoundTv)? onFound}) async {
  final found = <String, FoundTv>{};
  // "androidtvremote2" tem 16 letras; o pacote só aceita 15, o Android aceita
  nsd.disableServiceTypeValidation(true);
  final discovery = await nsd.startDiscovery('_androidtvremote2._tcp', ipLookupType: nsd.IpLookupType.v4);
  void add(nsd.Service s) {
    final ip = s.addresses?.where((a) => a.type == InternetAddressType.IPv4).map((a) => a.address).firstOrNull;
    if (ip == null || found.containsKey(ip)) return;
    final tv = FoundTv(s.name ?? ip, ip);
    found[ip] = tv;
    onFound?.call(tv);
  }

  discovery.services.forEach(add);
  discovery.addServiceListener((s, status) {
    if (status == nsd.ServiceStatus.found) add(s);
  });
  try {
    await Future.delayed(timeout);
  } finally {
    await nsd.stopDiscovery(discovery);
  }
  return found.values.toList();
}
