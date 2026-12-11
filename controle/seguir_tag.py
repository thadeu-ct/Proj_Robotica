#!/usr/bin/env python3
"""
Seguir a AprilTag: roda NO Pi, le a tag calculada pelo camera_server.py (/tags) e manda velocidade
(v, w) para o ESP32 pelo protocolo de protocolo_esp32.py. O ESP32 faz o PI de cada roda.

    python3 seguir_tag.py                 # SIMULADO: so mostra o que mandaria (padrao, seguro)
    python3 seguir_tag.py --motores       # manda direto pela serial (config_seguir.json: serial/baud)
    python3 seguir_tag.py --agente        # manda ao agente MQTT (dono da serial), UDP 127.0.0.1:8095
    python3 seguir_tag.py --tag 3 --parar-a 25     # sobrescreve a config so nesta execucao

Parametros (tag alvo, distancia de parada, ganhos, limites): config_seguir.json, na mesma pasta.
Precisa do camera_server.py rodando (ele e o dono da camera). Usa so a biblioteca padrao + pyserial
(este so com --motores; no Pi ja existe no python3 do sistema).

Estados:
    PROCURANDO  tag alvo nao vista ha mais de procurar_apos_s: BUSCA (parametros busca_* do config_seguir.json):
                gira de busca_passo_graus em busca_passo_graus, parando busca_olhar_s em cada um para a camera ver
                (a AprilTag nao sai com o robo girando); deu a volta inteira sem achar -> anda busca_avancar_cm
                reto e recomeca. O angulo girado vem do giroscopio do ESP32 (MPU-6050, devolvido pelo painel ou
                pelo agente); sem ele, e estimado pelo tempo. Fases da busca: OLHANDO, GIRANDO, AVANCANDO, DESISTIU.
                O primeiro giro e para o lado em que a tag foi vista pela ultima vez.
    PERDIDA     tag sumiu ha mais de parar_se_perder_tag_s: para
    ALINHANDO   |angulo| > alinhar_antes_se_maior_que_graus: gira no lugar
    APROXIMANDO anda e corrige o rumo; v proporcional ao erro de distancia, w ao angulo
    CHEGOU      dentro da tolerancia de distancia e angulo: para (com histerese para nao ficar tremendo)
Convencao: v > 0 = frente; w > 0 = gira para a ESQUERDA. Na tag, angulo > 0 = tag a DIREITA -> w negativo.
"""
import argparse
import json
import math
import os
import signal
import sys
import threading
import time
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import protocolo_esp32 as proto  # noqa: E402


def mostrar(msg):
    """print que nunca derruba o controle (ex.: terminal ssh fechado com o robo andando)."""
    try:
        print(msg, flush=True)
    except (BrokenPipeError, OSError):
        pass


def carregar_config(path):
    with open(path) as f:
        cfg = json.load(f)
    return {k: v for k, v in cfg.items() if not k.startswith("_")}


# --------------------------------------------------------------------------- leitura das tags do Pi
class LeitorTags(threading.Thread):
    """Long-poll em /tags: recebe cada resultado novo da AprilTag assim que o Pi calcula."""

    def __init__(self, url):
        super().__init__(daemon=True)
        self.url = url
        self.snap = None
        self.t_recv = 0.0
        self.erro = "aguardando o camera_server"
        self.rodando = True

    def run(self):
        seq = 0
        while self.rodando:
            try:
                with urllib.request.urlopen(f"{self.url}?depois={seq}", timeout=3) as r:
                    snap = json.loads(r.read().decode())
                seq = snap.get("seq", 0)
                self.snap, self.t_recv, self.erro = snap, time.time(), ""
            except Exception as e:
                self.erro = f"sem /tags ({e.__class__.__name__}: {e}). O camera_server.py esta rodando?"
                time.sleep(0.5)


# --------------------------------------------------------------------------- saida para os motores
# Toda saida tem a mesma interface: iniciar(), comando(v, w, estado, tag), fechar().
# Assim o controle nao sabe (nem precisa saber) se esta falando com a serial, com o agente MQTT ou com ninguem.
class SaidaSimulada:
    nome = "SIMULADO (nada vai para os motores)"

    def iniciar(self):
        pass

    def comando(self, v, w, estado, tag, busca=None):
        pass

    def retorno(self):
        return None             # sem robo: a busca estima o giro pelo tempo

    def fechar(self):
        pass


