#!/usr/bin/env python3
"""
Painel do robo no navegador: camera + dirigir + braco/garra + calibracao de tudo, sem MQTT e sem recompilar.

Roda no Pi (dono da serial do ESP32) e abre em qualquer navegador da rede: http://IP_DO_PI:8090
    python3 painel_robo.py                    # ESP32 no USB (porta de config_seguir.json; inexistente = procura)
    python3 painel_robo.py --simulado         # sem robo: um ESP32 de mentira (para ver/testar a pagina no Mac)
    python3 painel_robo.py --serial /dev/cu.usbserial-0001   # ESP32 no USB do Mac
No Mac, um comando sobe tudo no Pi e abre a pagina: controle/painel.sh [IP]

O que faz:
  - motores LIGADOS enquanto a pagina estiver aberta (MODE MANUAL): repassa a direcao da pagina (WASD/setas
    ou botoes) como CMD_VEL a 20 Hz. Homem-morto: sem comando da pagina por 0,3 s -> v = w = 0; pagina fechada ou
    sem rede por 1,5 s -> motores desligados (MODE ESPERA) ate a pagina voltar. O ESP32 tem o watchdog proprio.
  - DESLIGAR (botao vermelho, segurar 3 s): para tudo e desliga o Raspberry Pi (sudo -n poweroff; a permissao
    sem senha e instalada pelo "python robo.py instalar").
  - repassa comandos de texto ao ESP32 (quadro TEXTO: "servo 1 90", "p duty_max 0.5", "salvar"...) e mostra as
    respostas; le a TELEMETRIA (50 Hz) e o STATUS (5 Hz).
  - a camera vem direto do camera_server do Pi (http://IP_DO_PI:8080/stream), aberto pelo painel.sh.
  - SEGUIR APRILTAG: escuta o controle/seguir_tag.py --agente (UDP 127.0.0.1:8095, mesmo formato do agente MQTT) e,
    com o botao ligado na pagina, manda o (v, w) dele. Tecla/botao de direcao apertado tem prioridade; PARAR desliga.
    Sem datagrama do seguidor por 0,35 s -> v = w = 0.
NAO rode junto com o agente MQTT nem com o seguir_tag.py --motores: os tres querem a mesma serial.
"""
import argparse
import collections
import glob
import json
import math
import os
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import protocolo_esp32 as proto  # noqa: E402


def ler_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


CFG = ler_json(os.path.join(AQUI, "config_seguir.json"))
p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("--porta", type=int, default=8090, help="porta HTTP da pagina")
p.add_argument("--serial", default=CFG.get("serial", "auto"), help="porta do ESP32 ('auto' procura)")
p.add_argument("--baud", type=int, default=CFG.get("baud", 460800))
p.add_argument("--simulado", action="store_true", help="sem ESP32: simula um (para testar a pagina)")
p.add_argument("--v-max", type=float, default=0.30, help="m/s com a direcao em 100%%")
p.add_argument("--w-max", type=float, default=2.5, help="rad/s com a direcao em 100%%")
p.add_argument("--camera", default="", help="URL do MJPEG (padrao: http://<host da pagina>:8080/stream)")
p.add_argument("--udp", type=int, default=8095, help="porta UDP do seguir_tag.py --agente (0 = desliga)")
args = p.parse_args()

HOMEM_MORTO_S = 0.3          # sem /api/vel da pagina por isso -> v = w = 0
PAGINA_MORTA_S = 1.5         # sem /api/estado da pagina por isso -> motores desligados


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


