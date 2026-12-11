#!/usr/bin/env python3
"""
robo.py — um comando para tudo, no Windows, no Mac e no Linux (guia completo: COMO_USAR.md).

    python robo.py instalar             1a vez: ambiente Python, senha do servidor, chave SSH do Pi
    python robo.py checar               confere Pi, ESP32, servidor do professor e o que falta (nao muda nada)
    python robo.py painel               TESTE NO LAB: camera + dirigir + braco + seguir AprilTag no navegador
    python robo.py competicao           PROVA: video WHIP + telemetria MQTT + YOLO + dashboard (Ctrl+C para)
    python robo.py rede arena|labiot    troca o Wi-Fi do Pi (rode com o PC na rede em que o Pi esta AGORA)
    python robo.py gravar-esp           grava no ESP32 o firmware pronto (firmware/bin), pelo Pi
    python robo.py parar                para tudo no Pi (painel, seguidor, agente MQTT); o robo fica parado

Opcoes: --pi IP (se o Pi nao for achado sozinho), e em "competicao": --sem-servidor, --sem-motores.
Usa so a biblioteca padrao do Python + o "ssh"/"scp" do sistema (Windows 10/11 ja tem).
"""
import argparse
import getpass
import json
import os
import platform
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
GS = RAIZ / "ground_station"
CFG_LOCAL = GS / "config_local.json"
LOGS = RAIZ / "logs"
VENV = RAIZ / ".venv"
WINDOWS = os.name == "nt"
MAC = platform.system() == "Darwin"
PI_USER = os.environ.get("PI_USER", "puc")
PI_NOMES = ["puc1.local", "192.168.1.70"]      # o Pi e achado pelo nome (mDNS); o IP do lab e o reserva
MODELO = RAIZ / "visao" / "pi" / "models" / "nano_LR.pt"
TAG_ARGS = "--tag-mm 42 --tag-familias 25h9"

if WINDOWS:
    os.system("")                              # liga as cores ANSI no terminal do Windows


def say(m): print(f"\033[1;36m==> {m}\033[0m", flush=True)
def ok(m): print(f"   \033[1;32mOK\033[0m    {m}", flush=True)
def aviso(m): print(f"   \033[1;33mAVISO\033[0m {m}", flush=True)
def erro(m): print(f"   \033[1;31mERRO\033[0m  {m}", flush=True)


def morrer(m):
    print(f"\033[1;31m[erro] {m}\033[0m", flush=True)
    sys.exit(1)


# ============================================================================ configuracao e ambiente
def config():
    try:
        return json.loads(CFG_LOCAL.read_text())
    except (OSError, ValueError):
        return {}


def python_venv():
    """Python com as bibliotecas (aiortc, av, ultralytics...). Prefere o .venv da raiz (robo.py instalar)."""
    for p in [VENV / "Scripts" / "python.exe", VENV / "bin" / "python",
              GS / ".venv" / "bin" / "python", RAIZ / "visao" / "pc" / ".venv" / "bin" / "python"]:
        if p.exists():
            return str(p)
    return None


def tem_modulo(py, mod):
    return py and subprocess.run([py, "-c", f"import {mod}"], capture_output=True).returncode == 0


# ============================================================================ Pi e rede
def porta_aberta(host, porta, timeout=3.0):
    try:
        with socket.create_connection((host, porta), timeout=timeout):
            return True
    except OSError:
        return False


def resolver(nome, timeout=4.0):
    res = []
    t = threading.Thread(target=lambda: res.append(socket.gethostbyname(nome)), daemon=True)
    t.start()
    t.join(timeout)
    return res[0] if res else None


def achar_pi(args, obrigatorio=True):
    cands = [args.pi] if getattr(args, "pi", None) else []
    cands += [os.environ.get("PI_IP"), config().get("pi")] + PI_NOMES
    for c in [c for c in cands if c]:
        ip = c if c[0].isdigit() else resolver(c)
        if ip and porta_aberta(ip, 22, 3):
            return ip
    if obrigatorio:
        morrer("nao achei o Raspberry Pi (puc1.local / 192.168.1.70). O PC esta na mesma rede do robo? "
               "O robo esta ligado (espere ~1 min)? Se souber o IP: python robo.py ... --pi IP")
    return None


def meu_ip(destino):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((destino, 5000))
        return s.getsockname()[0]
    finally:
        s.close()