class SaidaSerial:
    """Dono da serial: manda CMD_VEL direto ao ESP32. Use so quando NAO houver o agente MQTT rodando."""

    def __init__(self, porta, baud):
        import serial  # pyserial; no Pi: python3 do sistema ja tem
        self.s = serial.Serial(porta, baud, timeout=0)
        self.dec = proto.Decodificador()
        self.nome = f"serial {porta} @ {baud}"
        self.seq = 0
        self.telemetria = None        # ultimo dict de proto.decodificar_telemetria
        self.t_tel = 0.0
        self.mpu = None

    def _env(self, quadro):
        self.s.write(quadro)
        self.seq = (self.seq + 1) & 0xFF

    def iniciar(self):
        self._env(proto.montar_modo(proto.MODO_AUTONOMO, self.seq))
        self.t_modo = time.monotonic()

    def comando(self, v, w, estado, tag, busca=None):
        # reenvia o MODE a cada 1 s: se o ESP32 reiniciar ou o watchdog dele cair para ESPERA,
        # ele volta a andar sozinho (em ESPERA o firmware ignora CMD_VEL)
        if time.monotonic() - self.t_modo >= 1.0:
            self._env(proto.montar_modo(proto.MODO_AUTONOMO, self.seq))
            self.t_modo = time.monotonic()
        self._env(proto.montar_cmd_vel(v, w, self.seq))
        for tipo, _, carga in self.dec.alimentar(self.s.read(4096)):
            if tipo == proto.TELEMETRIA:
                self.telemetria, self.t_tel = proto.decodificar_telemetria(carga), time.monotonic()
            elif tipo == proto.STATUS:
                self.mpu = proto.decodificar_status(carga)["i2c"]["mpu6050"]

    def retorno(self):
        t = self.telemetria
        if not t or time.monotonic() - self.t_tel > 0.5:
            return None
        return {"ativo": True, "rumo_graus": t["rumo_graus"], "v_m_s": (t["v_esq_m_s"] + t["v_dir_m_s"]) / 2,
                "mpu": self.mpu}

    def fechar(self):
        for _ in range(3):
            self._env(proto.montar_cmd_vel(0.0, 0.0, self.seq))
        self._env(proto.montar_modo(proto.MODO_ESPERA, self.seq))
        self.s.close()


class SaidaAgente:
    """Manda (v, w, estado) por UDP para o dono da serial (painel_robo.py ou mqtt/robo_agente.py), que decide
    o modo (MANUAL/AUTONOMO) e o homem-morto do contrato. Um datagrama JSON por passo (20 Hz):
        {"v": m/s, "w": rad/s, "estado": "APROXIMANDO", "busca": "GIRANDO" ou null, "seq": n, "ts": epoch_s,
         "tag": {"id": 0, "dist_cm": 52.3, "angulo_deg": 4.1} ou null}
    O dono da serial para o robo se ficar mais de 0,35 s sem datagrama. Ele responde no mesmo socket, a 20 Hz:
        {"ativo": true se o seguidor esta no comando agora, "rumo_graus": giroscopio do ESP32 ou null,
         "v_m_s": velocidade medida ou null, "mpu": MPU-6050 presente (true/false/null)}"""

    def __init__(self, destino):
        import socket
        host, porta = destino.rsplit(":", 1)
        self.end = (host, int(porta))
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setblocking(False)
        self.nome = f"painel/agente MQTT udp://{destino}"
        self.seq = 0
        self.ret, self.t_ret = None, 0.0

    def iniciar(self):
        pass

    def retorno(self):
        while True:                                     # le tudo o que chegou; vale o ultimo
            try:
                d = json.loads(self.sock.recv(2048))
                if isinstance(d, dict):
                    self.ret, self.t_ret = d, time.monotonic()
            except (BlockingIOError, ConnectionRefusedError):
                break
            except (OSError, ValueError):
                break
        return self.ret if time.monotonic() - self.t_ret < 0.5 else None

    def comando(self, v, w, estado, tag, busca=None):
        msg = {"v": round(v, 4), "w": round(w, 4), "estado": estado, "busca": busca, "seq": self.seq,
               "ts": round(time.time(), 3),
               "tag": ({"id": tag["id"], "dist_cm": tag["dist_cm"], "angulo_deg": tag["angulo_deg"]} if tag else None)}
        try:
            self.sock.sendto(json.dumps(msg).encode(), self.end)
        except OSError:                                 # ninguem escutando ainda (painel subindo)
            pass
        self.seq += 1

    def fechar(self):
        for _ in range(3):
            self.comando(0.0, 0.0, "PARADO", None)
        self.sock.close()


# --------------------------------------------------------------------------- controle
def limitar(x, lim):
    return max(-lim, min(lim, x))


