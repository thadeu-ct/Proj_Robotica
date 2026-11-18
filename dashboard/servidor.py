#!/usr/bin/env python3
"""
Servidor do dashboard do robo. Guarda o estado atual e repassa cada mudanca
para as telas abertas (Server-Sent Events). So usa a biblioteca padrao.

Uso:
    python servidor.py                  # http://localhost:8000
    python servidor.py --porta 8001

Endpoints:
    GET  /               dashboard
    GET  /api/estado     estado atual (JSON)
    POST /api/estado     atualiza o estado; manda so os campos que mudaram
    GET  /api/eventos    stream SSE usado pela pagina
    POST /api/controle   {"yolo": true|false} ou {"tag": true|false}: liga/desliga o YOLO (detector do Mac)
                         e a AprilTag (no Pi e no detector), sem cortar o video. O estado vai em "controle".

Exemplo:
    curl -X POST localhost:8000/api/estado -d '{"bateria": 80, "modo": "AUTONOMO"}'
Formato completo no README.md desta pasta.
"""
import argparse
import copy
import json
import os
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

AQUI = os.path.dirname(os.path.abspath(__file__))

p = argparse.ArgumentParser(description="Dashboard do robo")
p.add_argument("--porta", type=int, default=8000)
p.add_argument("--bind", default="0.0.0.0")
p.add_argument("--duracao", type=float, default=240, help="duracao da tentativa em segundos (padrao 4 min)")
p.add_argument("--detector", default="http://127.0.0.1:8091", help="detector_pc.py (--saida-mjpeg); '' desliga o botao YOLO")
p.add_argument("--pi", default="http://192.168.1.70:8080", help="camera_server.py do Pi; '' desliga o botao AprilTag")
args = p.parse_args()

ACOES_TEMPO = ("iniciar", "pausar", "continuar", "zerar")

estado = {
    "bateria": None,                 # 0 a 100 (%)
    "tensao": None,                  # volts, opcional
    "modo": "AGUARDANDO",
    "estado": "",                    # fase do contrato (IDLE, BUSCA, NAVEGACAO...), mostrada sob o modo
    "mensagem": "",
    "deteccoes": [],                 # [{"classe": "cilindro", "conf": 0.91, "caixa": [x1, y1, x2, y2]}]
    "pose": None,                    # {"x": m, "y": m, "rumo": graus}
    "video": {"vc": "", "vs": ""},   # URLs de MJPEG ou imagem
    "tempo": {"duracao": args.duracao, "restante": args.duracao, "rodando": False, "em": time.time()},
    "controle": {"yolo": None, "tag": None},   # None = programa fora do ar (botao apagado)
}
versao = 0
atualizado_em = {}                   # campo -> hora da ultima atualizacao
cond = threading.Condition()


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def mesclar(dst, src):
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            mesclar(dst[k], v)
        else:
            dst[k] = v


def restante_agora(t, agora):
    if not t["rodando"]:
        return t["restante"]
    return max(0.0, t["restante"] - (agora - t["em"]))


def aplicar_tempo(cmd, agora):
    """cmd: "iniciar" | "pausar" | ... ou {"acao": ..., "duracao": s, "restante": s}"""
    t = estado["tempo"]
    if isinstance(cmd, str):
        cmd = {"acao": cmd}
    if not isinstance(cmd, dict):
        raise ValueError("tempo deve ser texto ou objeto")
    acao = cmd.get("acao")
    if acao is not None and acao not in ACOES_TEMPO:
        raise ValueError("acao de tempo invalida: %r (use %s)" % (acao, ", ".join(ACOES_TEMPO)))
    duracao = float(cmd.get("duracao", t["duracao"]))
    restante = float(cmd["restante"]) if "restante" in cmd else None
    t["restante"], t["duracao"] = restante_agora(t, agora), duracao
    if acao == "iniciar":
        t["restante"], t["rodando"] = t["duracao"], True
    elif acao == "pausar":
        t["rodando"] = False
    elif acao == "continuar":
        t["rodando"] = t["restante"] > 0
    elif acao == "zerar":
        t["restante"], t["rodando"] = t["duracao"], False
    if restante is not None:
        t["restante"] = restante
    t["em"] = agora


def atualizar(dados):
    global versao
    if not isinstance(dados, dict):
        raise ValueError("o corpo deve ser um objeto JSON")
    agora = time.time()
    with cond:
        dados = dict(dados)
        if "tempo" in dados:
            aplicar_tempo(dados.pop("tempo"), agora)
            atualizado_em["tempo"] = agora
        mesclar(estado, dados)
        for k in dados:
            atualizado_em[k] = agora
        versao += 1
        cond.notify_all()