SSH_OPTS = ["-o", "ConnectTimeout=6", "-o", "StrictHostKeyChecking=accept-new", "-o", "ServerAliveInterval=10"]


def ssh(pi, script, capturar=False, timeout=180):
    """Roda um script bash no Pi (vai pela entrada padrao: nada de aspas quebrando no Windows)."""
    # bytes (nao texto): no Windows o modo texto trocaria \n por \r\n e o bash do Pi nao entende
    r = subprocess.run(["ssh", *SSH_OPTS, f"{PI_USER}@{pi}", "bash -s"], input=script.encode(),
                       capture_output=capturar, timeout=timeout)
    return r.stdout.decode(errors="replace") if capturar else r.returncode


def ssh_sem_senha(pi):
    return subprocess.run(["ssh", *SSH_OPTS, "-o", "BatchMode=yes", f"{PI_USER}@{pi}", "true"],
                          capture_output=True, timeout=20).returncode == 0


def subir_pi(pi):
    """Copia para o Pi tudo o que roda nele (as copias em ~/yolo/robotica ficam iguais ao repo)."""
    say(f"Atualizando os arquivos do Pi ({pi})")
    grupos = {
        "yolo/robotica/": ["visao/pi/camera_server.py", "visao/pi/apriltag_pi.py", "visao/pi/iniciar_servidor.sh",
                           "visao/pi/camera_lab.json", "visao/pi/camera_pi.json"],
        "yolo/robotica/controle/": ["controle/seguir_tag.py", "controle/protocolo_esp32.py", "controle/config_seguir.json",
                                    "controle/painel_robo.py", "controle/painel_robo.html",
                                    "firmware/esp32_locomocao/parametros.h"],
        "yolo/robotica/mqtt/": ["mqtt/robo_agente.py", "mqtt/config_robo.json"],
    }
    ssh(pi, "mkdir -p yolo/robotica/controle yolo/robotica/mqtt\n")
    for dest, arqs in grupos.items():
        arqs = [str(RAIZ / a) for a in arqs if (RAIZ / a).exists()]
        if subprocess.run(["scp", "-q", *SSH_OPTS, *arqs, f"{PI_USER}@{pi}:{dest}"]).returncode != 0:
            morrer(f"falhou ao copiar para o Pi ({dest})")
    if CFG_LOCAL.exists():
        subprocess.run(["scp", "-q", *SSH_OPTS, str(CFG_LOCAL), f"{PI_USER}@{pi}:yolo/robotica/mqtt/config_local.json"])
    ok("arquivos no Pi")


PARAR_PI = """
tmux kill-session -t painel 2>/dev/null; pkill -f '[p]ainel_robo.py'
tmux kill-session -t seguir 2>/dev/null; pkill -f '[s]eguir_tag.py'
tmux kill-session -t mqtt 2>/dev/null; pkill -f '[r]obo_agente.py'
sleep 0.5
"""


# ============================================================================ processos locais (Ctrl+C para todos)
class Processos:
    def __init__(self):
        LOGS.mkdir(exist_ok=True)
        self.lista = []

    def rodar(self, nome, cmd):
        log = open(LOGS / f"{nome}.log", "w")
        kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}
        p = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, cwd=str(RAIZ), **kw)
        self.lista.append((nome, p))
        return p

    def parar(self):
        for nome, p in reversed(self.lista):
            if p.poll() is None:
                try:      # Ctrl+C "educado" primeiro: o relay de video encerra a sessao WHIP no servidor
                    p.send_signal(signal.CTRL_BREAK_EVENT if WINDOWS else signal.SIGINT)
                    p.wait(4)
                except (subprocess.TimeoutExpired, OSError, ValueError):
                    p.kill()
            print(f"   parado: {nome}")

    def esperar(self, verificar=None):
        print("\n   Ctrl+C aqui para parar tudo neste PC.\n", flush=True)
        try:
            while True:
                time.sleep(2)
                for nome, p in self.lista:
                    if p.poll() is not None and not getattr(p, "_avisado", False):
                        p._avisado = True
                        aviso(f"{nome} parou (veja logs/{nome}.log)")
                if verificar:
                    verificar()
        except KeyboardInterrupt:
            print()
            say("Parando")
            self.parar()


def abrir(url):
    print(f"   abrindo {url}")
    webbrowser.open(url)


def esperar_http(url, seg=15):
    fim = time.time() + seg
    while time.time() < fim:
        try:
            urllib.request.urlopen(url, timeout=2).read(10)
            return True
        except OSError:
            time.sleep(0.5)
    return False