# ============================================================================ serial real e ESP32 simulado
class Serial:
    """Serial do ESP32 com reconexao. 'auto' (ou porta inexistente) procura by-id, ttyUSB, ttyACM e cu.usbserial."""

    def __init__(self, porta, baud):
        import serial  # pyserial (no Pi: ~/yolo/.venv)
        self.mod = serial
        self.porta, self.baud, self.s, self.nome, self.t_tentativa = porta, baud, None, None, 0.0
        self.lock = threading.Lock()                     # leitura e envio rodam em threads diferentes

    def abrir(self):
        with self.lock:
            return self._abrir()

    def _abrir(self):
        if self.s or time.time() - self.t_tentativa < 1.0:
            return self.s is not None
        self.t_tentativa = time.time()
        cands = [self.porta] if self.porta not in ("auto", "") and os.path.exists(self.porta) else []
        cands += sorted(glob.glob("/dev/serial/by-id/*")) + sorted(glob.glob("/dev/ttyUSB*")) + \
            sorted(glob.glob("/dev/ttyACM*")) + sorted(glob.glob("/dev/cu.usbserial*")) + \
            sorted(glob.glob("/dev/cu.SLAB*")) + sorted(glob.glob("/dev/cu.wchusbserial*"))
        for c in cands:
            try:
                self.s = self.mod.Serial(c, self.baud, timeout=0.05, write_timeout=0.2)
                self.nome = c
                log(f"serial aberta: {c} a {self.baud}")
                return True
            except (OSError, self.mod.SerialException):
                continue
        return False

    def fechar(self, motivo):
        if self.s:
            log(f"serial caiu ({motivo})")
            try:
                self.s.close()
            except (OSError, self.mod.SerialException):
                pass
        self.s, self.nome = None, None

    def escrever(self, dados):
        if not self.s:
            return
        try:
            self.s.write(dados)
        except (OSError, self.mod.SerialException) as e:
            self.fechar(e)

    def ler(self):
        if not self.s:
            time.sleep(0.05)
            return b""
        try:
            return self.s.read(4096)
        except (OSError, self.mod.SerialException) as e:
            self.fechar(e)
            return b""


