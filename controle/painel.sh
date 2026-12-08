#!/usr/bin/env bash
# Roda no MAC. Sobe o painel de teste no Pi e abre no navegador: camera + dirigir + braco/garra + calibracao.
#
#   controle/painel.sh                 Pi em 192.168.1.70 (ou PI_IP=...)
#   controle/painel.sh 192.168.1.80
#   controle/painel.sh --parar         desliga o painel no Pi (o ESP32 vai para ESPERA)
#
# O que faz: envia os arquivos (subir_pi.sh), para quem usa a serial do ESP32 (agente MQTT e seguir_tag),
# liga a camera se estiver desligada e sobe o painel_robo.py no tmux "painel" do Pi (porta 8090).
# Ver o log no Pi: ssh puc@IP -t tmux attach -t painel   (sair sem parar: Ctrl+B, depois D)
# Sem robo, para ver a pagina no Mac: python3 controle/painel_robo.py --simulado  ->  http://localhost:8090
set -euo pipefail

RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
PI_IP="${PI_IP:-192.168.1.70}"
PI_USER="${PI_USER:-puc}"
PARAR=0
for a in "$@"; do
  case "$a" in
    --parar) PARAR=1 ;;
    -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
    *) PI_IP="$a" ;;
  esac
done
DEST="$PI_USER@$PI_IP"
say() { printf '\033[1;36m==> %s\033[0m\n' "$*"; }
die() { printf '\033[1;31m[erro] %s\033[0m\n' "$*" >&2; exit 1; }

if [ "$PARAR" = 1 ]; then
  ssh -o ConnectTimeout=6 "$DEST" "tmux kill-session -t painel 2>/dev/null; pkill -f '[p]ainel_robo.py'; true" </dev/null
  say "painel parado"
  exit 0
fi

PI_IP="$PI_IP" "$RAIZ/subir_pi.sh" "$PI_IP" || die "nao consegui enviar os arquivos para o Pi"

say "Liberando a serial do ESP32 e ligando a camera"
ssh "$DEST" 'bash -s' <<'REMOTO'
set -u
tmux kill-session -t mqtt 2>/dev/null && echo "   agente MQTT parado (usava a serial)"
pkill -f '[s]eguir_tag.py' && echo "   seguir_tag.py parado (usava a serial)"
tmux kill-session -t painel 2>/dev/null; pkill -f '[p]ainel_robo.py'; sleep 0.5
if curl -s -m 2 http://127.0.0.1:8080/status >/dev/null; then
  echo "   camera ja estava no ar (:8080)"
else
  bash ~/yolo/robotica/iniciar_servidor.sh 8080 --tag-mm 42 --tag-familias 25h9 </dev/null | tail -3
fi
PY="$HOME/yolo/.venv/bin/python"; [ -x "$PY" ] || PY=python3
ESP=$(ls /dev/serial/by-id/* /dev/ttyUSB* /dev/ttyACM* 2>/dev/null | head -1 || true)
[ -n "$ESP" ] && echo "   ESP32 no USB: $ESP" || echo "   AVISO: nenhum ESP32 no USB do Pi agora (o painel espera ele aparecer)"
tmux new-session -d -s painel "cd ~/yolo/robotica/controle && $PY painel_robo.py 2>&1 | tee -a ~/painel.log"
sleep 2
curl -s -m 2 http://127.0.0.1:8090/api/estado >/dev/null && echo "   painel no ar (:8090)" || { echo "   ERRO: painel nao subiu. Log:"; tail -20 ~/painel.log; exit 1; }
REMOTO

URL="http://$PI_IP:8090"
say "Abrindo $URL"
command -v open >/dev/null && open "$URL" || echo "Abra no navegador: $URL"
cat <<FIM

No painel: LIGAR MOTORES e dirija com WASD/setas (ou os botoes). Espaco para. O/F abre/fecha a garra.
Abas: Braco e garra (limites de cada servo), Rodas (sentido, encoders, ganhos), Todos os parametros.
Calibrou? "Salvar no ESP32" grava na flash do ESP32. Depois "Exportar valores" e mande para o repo.
Voltar para a competicao (agente MQTT): controle/painel.sh --parar  e  ground_station/iniciar_gs.sh
FIM