def rampa(atual, alvo, taxa, dt):
    passo = taxa * dt
    return atual + limitar(alvo - atual, passo)


def dif_graus(a, b):
    """a - b em graus, no intervalo (-180, 180]."""
    d = (a - b) % 360.0
    return d - 360.0 if d > 180.0 else d


class Busca:
    """Procura a tag quando ela nao aparece: gira em passos (parando para a camera olhar) ate dar a volta
    inteira; se nao achou, anda reto um pouco e recomeca. Tudo em config_seguir.json (busca_*).
    passo(retorno, dt) -> (v, w) alvo. retorno = o que o dono da serial devolve (rumo, v medida) ou None."""

    def __init__(self, cfg):
        self.c = cfg
        self.reiniciar(+1)

    def reiniciar(self, sentido):
        self.fase = "OLHANDO"
        self.sentido = 1 if sentido >= 0 else -1          # +1 = gira para a esquerda
        self.t_fase = 0.0
        self.girado_passo = 0.0                            # graus neste passo
        self.girado_volta = 0.0                            # graus desde o ultimo avanco
        self.andado_cm = 0.0
        self.ciclos = 0                                    # voltas inteiras + avancos sem achar
        self.rumo_ant = None
        self.fonte = "tempo"
        self.folga = self.c["busca_folga_graus"]          # aprende: quanto o robo ainda gira depois de parar
        self.giro_parando = 0.0
        self.veio_de_giro = False

    def _medir_giro(self, ret, w_cmd, dt):
        """Graus girados neste passo de controle, no sentido da busca. Giroscopio se houver; senao, estimado."""
        rumo = ret.get("rumo_graus") if ret and ret.get("mpu") is not False else None
        if rumo is None:
            self.rumo_ant, self.fonte = None, "tempo"
            return math.degrees(w_cmd) * dt * self.sentido
        d = 0.0 if self.rumo_ant is None else dif_graus(rumo, self.rumo_ant)
        self.rumo_ant, self.fonte = rumo, "giroscopio"
        return d * self.sentido

    def _entrar(self, fase):
        self.veio_de_giro = self.fase == "GIRANDO" and fase == "OLHANDO"
        self.giro_parando = 0.0
        self.fase, self.t_fase = fase, 0.0
        self.girado_passo = self.andado_cm = 0.0

    def passo(self, ret, v_atual, w_atual, dt):
        c = self.c
        self.t_fase += dt
        giro = self._medir_giro(ret, w_atual, dt)          # mede sempre (o robo ainda gira por inercia)
        if self.fase == "DESISTIU":
            return 0.0, 0.0
        if self.fase == "OLHANDO":
            self.girado_volta += giro
            self.giro_parando += giro
            if self.t_fase < c["busca_olhar_s"]:
                return 0.0, 0.0
            if self.veio_de_giro and self.fonte == "giroscopio":   # media do quanto passou do ponto
                self.folga = max(0.0, min(c["busca_passo_graus"] * 0.8, 0.5 * self.folga + 0.5 * self.giro_parando))
            if self.girado_volta >= 360.0 - c["busca_passo_graus"] / 2:
                if c["busca_avancar_cm"] <= 0:              # nao anda: so gira de novo
                    self.girado_volta = 0.0
                    self._entrar("GIRANDO")
                else:
                    self._entrar("AVANCANDO")
            else:
                self._entrar("GIRANDO")
            return 0.0, 0.0
        if self.fase == "GIRANDO":
            self.girado_passo += giro
            self.girado_volta += giro
            # para um pouco antes: o robo ainda gira depois que o comando zera (inercia + rampa)
            alvo = c["busca_passo_graus"] - self.folga
            limite_s = math.radians(c["busca_passo_graus"]) / c["busca_w_rad_s"] * 3 + 1.0
            if self.girado_passo >= alvo or self.t_fase > limite_s:
                self._entrar("OLHANDO")
                return 0.0, 0.0
            return 0.0, self.sentido * c["busca_w_rad_s"]
        # AVANCANDO: reto (o ESP32 segura o rumo pelo giroscopio)
        v_med = ret.get("v_m_s") if ret else None
        self.andado_cm += 100.0 * abs(v_med if v_med is not None else v_atual) * dt
        limite_s = c["busca_avancar_cm"] / 100.0 / c["busca_v_m_s"] * 2 + 1.0
        if self.andado_cm >= c["busca_avancar_cm"] or self.t_fase > limite_s:
            self.ciclos += 1
            self.girado_volta = 0.0
            self._entrar("DESISTIU" if c["busca_ciclos_max"] and self.ciclos >= c["busca_ciclos_max"] else "OLHANDO")
            return 0.0, 0.0
        return c["busca_v_m_s"], 0.0