class EspSimulado:
    """ESP32 de mentira: entende os mesmos comandos de texto e manda TELEMETRIA/STATUS/RESPOSTA.
    Os parametros (nome, faixa, padrao, ajuda) saem do firmware/esp32_locomocao/parametros.h."""

    def __init__(self):
        self.nome = "simulado"
        self.meta = self.ler_parametros_h()
        self.par = {m["nome"]: m["padrao"] for m in self.meta}
        self.saida = bytearray()
        self.lock = threading.Lock()
        self.dec = proto.Decodificador()
        self.modo, self.v, self.w, self.t_q = 0, 0.0, 0.0, 0.0
        self.enc = [0.0, 0.0]
        self.rumo = 0.0
        self.servo = [{"lig": False, "alvo": 90.0, "atual": 90.0} for _ in range(4)]
        self.teste = None
        self.seq = 0
        self.t0 = time.time()
        threading.Thread(target=self.rodar, daemon=True).start()

    @staticmethod
    def ler_parametros_h():
        cands = [os.path.join(AQUI, "..", "firmware", "esp32_locomocao", "parametros.h"), os.path.join(AQUI, "parametros.h")]
        for c in cands:
            if os.path.exists(c):
                txt = open(c).read()
                rx = r'\{"(\w+)",\s*\w+\([^)]*\),\s*([-\d.f]+),\s*([-\d.f]+),\s*([-\d.f]+),\s*"([^"]*)"\}'
                return [{"nome": n, "padrao": float(a.rstrip("f")), "min": float(b.rstrip("f")),
                         "max": float(c_.rstrip("f")), "ajuda": h} for n, a, b, c_, h in re.findall(rx, txt)]
        raise SystemExit("simulado: nao achei firmware/esp32_locomocao/parametros.h")

    def abrir(self):
        return True

    def resp(self, linha):
        b = linha.encode("ascii", "replace")
        with self.lock:
            while True:
                pedaco, b = b[:64], b[64:]
                self.saida += proto.montar_quadro(proto.RESPOSTA, self.seq, pedaco)
                self.seq = (self.seq + 1) & 0xFF
                if len(pedaco) < 64:
                    break

    def escrever(self, dados):
        for tipo, _seq, carga in self.dec.alimentar(dados):
            self.t_q = time.time()
            if tipo == proto.CMD_VEL and self.modo:
                v, w = proto.struct.unpack("<hh", carga)
                self.v, self.w = v / 1000, w / 1000
            elif tipo == proto.MODE:
                self.modo = carga[0]
                if not self.modo:
                    self.v = self.w = 0.0
            elif tipo == proto.TEXTO:
                self.comando(carga.decode("ascii", "replace"))

    def ler(self):
        time.sleep(0.02)
        with self.lock:
            b, self.saida = bytes(self.saida), bytearray()
        return b

    def limitar_servo(self, i, g):
        lo, hi = sorted((self.par[f"s{i + 1}_min"], self.par[f"s{i + 1}_max"]))
        return max(lo, min(hi, g))

    def mover(self, i, g):
        s = self.servo[i]
        s["alvo"] = self.limitar_servo(i, g)
        if not s["lig"]:
            s["lig"], s["atual"] = True, s["alvo"]

    def comando(self, linha):
        t = linha.split()
        if not t:
            return
        c, P = t[0], self.par
        num = lambda x: float(x)  # noqa: E731
        try:
            if c in ("params", "params_info"):
                for m in self.meta:
                    if len(t) > 1 and not m["nome"].startswith(t[1]):
                        continue
                    if c == "params":
                        self.resp(f"{m['nome']}={P[m['nome']]:g}")
                    else:
                        self.resp(f"meta|{m['nome']}|{m['min']:g}|{m['max']:g}|{m['padrao']:g}|{m['ajuda']}")
            elif c == "p":
                m = next((m for m in self.meta if m["nome"] == t[1]), None)
                if not m:
                    return self.resp(f"erro: parametro '{t[1]}' nao existe (veja \"params\")")
                if len(t) > 2:
                    v = num(t[2])
                    if not (m["min"] <= v <= m["max"]):
                        return self.resp(f"erro: {t[1]} fora da faixa {m['min']:g}..{m['max']:g}")
                    if t[1] in ("inv_a", "inv_b") and P[t[1]] != round(v):
                        k = "inv_enc_" + t[1][-1]
                        P[k] = 1 - P[k]
                        self.resp(f"{k}={P[k]:g}")
                    inteiro = t[1].startswith("inv_") or t[1].endswith("_canal") or t[1] in ("malha", "motor_esq", "troca_enc", "garra_servo")
                    P[t[1]] = round(v) if inteiro else v
                self.resp(f"{t[1]}={P[t[1]]:g}")
            elif c == "salvar":
                self.resp(f"salvo: {len(self.meta)} de {len(self.meta)} parametros na flash (simulado)")
            elif c == "padrao":
                self.par.update({m["nome"]: m["padrao"] for m in self.meta})
                self.resp("parametros no padrao do firmware (na RAM; \"salvar\" para gravar)")
            elif c == "servo":
                i = int(t[1]) - 1
                if t[2] == "off":
                    self.servo[i]["lig"] = False
                    return self.resp(f"servo {i + 1} solto")
                self.mover(i, num(t[2]))
                self.resp(f"servo {i + 1} alvo {self.servo[i]['alvo']:.1f}")
            elif c == "servos":
                for i in range(4):
                    if len(t) > 1 and t[1] == "on":
                        self.mover(i, self.servo[i]["alvo"] if self.servo[i]["lig"] else P[f"s{i + 1}_rep"])
                    else:
                        self.servo[i]["lig"] = False
                self.resp("servos ligados" if len(t) > 1 and t[1] == "on" else "servos soltos")
            elif c == "repouso":
                for i in range(4):
                    self.mover(i, P[f"s{i + 1}_rep"])
                self.resp("servos indo para o repouso")
            elif c == "garra":
                g = int(P["garra_servo"]) - 1
                self.mover(g, P["garra_aberta"] if t[1] in ("abrir", "open") else P["garra_fechada"])
                self.resp(f"garra {'abrindo' if t[1] in ('abrir', 'open') else 'fechando'} (servo {g + 1} alvo {self.servo[g]['alvo']:.1f})")
            elif c == "braco":
                for k, g in enumerate(t[1:5]):
                    self.mover(k, num(g))
                self.resp("braco alvo " + " ".join(f"{s['alvo']:.1f}" for s in self.servo))
            elif c == "marcar":
                i = int(t[1]) - 1
                if not self.servo[i]["lig"]:
                    return self.resp(f"erro: servo {i + 1} esta solto; mova ele ate a posicao antes de marcar")
                nome = f"garra_{t[2]}" if t[2] in ("aberta", "fechada") else f"s{i + 1}_{t[2]}"
                P[nome] = round(self.servo[i]["atual"], 1)
                self.resp(f"{nome}={P[nome]:g}")
            elif c in ("motor", "calib_enc"):
                m = 0 if c == "calib_enc" or t[1] == "a" else 1
                pwm = 0.4 if c == "calib_enc" else max(-1.0, min(1.0, num(t[2])))
                seg = 1.0 if c == "calib_enc" or len(t) < 4 else max(0.1, min(5.0, num(t[3])))
                self.teste = {"m": m, "pwm": max(-P["duty_max"], min(P["duty_max"], pwm)), "fim": time.time() + seg,
                              "seg": seg, "c0": list(self.enc), "calib": c == "calib_enc"}
                self.resp(f"motor {'AB'[m]} pwm {pwm:+.2f} por {seg:.1f} s (limitado a duty_max {P['duty_max']:.2f})")
            elif c == "calib_imu":
                self.resp(f"calib_imu: girou 31 graus para a esquerda; imu_inv={P['imu_inv']:g} (simulado)")
                self.resp(f"imu_inv={P['imu_inv']:g}")
            elif c == "parar":
                self.teste, self.modo, self.v, self.w = None, 0, 0.0, 0.0
                self.resp("parado (ESPERA)")
            elif c == "zerar":
                self.enc, self.rumo = [0.0, 0.0], 0.0
                self.resp("encoders e rumo zerados")
            elif c == "pca":
                self.resp("pca: MODE1=0xA0 (ativo) PRESCALE=131 (~49.8 Hz) (simulado)")
                for i, sv in enumerate(self.servo):
                    canal = int(P[f"s{i + 1}_canal"])
                    if sv["lig"]:
                        us = P[f"s{i + 1}_us0"] + (P[f"s{i + 1}_us180"] - P[f"s{i + 1}_us0"]) * sv["atual"] / 180
                        self.resp(f"pca: canal {canal:2d} (servo {i + 1}): pulso {us:.0f} us = {sv['atual']:.1f} graus")
                    else:
                        self.resp(f"pca: canal {canal:2d} (servo {i + 1}): sem pulso (servo solto)")
            elif c in ("info", "scan", "tel", "ajuda"):
                self.resp(f"(simulado) {c}: i2c PCA ok, INA ok, MPU ok, ToF ok | modo {self.modo}")
            else:
                self.resp(f"comando desconhecido: '{c}' (digite ajuda)")
        except (IndexError, ValueError):
            self.resp(f"erro no comando: {linha}")

    def rodar(self):
        dt, k = 0.02, 0
        while True:
            time.sleep(dt)
            k += 1
            P = self.par
            if time.time() - self.t_q > P["watchdog"] / 1000 and self.modo:
                self.modo, self.v, self.w = 0, 0.0, 0.0
            pwm = [0.0, 0.0]
            if self.teste:
                pwm[self.teste["m"]] = self.teste["pwm"]
                if time.time() >= self.teste["fim"]:
                    te, self.teste = self.teste, None
                    da, db = self.enc[0] - te["c0"][0], self.enc[1] - te["c0"][1]
                    self.resp(f"teste motor {'AB'[te['m']]} pwm {te['pwm']:+.2f} {te['seg']:.1f} s: enc A {da:+.0f}, "
                              f"enc B {db:+.0f} ({(da if te['m'] == 0 else db) / P['cpr']:.2f} voltas), corrente media 640 mA")
                    if te["calib"]:
                        self.resp(f"calib_enc: inv_enc_{'ab'[te['m']]}={P['inv_enc_' + 'ab'[te['m']]]:g} (use \"salvar\" para gravar)")
                        if te["m"] == 0:
                            self.comando("motor b 0.4 1")
                            self.teste["calib"] = True
                        else:
                            self.resp("calib_enc: fim. Agora o comando + deve dar contagem + nos dois motores")
            elif self.modo:
                esq = int(P["motor_esq"])
                we = (self.v - self.w * P["bitola"] / 2) / P["raio"]
                wd = (self.v + self.w * P["bitola"] / 2) / P["raio"]
                pwm[esq], pwm[1 - esq] = we / P["k_planta"], wd / P["k_planta"]
                pwm = [max(-P["duty_max"], min(P["duty_max"], u)) for u in pwm]
            for m in range(2):
                self.enc[m] += pwm[m] * P["k_planta"] * dt / (2 * math.pi) * P["cpr"]
            esq = int(P["motor_esq"])         # rumo como o giroscopio veria: (v_dir - v_esq) / bitola
            giro = (pwm[1 - esq] - pwm[esq]) * P["k_planta"] * P["raio"] / P["bitola"]
            self.rumo = (self.rumo + math.degrees(giro) * dt + 180) % 360 - 180
            for i, s in enumerate(self.servo):
                if s["lig"]:
                    vel = P[f"s{i + 1}_vel"] or 1000
                    s["atual"] += max(-vel * dt, min(vel * dt, s["alvo"] - s["atual"]))
            esq = int(P["motor_esq"])
            v_esq = pwm[esq] * P["k_planta"] * P["raio"]
            v_dir = pwm[1 - esq] * P["k_planta"] * P["raio"]
            tof = int(400 + 300 * math.sin(time.time() / 3))
            with self.lock:
                self.saida += proto.montar_telemetria(self.seq, int(self.enc[esq]), int(self.enc[1 - esq]), v_esq * 1000,
                                                      v_dir * 1000, 11870, self.modo, 0, self.rumo * 100, tof)
                self.seq = (self.seq + 1) & 0xFF
                if k % 10 == 0:
                    lig = sum(1 << i for i, s in enumerate(self.servo) if s["lig"])
                    flags = (1 if P["malha"] else 0) | (2 if self.teste else 0) | (4 if self.modo or self.teste else 0)
                    self.saida += proto.montar_status(self.seq, [round(s["atual"] * 10) for s in self.servo], lig,
                                                      150 + int(abs(pwm[0]) * 900 + abs(pwm[1]) * 900),
                                                      round(pwm[0] * 1000), round(pwm[1] * 1000), 0b1111, flags, 0,
                                                      int((time.time() - self.t0) * 1000))
                    self.seq = (self.seq + 1) & 0xFF