# ============================================================================ comandos
def cmd_instalar(args):
    say("Python")
    if sys.version_info < (3, 10):
        morrer(f"precisa de Python 3.10 ou mais novo (este e {platform.python_version()}). Veja COMO_USAR.md")
    ok(f"Python {platform.python_version()} ({sys.executable})")
    for prog in ("ssh", "scp"):
        if not shutil.which(prog):
            morrer(f"'{prog}' nao encontrado. No Windows: Configuracoes > Aplicativos > Recursos opcionais > Cliente OpenSSH")
    ok("ssh e scp")

    say("Ambiente Python (.venv) com as bibliotecas (a 1a vez demora alguns minutos)")
    if not (VENV / ("Scripts" if WINDOWS else "bin")).exists():
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    py = str(VENV / ("Scripts/python.exe" if WINDOWS else "bin/python"))
    subprocess.run([py, "-m", "pip", "install", "-q", "--upgrade", "pip"], check=True)
    if subprocess.run([py, "-m", "pip", "install", "-r", str(RAIZ / "requirements.txt")]).returncode != 0:
        morrer("pip falhou ao instalar as bibliotecas (veja a mensagem acima)")
    ok(f"bibliotecas instaladas em {VENV}")

    say("Servidor do professor (ground_station/config_local.json, fica fora do git)")
    cfg = config()
    if cfg.get("servidor") and cfg.get("id") and cfg.get("senha"):
        ok(f"ja configurado: servidor {cfg['servidor']}, equipe {cfg['id']}")
    else:
        cfg["servidor"] = input("   IP do servidor [192.168.1.154]: ").strip() or "192.168.1.154"
        cfg["id"] = input("   ID da equipe [rover02]: ").strip() or "rover02"
        cfg["senha"] = getpass.getpass("   senha da equipe (nao aparece ao digitar): ").strip()
        CFG_LOCAL.write_text(json.dumps(cfg, indent=2))
        ok("salvo em ground_station/config_local.json")

    say("Modelo do YOLO")
    if MODELO.exists():
        ok(str(MODELO.relative_to(RAIZ)))
    else:
        aviso(f"falta {MODELO.relative_to(RAIZ)} (fica fora do git). Peca o arquivo nano_LR.pt para a equipe e "
              "coloque nessa pasta. Sem ele tudo funciona, menos o YOLO.")

    say("Chave SSH para o Pi (para nao digitar a senha do Pi toda hora)")
    chave = Path.home() / ".ssh" / "id_ed25519"
    if not chave.with_suffix(".pub").exists():
        chave.parent.mkdir(exist_ok=True)
        subprocess.run(["ssh-keygen", "-t", "ed25519", "-N", "", "-f", str(chave), "-q"], check=True)
    pi = achar_pi(args, obrigatorio=False)
    if not pi:
        aviso("Pi nao encontrado agora. Rode 'python robo.py instalar' de novo com o robo ligado na mesma rede.")
    elif ssh_sem_senha(pi):
        ok(f"o Pi ({pi}) ja aceita este PC sem senha")
    else:
        print("   digite a senha do Pi (uma vez so):")
        pub = chave.with_suffix(".pub").read_text()
        r = subprocess.run(["ssh", *SSH_OPTS, f"{PI_USER}@{pi}",
                            "mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"],
                           input=pub.strip().encode() + b"\n")
        ok("chave instalada no Pi") if r.returncode == 0 else aviso("nao consegui instalar a chave (senha errada?)")
    if pi:
        permitir_sem_senha(pi)
    say("Pronto. Proximo passo: python robo.py checar")


SUDOERS = "puc ALL=(root) NOPASSWD: /usr/sbin/poweroff, /usr/sbin/reboot, /usr/bin/nmcli"