class Seguidor:
    def __init__(self, cfg):
        self.c = cfg
        self.estado = "PROCURANDO"
        self.v = self.w = 0.0          # comando ja com rampa
        self.t_visto = 0.0             # ultima vez que a tag alvo apareceu
        self.ultimo_angulo = 0.0       # onde a tag foi vista por ultimo (o 1o giro da busca vai para la)
        self.busca = Busca(cfg)
        self.buscando = False

    @property
    def fase_busca(self):
        return self.busca.fase if self.buscando else None

    def escolher(self, tags, ignoradas=(), com_item=False):
        validas = [t for t in tags if "dist_cm" in t]
        if self.c["tag_alvo"] is not None:
            validas = [t for t in validas if t["id"] == self.c["tag_alvo"]]
        elif com_item:
            # Com item na garra: volta exclusivamente para a base (AprilTag 0)
            validas = [t for t in validas if t["id"] == 0]
        else:
            # Procurando item: ignora a base (0) e tags marcadas como icosaedro
            validas = [t for t in validas if t["id"] != 0 and t["id"] not in ignoradas]
        return min(validas, key=lambda t: t["dist_cm"]) if validas else None

    def passo(self, snap, agora, dt, ret=None):
        """Devolve (v, w, tag) ja com rampa. snap = ultimo JSON do /tags (ou None).
        ret = retorno do dono da serial (rumo do giroscopio, velocidade, se o seguidor esta no comando) ou None."""
        c = self.c
        ativo = ret.get("ativo", True) if ret else True
        ignoradas = set(snap.get("ignoradas", [])) if snap else set()
        com_item = bool(ret.get("com_item", False)) if ret else False
        tag = self.escolher(snap["tags"], ignoradas, com_item) if snap else None
        # tag de um quadro velho (camera_server travou ou tag sumiu) nao vale
        if tag is not None and agora - snap.get("ts_frame", agora) > 0.5:
            tag = None

        v_alvo = w_alvo = 0.0
        if tag is None:
            sumida = agora - self.t_visto
            if sumida > c["procurar_apos_s"]:
                self.estado = "PROCURANDO"
                if not ativo or not c["busca_ligada"]:
                    # outro esta no comando (painel sem SEGUIR, modo MANUAL): a busca recomeca quando voltar
                    self.buscando = False
                else:
                    if not self.buscando:
                        # tag a DIREITA (angulo > 0) -> gira para a direita (sentido -1)
                        self.busca.reiniciar(-1 if self.ultimo_angulo > 0 else +1)
                        self.buscando = True
                    v_alvo, w_alvo = self.busca.passo(ret, self.v, self.w, dt)
            elif sumida > c["parar_se_perder_tag_s"]:
                self.estado = "PERDIDA"
            # entre 0 e parar_se_perder_tag_s: mantem o comando anterior (tag piscou um quadro)
            else:
                v_alvo, w_alvo = self.v, self.w
        else:
            self.t_visto = agora
            self.buscando = False
            self.ultimo_angulo = tag["angulo_deg"]
            erro_d = tag["dist_cm"] - c["parar_a_cm"]
            ang = tag["angulo_deg"]
            dentro = abs(erro_d) <= c["tolerancia_cm"] and abs(ang) <= c["tolerancia_graus"]
            saiu = abs(erro_d) > 2 * c["tolerancia_cm"] or abs(ang) > 2 * c["tolerancia_graus"]
            if dentro or (self.estado == "CHEGOU" and not saiu):
                self.estado = "CHEGOU"
            else:
                w_alvo = limitar(-c["ganho_w_por_grau"] * ang, c["w_max_rad_s"])
                if abs(ang) > c["alinhar_antes_se_maior_que_graus"]:
                    self.estado = "ALINHANDO"              # gira no lugar
                else:
                    self.estado = "APROXIMANDO"
                    fator = 1.0 - abs(ang) / c["alinhar_antes_se_maior_que_graus"]   # anda menos quando torto
                    v_alvo = limitar(c["ganho_v_por_cm"] * erro_d, c["v_max_m_s"]) * fator
                    if abs(erro_d) > c["tolerancia_cm"] and abs(v_alvo) < c["v_min_m_s"]:
                        v_alvo = math.copysign(c["v_min_m_s"], erro_d)   # vence o atrito no final da aproximacao
                    v_alvo = max(v_alvo, -c["v_max_m_s"] / 2)   # se passou do ponto, recua devagar

        self.v = rampa(self.v, v_alvo, c["rampa_v_m_s2"], dt)
        # na busca a rampa e mais curta: com a do seguidor, um passo de 30 graus viraria ~60 (o robo nao freia a tempo)
        self.w = rampa(self.w, w_alvo, c["busca_rampa_w_rad_s2"] if self.buscando else c["rampa_w_rad_s2"], dt)
        if v_alvo == 0 and w_alvo == 0 and (self.estado in ("CHEGOU", "PERDIDA") or self.buscando):
            # parada: zera direto abaixo de um limiar para nao ficar "arrastando" um resto de rampa
            if abs(self.v) < 0.01:
                self.v = 0.0
            if abs(self.w) < 0.05:
                self.w = 0.0
        return self.v, self.w, tag