# ============================================================================ estado compartilhado
class Robo:
    def __init__(self):
        self.io = EspSimulado() if args.simulado else Serial(args.serial, args.baud)
        self.lock = threading.Lock()
        self.dec = proto.Decodificador()
        self.junta = proto.JuntaRespostas()
        self.seq = 0
        self.ligado = False                  # motores habilitados (MODE MANUAL)
        self.v = self.w = 0.0                # normalizado -1..1
        self.t_vel = 0.0
        self.t_pagina = 0.0
        self.tel, self.t_tel = None, 0.0
        self.status, self.t_status = None, 0.0
        self.params, self.meta, self.pv = {}, {}, 0
        self.log = collections.deque(maxlen=400)   # (n, hora, texto)
        self.n_log = 0
        self.conectado_antes = False
        self.fila_texto = collections.deque()
        self.auto = False                    # SEGUIR APRILTAG ligado na pagina
        self.com_item = False                # True apos fechar garra -> volta para AprilTag 0 (base)
        self.desligado = False               # botao DESLIGAR: motores parados ate reiniciar o painel
        self.seguidor, self.t_seguidor = None, 0.0   # ultimo datagrama do seguir_tag.py
        self.sk_udp, self.end_seguidor = None, None  # para devolver ao seguidor o rumo e se ele esta no comando

    def anotar(self, texto, origem="esp"):
        with self.lock:
            self.n_log += 1
            self.log.append((self.n_log, time.strftime("%H:%M:%S"), origem, texto))

    def prox_seq(self):
        self.seq = (self.seq + 1) & 0xFF
        return self.seq

    def texto(self, cmd):
        cmd = cmd.strip()
        if not cmd:
            return
        if len(cmd.encode()) > proto.MAX_CARGA:
            self.anotar(f"comando com mais de {proto.MAX_CARGA} letras: nao enviado", "painel")
            return
        partes = cmd.lower().split()
        if len(partes) >= 2 and partes[0] == "garra":
            if partes[1] in ("fechar", "close"):
                self.com_item = True
            elif partes[1] in ("abrir", "open"):
                self.com_item = False
        self.fila_texto.append(cmd)

    def ao_receber_linha(self, linha):
        if linha.startswith("meta|"):
            partes = linha.split("|", 5)
            if len(partes) == 6:
                _, nome, mn, mx, pad, ajuda = partes
                with self.lock:
                    self.meta[nome] = {"min": float(mn), "max": float(mx), "padrao": float(pad), "ajuda": ajuda}
                    self.pv += 1
            return
        m = re.fullmatch(r"(\w+)=(-?[\d.eE+-]+|nan|inf)", linha.strip())
        if m:
            try:
                with self.lock:
                    self.params[m.group(1)] = float(m.group(2))
                    self.pv += 1
            except ValueError:
                pass
        self.anotar(linha)

    def laco_leitura(self):
        while True:
            if not self.io.abrir():
                time.sleep(0.2)
                continue
            dados = self.io.ler()
            if not dados:
                continue
            for tipo, _seq, carga in self.dec.alimentar(dados):
                try:
                    if tipo == proto.TELEMETRIA:
                        self.tel, self.t_tel = proto.decodificar_telemetria(carga), time.time()
                    elif tipo == proto.STATUS:
                        self.status, self.t_status = proto.decodificar_status(carga), time.time()
                    elif tipo == proto.RESPOSTA:
                        linha = self.junta.alimentar(carga)
                        if linha is not None:
                            self.ao_receber_linha(linha)
                except ValueError as e:
                    self.anotar(f"quadro invalido: {e}", "painel")

    def laco_udp(self):
        import socket
        sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sk.bind(("127.0.0.1", args.udp))
        except OSError as e:
            self.anotar(f"UDP {args.udp} ocupado ({e}): seguir_tag nao vai chegar (agente MQTT rodando?)", "painel")
            return
        log(f"seguidor: escutando UDP 127.0.0.1:{args.udp}")
        self.sk_udp = sk
        while True:
            try:
                dados, self.end_seguidor = sk.recvfrom(2048)
                d = json.loads(dados)
                self.seguidor = {"v": float(d.get("v", 0)), "w": float(d.get("w", 0)),
                                 "estado": str(d.get("estado", "")), "busca": d.get("busca"), "tag": d.get("tag")}
                self.t_seguidor = time.time()
            except (ValueError, TypeError, AttributeError):
                continue

    def velocidade(self, agora):
        """(v [m/s], w [rad/s], modo) que vai para o ESP32 agora."""
        if not self.ligado:
            return 0.0, 0.0, proto.MODO_ESPERA
        manual = agora - self.t_vel < HOMEM_MORTO_S and (self.v or self.w)
        if manual:
            return self.v * args.v_max, self.w * args.w_max, proto.MODO_MANUAL
        if self.auto:
            if self.seguidor and agora - self.t_seguidor < 0.35:
                return self.seguidor["v"], self.seguidor["w"], proto.MODO_AUTONOMO
            return 0.0, 0.0, proto.MODO_AUTONOMO
        return 0.0, 0.0, proto.MODO_MANUAL

    def laco_envio(self):
        t_modo = t_pedido = 0.0
        while True:
            time.sleep(0.05)                                     # 20 Hz
            agora = time.time()
            if not self.io.abrir():
                self.conectado_antes = False
                continue
            if not self.conectado_antes:                         # (re)conectou
                self.conectado_antes = True
                self.anotar(f"conectado ao ESP32 em {self.io.nome}", "painel")
                t_pedido = agora - 2.0                           # abrir a USB costuma reiniciar o ESP32: espera ~1 s
            # pede a descricao e os valores dos parametros ate chegarem (o pedido se perde se o ESP32 reiniciou)
            if (not self.meta or not self.params) and agora - t_pedido > 3.0:
                t_pedido = agora
                for c in ("params_info", "params", "info"):
                    if c not in self.fila_texto:
                        self.fila_texto.append(c)
            # motores ligados enquanto a pagina estiver aberta (e ninguem apertou DESLIGAR)
            viva = agora - self.t_pagina < PAGINA_MORTA_S
            if self.ligado and not viva:
                self.anotar(f"pagina sem resposta ha {PAGINA_MORTA_S} s: motores DESLIGADOS", "painel")
            elif not self.ligado and viva and not self.desligado:
                self.anotar("pagina aberta: motores LIGADOS", "painel")
            self.ligado = viva and not self.desligado
            # texto (um por ciclo, para nao entupir a serial)
            if self.fila_texto:
                self.io.escrever(proto.montar_texto(self.fila_texto.popleft(), self.prox_seq()))
            # modo: na hora em que muda e a cada 1 s (o ESP32 cai para ESPERA no watchdog)
            v, w, modo = self.velocidade(agora)
            self.enviado = (v, w)
            if agora - t_modo > 1.0 or modo != getattr(self, "_modo_enviado", None):
                self.io.escrever(proto.montar_modo(modo, self.prox_seq()))
                self._modo_enviado, t_modo = modo, agora
            self.io.escrever(proto.montar_cmd_vel(v, w, self.prox_seq()))
            self.retorno_seguidor(agora, modo)

    def retorno_seguidor(self, agora, modo):
        """Devolve ao seguir_tag.py (no endereco de onde ele manda) o rumo do giroscopio, a velocidade medida e
        se ele esta no comando agora. A busca de tag gira pelo rumo e so anda quando "ativo"."""
        if not self.sk_udp or not self.end_seguidor or agora - self.t_seguidor > 2.0:
            return
        tel = self.tel if agora - self.t_tel < 0.5 else None
        st = self.status if agora - self.t_status < 2.0 else None
        msg = {"ativo": modo == proto.MODO_AUTONOMO, "ts": round(agora, 3),
               "rumo_graus": tel["rumo_graus"] if tel else None,
               "v_m_s": round((tel["v_esq_m_s"] + tel["v_dir_m_s"]) / 2, 4) if tel else None,
               "mpu": st["i2c"]["mpu6050"] if st else None,
               "com_item": self.com_item}
        try:
            self.sk_udp.sendto(json.dumps(msg).encode(), self.end_seguidor)
        except OSError:
            pass

    def estado(self, desde):
        agora = time.time()
        self.t_pagina = agora
        with self.lock:
            log = [x for x in self.log if x[0] > desde]
            return {
                "conectado": self.io.nome is not None and (args.simulado or getattr(self.io, "s", None) is not None),
                "porta": self.io.nome, "simulado": args.simulado, "ligado": self.ligado,
                "v_max": args.v_max, "w_max": args.w_max, "camera": args.camera,
                "tel": self.tel, "idade_tel": round(agora - self.t_tel, 2) if self.t_tel else None,
                "status": self.status, "idade_status": round(agora - self.t_status, 2) if self.t_status else None,
                "pv": self.pv, "log": log, "log_n": self.n_log,
                "enviando": {"v": round(getattr(self, "enviado", (0, 0))[0], 3), "w": round(getattr(self, "enviado", (0, 0))[1], 3)},
                "auto": self.auto, "desligado": self.desligado,
                "seguidor": dict(self.seguidor, idade=round(agora - self.t_seguidor, 2)) if self.seguidor else None,
            }


