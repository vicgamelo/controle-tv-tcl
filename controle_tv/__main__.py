"""Uso: python3 -m controle_tv [--host IP] [--port 8765]"""
import argparse
import os
import socket
import threading

from .adb import Adb
from .apps import Apps
from .cert import Identity
from .discovery import discover
from .pairing import Pairing
from .remote import Remote
from .server import Context, make_server
from .state import State, state_dir


def choose_tv(host, config, found):
    """Escolhe a TV: --host, depois a última usada (pelo nome, o IP pode mudar), depois a primeira."""
    if host:
        name = next((tv["name"] for tv in found if tv["host"] == host), None)
        return host, name
    saved = next((tv for tv in found if tv["name"] == config.get("name")), None)
    tv = saved or (found[0] if found else None)
    if tv:
        return tv["host"], tv["name"]
    return config.get("host"), config.get("name")


def local_ip(host):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect((host, 9))
            return sock.getsockname()[0]
    except OSError:
        return "localhost"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="controle_tv", description="Controle remoto via Wi-Fi para Android TV / Google TV.")
    parser.add_argument("--host", help="IP da TV (padrão: procura na rede)")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8765)), help="porta da página (padrão: 8765)")
    parser.add_argument("--bind", default="0.0.0.0", help="interface do servidor; use 127.0.0.1 para só este computador")
    parser.add_argument("--no-adb", action="store_true", help="não usar ADB para listar e abrir apps")
    args = parser.parse_args(argv)

    home = state_dir()
    config = State(home / "config.json")
    print("Procurando a TV na rede…", flush=True)
    found = [] if args.host else discover()
    host, name = choose_tv(args.host, config, found)
    if not host:
        raise SystemExit("Nenhuma TV encontrada. Confira se ela está ligada e no mesmo Wi-Fi, ou passe --host IP.")
    for tv in found:
        if tv["host"] != host:
            print("  outra TV na rede: %s (%s) - use --host para escolher" % (tv["name"], tv["host"]))
    config.set("host", host)
    if name:
        config.set("name", name)

    identity = Identity(home)
    identity.ensure()
    state = State(home / ("tv-%s.json" % host))
    remote = Remote(host, identity, state)
    adb = None if args.no_adb else Adb(host)
    apps = Apps(remote, state, adb)
    remote.start()
    threading.Thread(target=apps.refresh, daemon=True).start()

    server = make_server(Context(remote, Pairing(host, identity), apps, name), args.bind, args.port)
    print("Controle de %s (%s) no ar:" % (name or "TV", host))
    print("  neste computador: http://localhost:%d" % args.port)
    if args.bind != "127.0.0.1":
        print("  no celular:       http://%s:%d  (mesmo Wi-Fi)" % (local_ip(host), args.port))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