def permitir_sem_senha(pi):
    """Deixa o Pi desligar (botao DESLIGAR do painel) e trocar de Wi-Fi (robo.py rede) sem pedir a senha.
    So esses 3 comandos; o resto do sudo continua pedindo senha."""
    say("Permissao para o painel desligar o Pi e trocar de rede sem senha")
    if subprocess.run(["ssh", *SSH_OPTS, f"{PI_USER}@{pi}", "sudo -n -l /usr/sbin/poweroff >/dev/null 2>&1"],
                      capture_output=True).returncode == 0:
        return ok("ja configurado")
    print("   digite a senha do Pi (uma vez so):")
    r = subprocess.run(["ssh", "-t", *SSH_OPTS, f"{PI_USER}@{pi}",
                        f"echo '{SUDOERS}' | sudo tee /etc/sudoers.d/robo >/dev/null && sudo chmod 440 /etc/sudoers.d/robo "
                        "&& sudo visudo -cf /etc/sudoers.d/robo >/dev/null || { sudo rm -f /etc/sudoers.d/robo; false; }"])
    ok("o painel ja pode desligar o Pi") if r.returncode == 0 else aviso("nao consegui configurar (senha errada?)")


def cmd_checar(args):
    falhou = False
    cfg = config()
    say("Este PC")
    py = python_venv()
    if py and tem_modulo(py, "aiortc"):
        ok("ambiente Python (.venv)")
    else:
        erro("falta o ambiente Python: python robo.py instalar"); falhou = True
    ok("modelo do YOLO") if MODELO.exists() else aviso("sem o modelo do YOLO (visao/pi/models/nano_LR.pt): YOLO desligado")
    if not cfg.get("servidor"):
        erro("falta ground_station/config_local.json: python robo.py instalar"); falhou = True

    serv = cfg.get("servidor")
    if serv:
        say(f"Servidor do professor ({serv}, equipe {cfg.get('id')})")
        for porta, nome in ((1883, "telemetria MQTT"), (8889, "video WHIP")):
            if porta_aberta(serv, porta):
                ok(f"{nome} (porta {porta}) responde")
            else:
                erro(f"{nome} {serv}:{porta} nao responde. PC na rede da arena (ARENA-5G)? Servidor ligado? "
                     "IP certo no config_local.json?"); falhou = True

    say("Raspberry Pi do robo")
    pi = achar_pi(args, obrigatorio=False)
    if not pi:
        erro("Pi nao encontrado (puc1.local / 192.168.1.70). Robo ligado? PC e Pi na mesma rede? "
             "Se o Pi estiver na outra rede, veja 'Trocar a rede do Pi' no COMO_USAR.md"); falhou = True
    else:
        ok(f"Pi em {pi}")
        if not ssh_sem_senha(pi):
            aviso("o Pi pede senha a cada comando: rode 'python robo.py instalar' (instala a chave SSH)")
        out = ssh(pi, f"""
nmcli -t -f ACTIVE,SSID dev wifi 2>/dev/null | sed -n 's/^yes:/rede: /p' | head -1
ls /dev/serial/by-id/ 2>/dev/null | head -1 | sed 's/^/esp: /'
{f"nc -z -w 3 {serv} 1883 && echo servidor: ok || echo servidor: falhou" if serv else ""}
for s in painel seguir mqtt cam; do tmux has-session -t $s 2>/dev/null && echo "rodando: $s"; done
""", capturar=True) or ""
        linhas = dict(l.split(": ", 1) for l in out.splitlines() if ": " in l)
        print(f"   Wi-Fi do Pi: {linhas.get('rede', '?')}")
        if "esp" in linhas:
            ok("ESP32 no USB do Pi")
        else:
            erro("ESP32 nao aparece no USB do Pi (cabo USB do ESP32 no Pi?)"); falhou = True
        if serv:
            ok("o Pi alcanca o servidor") if linhas.get("servidor") == "ok" else aviso("o Pi NAO alcanca o servidor (so importa na prova)")
        rod = [l.split(": ")[1] for l in out.splitlines() if l.startswith("rodando: ")]
        print(f"   rodando no Pi: {', '.join(rod) if rod else 'nada'}")
    print()
    print("Tudo certo." if not falhou else "Ha ERRO acima. Corrija e rode de novo.")
    return 0 if not falhou else 1