robo = Robo()


def desligar_pi():
    time.sleep(2)                          # da tempo do ESP32 receber o "parar" e a pagina receber a resposta
    for cmd in (["sudo", "-n", "/usr/sbin/poweroff"], ["systemctl", "poweroff"]):
        try:
            r = __import__("subprocess").run(cmd, capture_output=True, text=True, timeout=10)
            if r.returncode == 0:
                return
            erro = (r.stderr or r.stdout).strip()
        except (OSError, __import__("subprocess").TimeoutExpired) as e:
            erro = str(e)
    robo.anotar(f"NAO consegui desligar o Pi ({erro}). Falta a permissao: rode 'python robo.py instalar' "
                "com o robo na rede, ou desligue pela chave geral.", "painel")
HTML = os.path.join(AQUI, "painel_robo.html")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def responder(self, cod, corpo, tipo="application/json"):
        if not isinstance(corpo, bytes):
            corpo = json.dumps(corpo).encode()
        self.send_response(cod)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path in ("/", "/index.html"):
            try:
                return self.responder(200, open(HTML, "rb").read(), "text/html; charset=utf-8")
            except OSError:
                return self.responder(500, {"erro": "painel_robo.html nao encontrado ao lado do painel_robo.py"})
        if u.path == "/api/estado":
            return self.responder(200, robo.estado(int(q.get("desde", ["0"])[0] or 0)))
        if u.path == "/api/params":
            with robo.lock:
                return self.responder(200, {"params": robo.params, "meta": robo.meta, "pv": robo.pv})
        self.responder(404, {"erro": "nao existe"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            d = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self.responder(400, {"erro": "json invalido"})
        u = urlparse(self.path).path
        if u == "/api/vel":
            lim = lambda x: max(-1.0, min(1.0, float(x)))  # noqa: E731
            robo.v, robo.w, robo.t_vel = lim(d.get("v", 0)), lim(d.get("w", 0)), time.time()
            robo.t_pagina = robo.t_vel
            return self.responder(200, {"ok": True, "ligado": robo.ligado})
        if u == "/api/ligar":
            robo.ligado = bool(d.get("on"))
            robo.v = robo.w = 0.0
            robo.t_pagina = time.time()
            robo.anotar("motores LIGADOS (MANUAL)" if robo.ligado else "motores desligados (ESPERA)", "painel")
            return self.responder(200, {"ok": True, "ligado": robo.ligado})
        if u == "/api/auto":
            robo.auto = bool(d.get("on"))
            robo.anotar("SEGUIR APRILTAG ligado" if robo.auto else "seguir AprilTag desligado", "painel")
            return self.responder(200, {"ok": True, "auto": robo.auto})
        if u == "/api/parar":                 # tecla espaco: para o movimento (os motores continuam ligados)
            robo.v, robo.w, robo.auto, robo.t_vel = 0.0, 0.0, False, 0.0
            robo.anotar("parar movimento (espaco)", "painel")
            return self.responder(200, {"ok": True})
        if u == "/api/desligar":              # botao vermelho: para tudo e desliga o Pi
            robo.desligado, robo.ligado, robo.auto, robo.v, robo.w = True, False, False, 0.0, 0.0
            robo.fila_texto.appendleft("parar")
            robo.anotar("DESLIGAR: motores parados" + (" (simulado: o Pi NAO desliga)" if args.simulado else
                                                       "; desligando o Raspberry Pi em 2 s"), "painel")
            if not args.simulado:
                threading.Thread(target=desligar_pi, daemon=True).start()
            return self.responder(200, {"ok": True, "simulado": args.simulado})
        if u == "/api/cmd":
            cmds = d.get("cmds") or [d.get("texto", "")]
            for c in cmds:
                robo.texto(str(c))
                if c.strip():
                    robo.anotar(c.strip(), "voce")
            return self.responder(200, {"ok": True})
        self.responder(404, {"erro": "nao existe"})


def main():
    threading.Thread(target=robo.laco_leitura, daemon=True).start()
    threading.Thread(target=robo.laco_envio, daemon=True).start()
    if args.udp:
        threading.Thread(target=robo.laco_udp, daemon=True).start()
    srv = ThreadingHTTPServer(("0.0.0.0", args.porta), Handler)
    srv.daemon_threads = True
    log(f"painel em http://0.0.0.0:{args.porta}  ({'ESP32 SIMULADO' if args.simulado else 'serial ' + args.serial})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        robo.ligado = False
        try:
            robo.io.escrever(proto.montar_cmd_vel(0, 0, robo.prox_seq()) + proto.montar_modo(proto.MODO_ESPERA, robo.prox_seq()))
        except Exception:  # noqa: BLE001
            pass
        log("painel encerrado (motores em ESPERA)")


if __name__ == "__main__":
    main()