def main():
    p = argparse.ArgumentParser(description="Robo vai ate a AprilTag e para (ver config_seguir.json)")
    p.add_argument("--config", default=os.path.join(AQUI, "config_seguir.json"))
    p.add_argument("--motores", action="store_true", help="manda direto pela serial ao ESP32 (sem agente MQTT)")
    p.add_argument("--agente", nargs="?", const="127.0.0.1:8095", default=None,
                   help="manda (v, w, estado) por UDP ao agente MQTT, que e o dono da serial (padrao 127.0.0.1:8095)")
    p.add_argument("--tag", type=int, default=None, help="sobrescreve tag_alvo (-1 = qualquer uma)")
    p.add_argument("--parar-a", type=float, default=None, help="sobrescreve parar_a_cm")
    p.add_argument("--segundos", type=float, default=0, help="encerra depois de N s (0 = ate Ctrl+C)")
    args = p.parse_args()

    cfg = carregar_config(args.config)
    if args.tag is not None:
        cfg["tag_alvo"] = None if args.tag < 0 else args.tag
    if args.parar_a is not None:
        cfg["parar_a_cm"] = args.parar_a

    if args.motores and args.agente:
        sys.exit("use --motores (serial direta) OU --agente (via agente MQTT), nao os dois")
    if args.motores:
        saida = SaidaSerial(cfg["serial"], cfg["baud"])
    elif args.agente:
        saida = SaidaAgente(args.agente)
    else:
        saida = SaidaSimulada()
    leitor = LeitorTags(cfg["url_tags"])
    leitor.start()
    seg = Seguidor(cfg)
    alvo = "qualquer tag" if cfg["tag_alvo"] is None else f"tag ID {cfg['tag_alvo']}"
    mostrar(f"[seguir] {alvo}, parar a {cfg['parar_a_cm']:.0f} cm | saida: {saida.nome} | Ctrl+C para")

    parar = threading.Event()
    signal.signal(signal.SIGINT, lambda *a: parar.set())
    signal.signal(signal.SIGTERM, lambda *a: parar.set())

    dt = 1.0 / cfg["taxa_comando_hz"]
    t0 = t_ant = time.monotonic()
    t_print = 0.0
    saida.iniciar()
    try:
        while not parar.is_set():
            agora_m = time.monotonic()
            ret = saida.retorno()
            v, w, tag = seg.passo(leitor.snap, time.time(), agora_m - t_ant, ret)
            t_ant = agora_m
            saida.comando(v, w, seg.estado, tag, seg.fase_busca)
            if agora_m - t_print >= 0.2:
                t_print = agora_m
                info = (f"ID {tag['id']} {tag['dist_cm']:5.1f} cm {tag['angulo_deg']:+5.1f} graus" if tag
                        else (leitor.erro or "sem tag"))
                if seg.buscando:
                    b = seg.busca
                    info += (f" | busca {b.fase} volta {b.girado_volta:.0f} graus, andou {b.andado_cm:.0f} cm,"
                             f" ciclo {b.ciclos} ({b.fonte})")
                elif ret and not ret.get("ativo", True):
                    info += " | (nao esta no comando)"
                mostrar(f"{time.strftime('%H:%M:%S')} {seg.estado:11s} v {v:+.3f} m/s  w {w:+.2f} rad/s  | {info}")
            if args.segundos and agora_m - t0 >= args.segundos:
                break
            parar.wait(max(0.0, dt - (time.monotonic() - agora_m)))
    finally:
        # para os motores (o ESP32 tambem para sozinho em 250 ms sem quadro; o agente, em 0,5 s)
        saida.fechar()
        leitor.rodando = False
        mostrar("[seguir] parado (mandou v=0, w=0)")


if __name__ == "__main__":
    main()
