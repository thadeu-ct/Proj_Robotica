#!/usr/bin/env bash
# Roda no MAC, ja conectado na rede da arena (a do servidor do professor). Um comando para a prova:
# acha o Pi, desliga o painel de teste (ele segura a serial do ESP32), confere o servidor e liga a ground
# station inteira com o robo de verdade (video WHIP + telemetria MQTT + YOLO + dashboard).
#
#   ground_station/arena.sh              liga tudo (MOTORES=1)
#   ground_station/arena.sh --checar     so confere Pi e servidor e diz o que esta errado
#   PI_IP=192.168.0.23 ground_station/arena.sh   se o Pi nao for achado pelo nome (puc1.local)
#
# Servidor, id e senha: ground_station/config_local.json ("servidor" = IP que o professor passar).
# ATENCAO: o Pi do robo e um Raspberry Pi 3 Model B: Wi-Fi SO 2,4 GHz. Ele nao entra em rede so 5 GHz.
# Parar: ground_station/parar_gs.sh
set -uo pipefail
GS="$(cd "$(dirname "$0")" && pwd)"
PI_USER="${PI_USER:-puc}"
CHECAR=0; [ "${1:-}" = "--checar" ] && CHECAR=1
say()  { printf '\033[1;36m==> %s\033[0m\n' "$*"; }
ok()   { printf '   \033[1;32mOK\033[0m   %s\n' "$*"; }
erro() { printf '   \033[1;31mERRO\033[0m %s\n' "$*"; FALHOU=1; }
FALHOU=0

SERVIDOR=$(python3 -c "import json;print(json.load(open('$GS/config_local.json'))['servidor'])" 2>/dev/null) \
  || { echo "falta ground_station/config_local.json com servidor/id/senha"; exit 1; }
ROVER=$(python3 -c "import json;print(json.load(open('$GS/config_local.json'))['id'])")

say "Rede deste Mac"
WIFI=$(ipconfig getsummary en0 2>/dev/null | awk -F' : ' '/ SSID/{print $2; exit}')
MEU_IP=$(ipconfig getifaddr en0 2>/dev/null || true)
echo "   Wi-Fi: ${WIFI:-?}   IP: ${MEU_IP:-sem IP no Wi-Fi}"

say "Servidor do professor ($SERVIDOR, equipe $ROVER)"
nc -z -G 3 "$SERVIDOR" 1883 2>/dev/null && ok "MQTT (porta 1883) responde" \
  || erro "MQTT $SERVIDOR:1883 nao responde. Mac na rede da arena? Servidor ligado? IP certo no config_local.json?"
nc -z -G 3 "$SERVIDOR" 8889 2>/dev/null && ok "video WHIP (porta 8889) responde" \
  || erro "video WHIP $SERVIDOR:8889 nao responde (mesmas causas)"

say "Raspberry Pi do robo"
if [ -z "${PI_IP:-}" ]; then
  PI_IP=$(ping -c1 -t3 puc1.local 2>/dev/null | sed -n 's/^PING [^(]*(\([0-9.]*\)).*/\1/p')
fi
if [ -n "${PI_IP:-}" ] && ssh -o ConnectTimeout=5 -o BatchMode=yes "$PI_USER@$PI_IP" true </dev/null 2>/dev/null; then
  ok "Pi em $PI_IP"
  REDE_PI=$(ssh "$PI_USER@$PI_IP" "nmcli -t -f ACTIVE,SSID dev wifi 2>/dev/null | sed -n 's/^yes://p' | head -1" </dev/null)
  echo "   Wi-Fi do Pi: ${REDE_PI:-?}"
  ssh "$PI_USER@$PI_IP" "nc -z -w 3 $SERVIDOR 1883" </dev/null 2>/dev/null && ok "Pi alcanca o MQTT do servidor" \
    || erro "o Pi NAO alcanca $SERVIDOR:1883: a telemetria (agente MQTT) nao vai subir"
  ls_esp=$(ssh "$PI_USER@$PI_IP" "ls /dev/serial/by-id/ 2>/dev/null | head -1" </dev/null)
  [ -n "$ls_esp" ] && ok "ESP32 no USB do Pi" || erro "ESP32 nao aparece no USB do Pi"
else
  erro "Pi nao encontrado nesta rede (puc1.local nao responde${PI_IP:+, nem $PI_IP})."
  echo "        O Pi 3B so tem Wi-Fi 2,4 GHz e so conhece a rede LabIoT. Ele precisa de uma rede 2,4 GHz"
  echo "        que o servidor alcance (salva no Pi), ou de cabo de rede. Sem o Pi nao ha video nem telemetria."
fi

if [ "$FALHOU" = 1 ]; then
  echo; echo "Algo acima esta com ERRO. Corrija e rode de novo (ou --checar para so conferir)."
  exit 1
fi
[ "$CHECAR" = 1 ] && { echo; echo "Tudo certo. Rode sem --checar para ligar."; exit 0; }

say "Desligando o painel de teste e o seguidor (seguram a serial do ESP32)"
ssh "$PI_USER@$PI_IP" "tmux kill-session -t painel 2>/dev/null; tmux kill-session -t seguir 2>/dev/null; pkill -f '[p]ainel_robo.py'; pkill -f '[s]eguir_tag.py'; true" </dev/null
pkill -f "ssh -N -o ExitOnForwardFailure" 2>/dev/null; pkill -f '[d]etector_pc.py' 2>/dev/null
say "Ligando a ground station (video + telemetria + YOLO + dashboard), robo de verdade"
PI_IP="$PI_IP" MOTORES=1 exec "$GS/iniciar_gs.sh"