def cmd_painel(args):
    pi = achar_pi(args)
    subir_pi(pi)
    say("Ligando no Pi: camera, painel e seguidor de AprilTag")
    ssh(pi, PARAR_PI + f"""
curl -s -m 2 http://127.0.0.1:8080/status >/dev/null && echo "   camera ja no ar" || \
  bash ~/yolo/robotica/iniciar_servidor.sh 8080 {TAG_ARGS} </dev/null | tail -1
PY=$HOME/yolo/.venv/bin/python
tmux new-session -d -s painel "cd ~/yolo/robotica/controle && $PY painel_robo.py 2>&1 | tee -a ~/painel.log"
sleep 1.5
tmux new-session -d -s seguir "cd ~/yolo/robotica/controle && $PY seguir_tag.py --agente --tag {args.tag} 2>&1 | tee -a ~/seguir.log"
""")
    procs = Processos()
    host = pi
    if MAC and not args.sem_tunel:
        # no Mac o navegador pode nao ter permissao de "Rede Local": a pagina vem por um tunel SSH (localhost)
        host = "localhost"
        for porta in (8090, 8080):
            procs.rodar(f"tunel{porta}", ["ssh", *SSH_OPTS, "-N", "-o", "ExitOnForwardFailure=yes",
                                          "-L", f"{porta}:127.0.0.1:{porta}", f"{PI_USER}@{pi}"])
    if not esperar_http(f"http://{host}:8090/api/estado", 15):
        procs.parar()
        morrer("o painel nao respondeu. Log no Pi: ssh puc@PI tail -30 painel.log")
    ok(f"painel no ar: http://{host}:8090")
    py = python_venv()
    if MODELO.exists() and tem_modulo(py, "ultralytics"):
        say("YOLO neste PC (botao 'Camera com YOLO + tags' na pagina)")
        procs.rodar("detector", [py, "-u", "visao/pc/detector_pc.py", "--url", f"http://{pi}:8080/stream", "--pi", pi,
                                 "--saida-mjpeg", "8091", "--sem-janela"])
    else:
        aviso("YOLO desligado (falta o modelo ou o ambiente: python robo.py instalar)")
    abrir(f"http://{host}:8090")
    print("""
   Na pagina: motores ligados enquanto ela estiver aberta. Segure as setas (ou WASD) para dirigir; espaco para.
   SEGUIR APRILTAG: o robo segue a tag sozinho (tecla de direcao tem prioridade).
   DESLIGAR (botao vermelho, segure 3 s): para tudo e desliga o Raspberry Pi.
   Fechar este terminal NAO desliga o robo: 'python robo.py parar' desliga o painel no Pi.""")
    procs.esperar()