def instantaneo():
    with cond:
        agora = time.time()
        return versao, {
            "estado": copy.deepcopy(estado),
            "atualizado_em": dict(atualizado_em),
            "agora": agora,
        }


# --------------------------------------------------------------------------- botoes YOLO / AprilTag
def pedir(url, timeout=2.0):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode())


def consultar_controle():
    c = {"yolo": None, "tag": None}
    if args.detector:
        try:
            c["yolo"] = bool(pedir(args.detector.rstrip("/") + "/controle").get("yolo"))
        except (OSError, ValueError):
            pass
    if args.pi:   # a AprilTag e calculada no Pi: o estado que vale e o dele
        try:
            c["tag"] = bool(pedir(args.pi.rstrip("/") + "/tags/ligar").get("tags_on"))
        except (OSError, ValueError):
            pass
    return c


def aplicar_controle(pedido):
    erros = []
    if "yolo" in pedido:
        try:
            pedir("%s/controle?yolo=%d" % (args.detector.rstrip("/"), int(bool(pedido["yolo"]))))
        except (OSError, ValueError) as e:
            erros.append("detector: %s" % e)
    if "tag" in pedido:   # desliga o calculo no Pi e o desenho no detector
        on = int(bool(pedido["tag"]))
        try:
            pedir("%s/tags/ligar?on=%d" % (args.pi.rstrip("/"), on), timeout=5)
        except (OSError, ValueError) as e:
            erros.append("Pi: %s" % e)
        try:
            pedir("%s/controle?tag=%d" % (args.detector.rstrip("/"), on))
        except (OSError, ValueError):
            pass   # detector desligado: so o Pi importa
    log("controle %s%s" % (json.dumps(pedido), (" (erro: %s)" % "; ".join(erros)) if erros else ""))
    return erros


def atualizar_controle():
    c = consultar_controle()
    with cond:
        mudou = c != estado["controle"]
    if mudou:
        atualizar({"controle": c})


def laco_controle():
    while True:
        atualizar_controle()
        time.sleep(2)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def cabecalhos(self, codigo, tipo, tamanho=None):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        if tamanho is not None:
            self.send_header("Content-Length", str(tamanho))
        self.end_headers()

    def json(self, codigo, obj):
        corpo = json.dumps(obj, ensure_ascii=False).encode()
        self.cabecalhos(codigo, "application/json; charset=utf-8", len(corpo))
        self.wfile.write(corpo)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        rota = self.path.split("?")[0]
        if rota in ("/", "/index.html"):
            with open(os.path.join(AQUI, "index.html"), "rb") as f:
                corpo = f.read()
            self.cabecalhos(200, "text/html; charset=utf-8", len(corpo))
            self.wfile.write(corpo)
        elif rota == "/api/estado":
            self.json(200, instantaneo()[1])
        elif rota == "/api/eventos":
            self.eventos()
        else:
            self.json(404, {"erro": "rota inexistente"})

    def do_POST(self):
        if self.path.split("?")[0] == "/api/controle":
            try:
                n = int(self.headers.get("Content-Length") or 0)
                pedido = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(pedido, dict) or not set(pedido) & {"yolo", "tag"}:
                    raise ValueError('mande {"yolo": true|false} ou {"tag": true|false}')
            except (ValueError, TypeError) as e:
                return self.json(400, {"erro": str(e)})
            erros = aplicar_controle(pedido)
            atualizar_controle()
            return self.json(502 if erros else 200, {"ok": not erros, "erros": erros, "controle": instantaneo()[1]["estado"]["controle"]})
        if self.path.split("?")[0] != "/api/estado":
            return self.json(404, {"erro": "rota inexistente"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            atualizar(json.loads(self.rfile.read(n) or b"{}"))
        except (ValueError, TypeError) as e:
            return self.json(400, {"erro": str(e)})
        self.json(200, {"ok": True})

    def eventos(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.close_connection = True
        visto = -1
        try:
            while True:
                with cond:
                    if versao == visto:
                        cond.wait(timeout=15)
                v, snap = instantaneo()
                if v == visto:
                    self.wfile.write(b": ping\n\n")  # mantem a conexao viva
                else:
                    self.wfile.write(b"data: " + json.dumps(snap, ensure_ascii=False).encode() + b"\n\n")
                    visto = v
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass


if __name__ == "__main__":
    srv = ThreadingHTTPServer((args.bind, args.porta), Handler)
    srv.daemon_threads = True
    threading.Thread(target=laco_controle, daemon=True).start()
    log("dashboard em http://localhost:%d  (POST JSON em /api/estado)" % args.porta)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
