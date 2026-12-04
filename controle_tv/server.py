"""Servidor web local: serve a página do controle e a API que ela chama."""
import json
import time
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .apps import AppError
from .remote import CHARS, KEYS

WEB = Path(__file__).parent / "web"
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/icon.svg": ("icon.svg", "image/svg+xml"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
}


class Context:
    def __init__(self, remote, pairing, apps, name=None):
        self.remote = remote
        self.pairing = pairing
        self.apps = apps
        self.name = name

    def status(self):
        status = self.remote.status()
        status["name"] = self.name or status["model"] or "TV"
        status["apps"] = self.apps.entries()
        return status


def make_handler(ctx):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, body, content_type="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/api/status":
                return self.reply(200, ctx.status())
            if path in STATIC:
                name, content_type = STATIC[path]
                return self.reply(200, (WEB / name).read_bytes(), content_type)
            self.reply(404, {"error": "não encontrado"})

        def do_POST(self):
            # exigir JSON impede que outro site dispare comandos pelo navegador:
            # um POST entre origens com esse Content-Type precisa de preflight
            if "application/json" not in self.headers.get("Content-Type", ""):
                return self.reply(415, {"error": "use application/json"})
            try:
                size = int(self.headers.get("Content-Length") or 0)
                data = json.loads(self.rfile.read(size) or b"{}")
                if not isinstance(data, dict):
                    raise ValueError
            except ValueError:
                return self.reply(400, {"error": "JSON inválido"})
            try:
                error = self.route(data)
            except (AppError, RuntimeError, OSError) as exc:
                return self.reply(502, {"error": str(exc)})
            if error:
                return self.reply(*error)
            self.reply(200, {"ok": True})

        def route(self, data):
            """Executa a ação; devolve (status, corpo) em caso de erro do cliente."""
            remote = ctx.remote
            if self.path == "/api/key":
                code = KEYS.get(str(data.get("key")))
                if code is None:
                    return 400, {"error": "tecla desconhecida"}
                if not remote.key(code):
                    return 503, {"error": remote.error or "sem conexão com a TV"}
            elif self.path == "/api/text":
                text = str(data.get("text", ""))
                if not text:
                    return 400, {"error": "texto vazio"}
                if remote.field_counter is not None:
                    # campo de texto aberto na TV: vai exatamente como foi digitado
                    if not remote.send_text(text):
                        return 503, {"error": remote.error or "sem conexão com a TV"}
                    return None
                if any(char not in CHARS for char in text):
                    # tecla a tecla não dá maiúscula, acento nem símbolo; melhor
                    # recusar do que mandar uma senha diferente da digitada
                    return 409, {"error": "Selecione o campo de texto na TV (OK) para enviar maiúsculas, acentos ou símbolos"}
                for char in text:
                    if char in CHARS:
                        if not remote.key(CHARS[char]):
                            return 503, {"error": remote.error or "sem conexão com a TV"}
                        time.sleep(0.04)
            elif self.path == "/api/app":
                ctx.apps.launch(str(data.get("id")))
            elif self.path == "/api/apps/refresh":
                if not ctx.apps.refresh():
                    return 503, {"error": "ADB indisponível: a lista usa só os apps conhecidos"}
            elif self.path == "/api/pair/start":
                ctx.pairing.start()
            elif self.path == "/api/pair/finish":
                ctx.pairing.finish(str(data.get("code", "")))
                remote.paired()
            else:
                return 404, {"error": "não encontrado"}

    return Handler


def make_server(ctx, bind="0.0.0.0", port=8765):
    return ThreadingHTTPServer((bind, port), make_handler(ctx))