def cmd_competicao(args):
    cfg = config()
    py = python_venv()
    if not py or not tem_modulo(py, "aiortc"):
        morrer("falta o ambiente Python: python robo.py instalar")
    if not args.sem_servidor and not cfg.get("servidor"):
        morrer("falta ground_station/config_local.json (servidor, id, senha): python robo.py instalar")
    pi = achar_pi(args)
    eu = meu_ip(pi)
    say(f"PC {eu}  ->  Pi {pi}" + ("" if args.sem_servidor else f"  ->  servidor {cfg['servidor']} ({cfg['id']})"))
    if not args.sem_servidor and not porta_aberta(cfg["servidor"], 1883):
        aviso(f"servidor {cfg['servidor']}:1883 nao responde agora (o video e a telemetria vao tentar de novo sozinhos)")

    ssh(pi, PARAR_PI)                    # o painel de teste segura a serial do ESP32
    subir_pi(pi)
    procs = Processos()
    say("dashboard em http://localhost:8000")
    procs.rodar("dashboard", [sys.executable, "-u", "dashboard/servidor.py", "--pi", f"http://{pi}:8080"])
    say(f"relay de video (este PC {eu}:5000 -> WHIP no servidor)")
    extra = ["--sem-servidor"] if args.sem_servidor else []
    procs.rodar("gs_video", [py, "-u", "ground_station/gs_video.py", "--local", "udp://127.0.0.1:5001",
                             "--local", "udp://127.0.0.1:5002", *extra])
    procs.rodar("ver_video", [py, "-u", "ground_station/ver_video.py", "udp://127.0.0.1:5002", "--porta", "8092"])

    say(f"Pi: camera com H.264 para {eu}:5000")
    ssh(pi, f"bash yolo/robotica/iniciar_servidor.sh 8080 {TAG_ARGS} --h264 udp://{eu}:5000 </dev/null | tail -2\n")
    if not args.sem_servidor:
        motores = "" if args.sem_motores else "--motores"
        say(f"Pi: agente MQTT do robo (motores {'SIMULADOS' if args.sem_motores else 'REAIS'})")
        ssh(pi, f"""cd ~/yolo/robotica/mqtt && tmux new -d -s mqtt '../../.venv/bin/python -u robo_agente.py {motores} 2>&1 | tee agente.log'
sleep 1; tmux has-session -t mqtt && echo '   agente no ar (tmux mqtt)'
""")
        # seguidor de AprilTag: so manda (v, w) ao agente; ele so move o robo no modo AUTONOMO (tecla N no controle)
        say(f"Pi: seguidor de AprilTag ({'qualquer tag' if args.tag < 0 else f'tag {args.tag}'}), ativo no modo AUTONOMO")
        ssh(pi, f"""cd ~/yolo/robotica/controle && tmux new -d -s seguir '../../.venv/bin/python -u seguir_tag.py --agente --tag {args.tag} 2>&1 | tee -a ~/seguir.log'
sleep 1; tmux has-session -t seguir && echo '   seguidor no ar (tmux seguir)'
""")
        say("MQTT da ground station: controle do operador em http://localhost:8001")
        procs.rodar("gs_mqtt", [py, "-u", "ground_station/gs_mqtt.py"])

    vc = "http://127.0.0.1:8092/stream"
    if MODELO.exists() and tem_modulo(py, "ultralytics"):
        say("YOLO anotado em http://localhost:8091/stream")
        procs.rodar("detector", [py, "-u", "visao/pc/detector_pc.py", "--pi", pi, "--udp", "udp://127.0.0.1:5001",
                                 "--saida-mjpeg", "8091", "--dashboard", "http://127.0.0.1:8000", "--sem-janela"])
        vc = "http://127.0.0.1:8091/stream"
    else:
        aviso("YOLO desligado (falta visao/pi/models/nano_LR.pt ou o ambiente); o dashboard mostra o video cru")
    if esperar_http("http://127.0.0.1:8000/", 10):
        try:
            urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8000/api/estado",
                                   json.dumps({"video": {"vc": vc}}).encode(), {"Content-Type": "application/json"}), timeout=3)
        except OSError:
            pass
    time.sleep(4)
    say("estado do relay de video:")
    try:
        print("".join((LOGS / "gs_video.log").read_text(errors="replace").splitlines(True)[-6:]))
    except OSError:
        pass
    abrir("http://localhost:8000")
    if not args.sem_servidor:
        abrir("http://localhost:8001")
    print("   Dashboard: http://localhost:8000 (F = tela cheia)   Controle: http://localhost:8001   Logs: pasta logs/")
    time.sleep(6)
    estado = {"ok": resumo_prova(pi, not args.sem_servidor), "t": time.time(), "n": 0}

    def reconferir():                      # repete a conferencia a cada 20 s ate dar certo (no maximo 6 vezes)
        if not estado["ok"] and estado["n"] < 6 and time.time() - estado["t"] > 20:
            estado.update(ok=resumo_prova(pi, not args.sem_servidor), t=time.time(), n=estado["n"] + 1)
    procs.esperar(reconferir)


def resumo_prova(pi, com_servidor):
    """Le os logs e diz se o video e a telemetria chegaram no servidor. Devolve True se tudo OK."""
    def log_local(nome):
        try:
            return (LOGS / f"{nome}.log").read_text(errors="replace")
        except OSError:
            return ""
    say("Conferindo o envio para o servidor")
    v = log_local("gs_video")
    if not com_servidor:
        ok("video local (sem servidor)") if "5000" in v or "video" in v.lower() else aviso("relay de video sem saida ainda")
        return True
    tudo = True
    if "WHIP: publicando" in v or "conexao connected" in v:
        ok("VIDEO: publicando no servidor (WHIP)")
    else:
        tudo = False
        motivo = [l for l in v.splitlines() if "WHIP" in l][-1:] or ["sem mensagem ainda"]
        erro(f"VIDEO ainda nao publicou: {motivo[0].strip()}")
    g = log_local("gs_mqtt")
    if "conectado ao broker" in g:
        ok("TELEMETRIA (ground station): conectada ao broker")
    else:
        tudo = False
        erro("ground station nao conectou ao broker MQTT (veja logs/gs_mqtt.log)")
    a = ssh(pi, "tail -40 ~/yolo/robotica/mqtt/agente.log 2>/dev/null\n", capturar=True) or ""
    if "conectado ao broker" in a and "perdeu o broker" not in a.split("conectado ao broker")[-1]:
        ok("TELEMETRIA (robo): agente do Pi conectado ao broker")
    else:
        tudo = False
        erro("agente do Pi nao conectou ao broker (o Pi alcanca o servidor? robo na ARENA-5G?)")
    if tudo:
        print("\n   \033[1;32mTUDO CERTO: video e telemetria chegando no servidor do professor.\033[0m")
    else:
        print("\n   Algo ainda nao conectou. Ele tenta de novo sozinho; confiro de novo em 20 s.")
    return tudo


