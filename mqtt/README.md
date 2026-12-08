# mqtt — agente do robô

`robo_agente.py` roda **no Pi** e cumpre o contrato da competição (§3, em `docs/contrato_interface.md`): publica `status` (com Last Will), `state`, `mode` e `battery`, assina `rover/<id>/cmd/#`, faz o homem‑morto e é o **dono da serial do ESP32**. Visão geral em [`docs/ground_station.md`](../docs/ground_station.md).

O `ground_station/iniciar_gs.sh` instala e liga o agente no Pi (tmux `mqtt`), usando o `ground_station/config_local.json`.

```
python3 robo_agente.py                 # motores simulados (só imprime)
python3 robo_agente.py --motores       # manda para o ESP32 (serial/baud de controle/config_seguir.json; porta inexistente = procura sozinho)
```

| Arquivo | O que é |
|---|---|
| `robo_agente.py` | o agente |
| `config_robo.json` | parâmetros: v_max/w_max do MANUAL, homem‑morto (0,35 s), porta UDP do autônomo, bateria e mapeamento de estados |
| `config_local.json` | servidor, id e senha (fora do git; no Pi vem do `ground_station/config_local.json`) |
| `testar_agente.py` | autoteste estilo homologação: `python testar_agente.py --servidor 127.0.0.1 --id rover03 --senha X`. **Desligue antes o agente do Pi e o `gs_mqtt.py`** (mesmo client_id) |

Quem manda a velocidade: no **MANUAL**, o `cmd/vel` da GS; no **AUTONOMO**, o `controle/seguir_tag.py --agente` por UDP em `127.0.0.1:8095` (`{"v", "w", "estado"}`), traduzindo o estado para o contrato pelo `config_robo.json`.

Garra e braço: `cmd/gripper` (open/close) vira o comando de texto `garra abrir/fechar` e `cmd/arm` (`joints` em graus dos servos S1, S2, S3) vira `braco G1 G2 G3`; o ESP32 limita cada servo à faixa calibrada.

Com o ESP32: o agente manda o MODE na hora em que muda e a cada 1 s (o ESP32 começa em ESPERA e cai para ESPERA no watchdog), e ESPERA quando fica sem broker ou sem a GS. Bateria de 0 mV conta como "sem leitura".
