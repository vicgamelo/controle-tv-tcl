// Apps com link de abertura conhecido. Sem ADB no celular, o protocolo não
// diz quais apps a TV tem: os que a TV não abrir somem da lista.
class TvApp {
  const TvApp(this.package, this.name, this.color, this.link);
  final String package;
  final String name;
  final int color;
  final String link;

  String get initials {
    final words = name.replaceAll('+', ' +').split(' ').where((w) => w.isNotEmpty).toList();
    return words.length >= 2 ? (words[0][0] + words[1][0]).toUpperCase() : name.substring(0, 1).toUpperCase();
  }
}

const knownApps = [
  TvApp('com.google.android.youtube.tv', 'YouTube', 0xFFE5202B, 'https://www.youtube.com'),
  TvApp('com.amazon.amazonvideo.livingroom', 'Prime Video', 0xFF1A98FF, 'https://app.primevideo.com'),
  TvApp('com.netflix.ninja', 'Netflix', 0xFFD81F26, 'https://www.netflix.com/title'),
  TvApp('com.disney.disneyplus', 'Disney+', 0xFF1F4FD8, 'https://www.disneyplus.com'),
];

/// Nome amigável para o app em primeiro plano, quando houver.
String? appLabel(String? package) {
  if (package == null) return null;
  for (final app in knownApps) {
    if (app.package == package) return app.name;
  }
  return const {
    'com.google.android.tvlauncher': 'Início',
    'com.google.android.katniss': 'Assistente',
    'com.android.vending': 'Play Store',
    'com.google.android.gms': 'Conta Google',
    'com.tcl.tv': 'TV ao vivo',
  }[package];
}