def cmd_rede(args):
    alvo = {"arena": ("ARENA-5G", 10), "labiot": ("LabIoT", -1)}[args.rede]
    pi = achar_pi(args)
    say(f"Pi ({pi}): trocando o Wi-Fi para {alvo[0]} (pode pedir a senha do Pi)")
    # --wait 0: o pedido fica com o NetworkManager do Pi e termina mesmo com o SSH caindo na troca
    r = subprocess.run(["ssh", "-t", *SSH_OPTS, f"{PI_USER}@{pi}",
                        f"sudo nmcli connection modify ARENA-5G connection.autoconnect-priority {alvo[1]} && "
                        f"sudo nmcli --wait 0 connection up {alvo[0]} && echo 'troca iniciada'"])
    if r.returncode == 0:
        print(f"\n   Agora conecte ESTE PC na rede {alvo[0]}, espere ~30 s e rode: python robo.py checar")


def cmd_gravar(args):
    bins = [RAIZ / "firmware" / "bin" / "parte1.bin", RAIZ / "firmware" / "bin" / "parte2.bin"]
    if not all(b.exists() for b in bins):
        morrer("falta firmware/bin/parte1.bin e parte2.bin")
    pi = achar_pi(args)
    say("Copiando o firmware para o Pi")
    ssh(pi, "mkdir -p ~/firmware\n")
    if subprocess.run(["scp", "-q", *SSH_OPTS, *map(str, bins), f"{PI_USER}@{pi}:firmware/"]).returncode:
        morrer("falhou ao copiar")
    say("Gravando o ESP32 (a calibracao salva no ESP32 NAO e apagada)")
    r = ssh(pi, PARAR_PI + """
PORTA=$(ls /dev/serial/by-id/* 2>/dev/null | head -1); [ -n "$PORTA" ] || PORTA=$(ls /dev/ttyUSB* 2>/dev/null | head -1)
[ -n "$PORTA" ] || { echo "   ERRO: nenhum ESP32 no USB do Pi"; exit 1; }
~/yolo/.venv/bin/python -m esptool --chip esp32 --port "$PORTA" --baud 460800 write-flash 0x0 ~/firmware/parte1.bin 0xe000 ~/firmware/parte2.bin 2>&1 | grep -E "Wrote|verified|rror"
""")
    ok("gravado. Agora: python robo.py painel") if r == 0 else erro("falhou ao gravar")


def cmd_parar(args):
    pi = achar_pi(args)
    ssh(pi, PARAR_PI)
    ok("painel, seguidor e agente MQTT parados no Pi (o ESP32 para os motores sozinho em 0,25 s)")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--pi", help="IP do Raspberry Pi (padrao: acha sozinho por puc1.local)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("instalar")
    sub.add_parser("checar")
    pp = sub.add_parser("painel")
    pp.add_argument("--sem-tunel", action="store_true", help="(Mac) abre a pagina direto no IP do Pi")
    pp.add_argument("--tag", type=int, default=-1, help="ID da AprilTag a seguir (-1 = qualquer uma)")
    pc = sub.add_parser("competicao")
    pc.add_argument("--sem-servidor", action="store_true", help="treino sem o servidor do professor (sem MQTT)")
    pc.add_argument("--sem-motores", action="store_true", help="agente MQTT com motores simulados")
    pc.add_argument("--tag", type=int, default=-1, help="ID da AprilTag a seguir no modo AUTONOMO (-1 = qualquer uma)")
    pr = sub.add_parser("rede")
    pr.add_argument("rede", choices=["arena", "labiot"])
    sub.add_parser("gravar-esp")
    sub.add_parser("parar")
    for s in sub.choices.values():
        s.add_argument("--pi", help="IP do Raspberry Pi", default=argparse.SUPPRESS)
    args = p.parse_args()
    os.chdir(RAIZ)
    cmds = {"instalar": cmd_instalar, "checar": cmd_checar, "painel": cmd_painel, "competicao": cmd_competicao,
            "rede": cmd_rede, "gravar-esp": cmd_gravar, "parar": cmd_parar}
    sys.exit(cmds[args.cmd](args) or 0)


if __name__ == "__main__":
    main()
