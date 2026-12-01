"""Apps mostrados no controle e como abrir cada um.

Com ADB a lista é a real (o que está na tela inicial da TV). Sem ADB sobra o
que o protocolo permite: links de apps conhecidos, escondendo os que a TV não
abrir.
"""

# pacote -> (nome, cor do ícone, link que a TV abre sem ADB)
KNOWN = {
    "com.google.android.youtube.tv": ("YouTube", "#e5202b", "https://www.youtube.com"),
    "com.amazon.amazonvideo.livingroom": ("Prime Video", "#1a98ff", "https://app.primevideo.com"),
    "com.netflix.ninja": ("Netflix", "#d81f26", "https://www.netflix.com/title"),
    "com.disney.disneyplus": ("Disney+", "#1f4fd8", "https://www.disneyplus.com"),
    "com.android.vending": ("Play Store", "#2f9e5b", None),
    "com.google.android.youtube.tvmusic": ("YouTube Music", "#c4302b", None),
    "com.google.android.youtube.tvkids": ("YouTube Kids", "#e5202b", None),
    "com.spotify.tv.android": ("Spotify", "#1db954", None),
    "com.globo.globotv": ("Globoplay", "#e8451e", None),
    "com.wbd.stream": ("Max", "#2b4bdb", None),
    "tv.twitch.android.app": ("Twitch", "#9146ff", None),
    "tv.pluto.android": ("Pluto TV", "#7a5cff", None),
    "com.apple.atve.androidtv.appletv": ("Apple TV", "#5c6470", None),
    "com.crunchyroll.crunchyroid": ("Crunchyroll", "#f47521", None),
    "com.plexapp.android": ("Plex", "#c98a0c", None),
    "org.xbmc.kodi": ("Kodi", "#17a7d6", None),
    "com.tcl.tv": ("TV ao vivo", "#5c6470", None),
}
GENERIC = {"com", "org", "net", "br", "tv", "android", "androidtv", "app", "apps", "google",
           "livingroom", "mobile", "player", "launcher", "ott", "stream"}


class AppError(Exception):
    pass


def pretty_name(package):
    """Nome legível para um pacote desconhecido: com.acme.superplayer -> Superplayer."""
    for part in reversed(package.split(".")):
        if part.lower() not in GENERIC and len(part) > 1:
            return part.replace("_", " ").capitalize()
    return package


def initials(name):
    words = name.replace("+", " +").split()
    if len(words) >= 2:
        return (words[0][0] + words[1][0]).upper()
    return name[:1].upper()


def describe(package):
    if package in KNOWN:
        name, color = KNOWN[package][:2]
    else:
        name = pretty_name(package)
        color = "hsl(%d 42%% 44%%)" % (sum(package.encode()) * 37 % 360)
    return {"id": package, "name": name, "color": color, "initials": initials(name)}


class Apps:
    def __init__(self, remote, state, adb=None):
        self.remote = remote
        self.state = state
        self.adb = adb

    def refresh(self):
        """Relê a lista de apps pelo ADB; False se o ADB não estiver disponível."""
        if not self.adb or not self.adb.connect():
            return False
        apps = self.adb.launcher_apps()
        if apps is None:
            return False
        self.state.set("apps", [list(app) for app in apps])
        return True

    def installed(self):
        return {package: activity for package, activity in self.state.get("apps") or []}

    def entries(self):
        packages = self.installed() or [
            package for package, (_, _, link) in KNOWN.items()
            if link and package not in (self.state.get("missing") or [])]
        return sorted((describe(p) for p in packages), key=lambda app: app["name"].lower())

    def launch(self, package):
        installed = self.installed()
        link = KNOWN.get(package, (None, None, None))[2]
        if package not in installed and (installed or not link):
            raise AppError("app desconhecido")
        name = describe(package)["name"]
        if package in installed and self.adb and self.adb.launch(package, installed[package]):
            return
        if not link:
            raise AppError("Não consegui abrir o %s: o ADB não respondeu" % name)
        if not self.remote.open_link(link):
            raise AppError(self.remote.error or "sem conexão com a TV")
        if not self.remote.wait_app(package):
            if not installed:  # sem ADB, some da lista o que a TV não abre
                self.state.set("missing", sorted({*(self.state.get("missing") or []), package}))
            raise AppError("A TV não abriu o %s (parece não estar instalado)" % name)
