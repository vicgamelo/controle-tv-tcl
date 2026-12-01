"""ADB opcional: lista os apps realmente instalados e abre qualquer um deles.

O protocolo de controle remoto não informa os apps instalados. Se a TV estiver
com a depuração por rede ligada e o comando `adb` existir neste computador, dá
para perguntar ao Android quais apps aparecem na tela inicial.
"""
import re
import shutil
import socket
import subprocess

SAFE = re.compile(r"^[\w.$]+$")
ENTRY = re.compile(r"^\s+([\w.]+)/([\w.$]+)\s*$", re.M)
LAUNCHER_QUERY = ("shell", "cmd", "package", "query-activities", "--brief",
                  "-a", "android.intent.action.MAIN",
                  "-c", "android.intent.category.LEANBACK_LAUNCHER")


def parse_activities(output):
    """[(pacote, activity)] a partir da saída de `cmd package query-activities --brief`."""
    seen, apps = set(), []
    for package, activity in ENTRY.findall(output or ""):
        if package not in seen:
            seen.add(package)
            apps.append((package, activity))
    return apps


class Adb:
    def __init__(self, host, port=5555, binary=None, run=subprocess.run):
        self.host, self.port = host, port
        self.serial = "%s:%d" % (host, port)
        self.binary = binary if binary is not None else shutil.which("adb")
        self.run = run

    @property
    def available(self):
        return bool(self.binary)

    def _adb(self, *args, timeout=8):
        try:
            done = self.run([self.binary, *args], capture_output=True, text=True, timeout=timeout)
        except (OSError, subprocess.SubprocessError):
            return None
        return done.stdout if done.returncode == 0 else None

    def port_open(self):
        try:
            socket.create_connection((self.host, self.port), timeout=0.7).close()
            return True
        except OSError:
            return False

    def connect(self):
        """True se a TV aceitou este computador (pode abrir um pedido de permissão nela)."""
        if not self.available or not self.port_open():
            return False
        self._adb("connect", self.serial)
        return (self._adb("-s", self.serial, "get-state") or "").strip() == "device"

    def launcher_apps(self):
        output = self._adb("-s", self.serial, *LAUNCHER_QUERY)
        return None if output is None else parse_activities(output)

    def launch(self, package, activity):
        if not (SAFE.match(package) and SAFE.match(activity)):
            return False  # o texto vai para um shell na TV: só nomes de componente válidos
        command = ("-s", self.serial, "shell", "am", "start", "-n", "%s/%s" % (package, activity))
        output = self._adb(*command)
        if output is None and self.connect():  # a conexão cai quando a TV dorme
            output = self._adb(*command)
        return output is not None and "Error" not in output
