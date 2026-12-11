#!/usr/bin/env bash
# Troca o Wi-Fi do Raspberry Pi do robo. Rode no MAC, com o Mac na MESMA rede em que o Pi esta agora.
#
#   ground_station/pi_rede.sh labiot     Pi volta para a LabIoT (lab: painel, testes)
#   ground_station/pi_rede.sh arena      Pi vai para a ARENA-5G (servidor do professor)
#
# Pede a senha do Pi (sudo) uma vez. Depois da troca o Mac perde o Pi: conecte o Mac na rede nova.
# A troca roda no proprio Pi (systemd-run), entao termina mesmo com o SSH caindo no meio.
# Prioridade: "arena" deixa a ARENA-5G preferida ao ligar o robo; "labiot" deixa a LabIoT preferida.
set -euo pipefail
PI="${PI_IP:-puc1.local}"
case "${1:-}" in
  labiot) CON=LabIoT; PRIO_ARENA=-1 ;;
  arena)  CON=ARENA-5G; PRIO_ARENA=10 ;;
  *) sed -n '2,10p' "$0"; exit 1 ;;
esac
echo "==> Pi ($PI): trocando para $CON (pede a senha do Pi)"
ssh -t "puc@$PI" "sudo nmcli connection modify ARENA-5G connection.autoconnect-priority $PRIO_ARENA && \
  sudo systemd-run --collect --unit=trocar-rede-\$RANDOM nmcli connection up $CON && echo 'troca iniciada'"
echo "==> Agora conecte o Mac na rede $CON e espere ~30 s. Teste: ping puc1.local"
