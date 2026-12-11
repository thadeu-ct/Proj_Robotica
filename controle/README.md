# controle — o robô vai até a AprilTag

Roda **no Pi**. Lê a tag que o `camera_server.py` já calcula (`http://127.0.0.1:8080/tags`), decide a velocidade linear e angular (v, w) e manda para o ESP32, que faz o controle PI de cada roda.

```
camera_server.py (/tags) ──► seguir_tag.py ──CMD_VEL (v, w) pela serial──► ESP32: PI por roda a 100 Hz ──► DRV8833 ──► motores NXT
```

| Arquivo | Papel |
|---|---|
| `seguir_tag.py` | Máquina de estados e controle proporcional. Por padrão roda **simulado** (só imprime). `--motores` manda direto pela serial; `--agente` manda ao agente MQTT, que é o dono da serial. |
| `config_seguir.json` | **Todos os parâmetros**: tag alvo, distância de parada, tolerâncias, ganhos, limites, rampas, serial. Edite aqui. |
| `protocolo_esp32.py` | Formato dos quadros Pi↔ESP32 (relatório §5.5). **Referência do firmware**: o ESP32 tem de seguir este arquivo. `python3 protocolo_esp32.py` roda o autoteste. |
| `painel_robo.py` + `painel_robo.html` | **Painel de teste no navegador** (Pi :8090): câmera, dirigir no teclado, braço/garra e calibração de tudo (rodas, servos, sensores). É dono da serial: não roda junto com o agente MQTT nem com o `seguir_tag.py --motores`. |
| `painel.sh` | No **Mac**: `controle/painel.sh [IP]` envia os arquivos, libera a serial, liga a câmera, sobe o painel no tmux `painel` do Pi e abre a página. `--parar` desliga. |

## Painel de teste (dirigir e calibrar pela tela)

```bash
controle/painel.sh 192.168.1.70           # no Mac: abre http://192.168.1.70:8090
python3 controle/painel_robo.py --simulado   # sem robô: ESP32 de mentira, para ver a página (http://localhost:8090)
```

- **Dirigir**: os motores ficam ligados enquanto a página estiver aberta (não há botão de ligar). Segure WASD/setas ou os botões da tela; espaço para o movimento. A página manda o comando a 10 Hz enquanto a tecla está apertada; o painel repassa como `CMD_VEL` a 20 Hz. Sem comando por 0,3 s → v = w = 0; página fechada ou sem rede por 1,5 s → motores desligados até ela voltar. O ESP32 ainda tem o watchdog dele (250 ms).
- **DESLIGAR** (botão vermelho redondo, segurar 3 s): para os motores e roda `sudo -n /usr/sbin/poweroff` no Pi. A permissão sem senha (só `poweroff`, `reboot` e `nmcli`, em `/etc/sudoers.d/robo`) é instalada pelo `python robo.py instalar`. Com `--simulado`, não desliga nada.
- **Braço e garra**: cada servo com slider, ±1/±10, ligar/soltar, repouso e **marcar mín/máx/repouso** (e aberta/fechada na garra).
- **Rodas**: teste de cada motor, sentido, qual é a esquerda, calibração automática dos encoders, contagens por volta, ganhos, zona morta e malha aberta/PI.
- **Todos os parâmetros**: tabela gerada pelo próprio firmware (`params_info`), com faixa, padrão e explicação. "Salvar no ESP32" grava na flash; "Exportar valores" gera a lista para virar o padrão em `firmware/esp32_locomocao/parametros.h`.
- **Seguir AprilTag**: no Pi, `seguir_tag.py --agente --tag -1` manda (v, w) por UDP 127.0.0.1:8095 ao painel (o mesmo formato do agente MQTT). O painel mostra o estado do seguidor e a tag; o botão **SEGUIR APRILTAG** liga os motores e passa a usar esse (v, w). Tecla ou botão de direção apertado tem prioridade; seguidor calado por 0,35 s → v = w = 0; PARAR desliga. Testado no simulador (10/12) e com a tag real (o seguidor viu a ID 4 a 96 cm e pediu giro para a esquerda).
- **Vídeo com YOLO**: com o `visao/pc/detector_pc.py --url http://127.0.0.1:8080/stream --pi IP --saida-mjpeg 8091 --sem-janela` rodando no Mac, o botão **Câmera com YOLO + tags** mostra o vídeo anotado (precisa abrir a página pelo Mac).
- **Terminal**: qualquer comando de texto do firmware (`ajuda` lista; tabela em `firmware/README.md`).

## Uso (no Pi)

```bash
cd ~/yolo/robotica/controle
python3 seguir_tag.py                    # simulado: mostra estado, v, w e a tag
python3 seguir_tag.py --tag 3 --parar-a 25   # muda alvo/distância só nesta execução (--tag -1 = qualquer tag)
python3 seguir_tag.py --agente           # via agente MQTT (mqtt/robo_agente.py): ele decide o modo e o homem-morto
python3 seguir_tag.py --motores          # direto na serial, SEM o agente (bancada)
```

O `camera_server.py` precisa estar rodando (`visao/pc/iniciar.sh` ou `ground_station/iniciar_gs.sh` sobem ele). Usa o `python3` do sistema, que já tem o `pyserial`. Para enviar ao Pi: `scp controle/*.py controle/config_seguir.json puc@<IP>:yolo/robotica/controle/`.

## Comportamento

| Estado | Quando | O que faz |
|---|---|---|
| APROXIMANDO | tag alvo vista e \|ângulo\| ≤ 15° | `v = ganho_v × (dist − parar_a_cm)`, entre `v_min` e `v_max`, menor quanto mais torto; `w = −ganho_w × ângulo` |
| ALINHANDO | \|ângulo\| > 15° | gira no lugar (`v = 0`) |
| CHEGOU | dist a ±`tolerancia_cm` do alvo e \|ângulo\| ≤ `tolerancia_graus` | para; só sai se o erro passar do dobro da tolerância (histerese) |
| PERDIDA | tag sumiu há mais de 0,5 s | para |
| PROCURANDO | tag sumiu há mais de 2 s (ou nunca apareceu) | **busca** (abaixo) |

### Busca: o que fazer quando não acha tag nenhuma

Só roda enquanto o seguidor está **no comando**: botão SEGUIR APRILTAG no painel, ou modo AUTÔNOMO no agente MQTT. Fora disso, ela recomeça do zero na próxima vez. Parâmetros `busca_*` no `config_seguir.json`.

1. **OLHANDO:** parado por `busca_olhar_s` (0,8 s). Com o robô girando, a AprilTag sai borrada e não é detectada.
2. **GIRANDO:** gira no lugar `busca_passo_graus` (30°) a `busca_w_rad_s` e volta a OLHANDO. O primeiro giro vai para o lado em que a tag foi vista por último.
3. Deu a **volta inteira** (360°) sem achar → **AVANCANDO:** anda `busca_avancar_cm` (40 cm) reto a `busca_v_m_s` e recomeça a volta.
4. Depois de `busca_ciclos_max` (3) voltas e avanços sem achar → **DESISTIU**: para e fica parado (0 = nunca desiste). Não há sensor de obstáculo na busca: o ToF não é usado por enquanto.

- O ângulo girado vem do **giroscópio** do ESP32 (MPU-6050). O dono da serial devolve o rumo ao seguidor (veja "Saídas"). Sem giroscópio, o ângulo é estimado pelo tempo (`w × t`), e a linha do log mostra `(tempo)` em vez de `(giroscopio)`.
- O robô ainda gira um pouco depois que o comando zera. A busca mede esse giro extra em cada parada e passa a parar antes (`busca_folga_graus` é só o valor inicial).
- A busca usa uma rampa própria, mais curta (`busca_rampa_w_rad_s2`). Com a rampa do seguidor, cada passo de 30° viraria ~60°.
- Na hora em que uma tag aparece, a busca acaba e o seguidor passa a ALINHANDO/APROXIMANDO.
- **Andar reto** (no AVANCANDO e em qualquer comando com `w = 0`) é feito pelo **ESP32**, com o giroscópio (`rumo_malha`, no `firmware/README.md`).

- Convenção: `v > 0` = frente; `w > 0` = gira para a **esquerda**. No `/tags`, ângulo > 0 = tag à **direita**, por isso `w` sai negativo.
- Tudo passa por uma rampa (`rampa_v_m_s2`, `rampa_w_rad_s2`) para não dar tranco.
- Tag de um quadro com mais de 0,5 s é ignorada: se o `camera_server` travar, o robô para.
- Ao sair (Ctrl+C ou erro), manda `v = w = 0` (com `--motores`, também o modo ESPERA; com `--agente`, o estado `PARADO`). O ESP32 também precisa parar sozinho se passar 250 ms sem quadro (watchdog do relatório).

## Saídas: quem fala com o ESP32

Só **um** processo pode abrir a serial do ESP32:
- **Com o agente MQTT** (competição) **ou o painel** (lab): `seguir_tag.py --agente` manda, a 20 Hz, um datagrama UDP para `127.0.0.1:8095`: `{"v": m/s, "w": rad/s, "estado": "APROXIMANDO", "busca": "GIRANDO" ou null, "seq": n, "ts": epoch, "tag": {"id", "dist_cm", "angulo_deg"} ou null}`. Quem recebe responde no mesmo socket, a 20 Hz: `{"ativo": o seguidor está no comando, "rumo_graus": giroscópio do ESP32 ou null, "v_m_s": velocidade medida ou null, "mpu": MPU-6050 presente}`. É isso que a busca usa. O agente (`mqtt/robo_agente.py`, feito pela ground station) é o dono da serial. Ele só repassa ao ESP32 em modo AUTÔNOMO e aplica o homem-morto do contrato: para se o `seguir_tag` ficar mais de 0,5 s calado **ou se o broker cair**. Ao sair, o `seguir_tag` manda 3 vezes o estado `PARADO`.
- **Sem o agente** (bancada): `--motores` abre a serial (`serial`/`baud` do `config_seguir.json`) e manda `CMD_VEL` a 20 Hz e `MODE` AUTÔNOMO a cada 1 s (se o ESP32 reiniciar ou o watchdog dele disparar, ele volta a andar sozinho). Firmware do outro lado: `firmware/esp32_locomocao/`.

## Protocolo (resumo de `protocolo_esp32.py`)

`0xAA 0x55 | tipo | seq | len | carga | CRC-16/CCITT-FALSE (LE, sobre tipo..carga)`. `CMD_VEL` = 0x01 com `v` int16 em mm/s e `w` int16 em mrad/s; `MODE` = 0x03 (0 ESPERA, 1 AUTÔNOMO, 2 MANUAL); `HEARTBEAT` = 0x04; `TELEMETRIA` = 0x81 com 20 bytes (`<iihhHBBhH`: encoders esq/dir, velocidades medidas em mm/s, bateria em mV, modo efetivo, bits de falha, rumo em centésimos de grau, ToF em mm), lida por `decodificar_telemetria()`. Comandos a 20 Hz.

## Validação (11/11/2026)

- Autoteste do protocolo: CRC (vetor `123456789` → 0x29B1), quadro partido ao meio, lixo antes do quadro e CRC errado descartado.
- Simulação de cinemática: tag a 80 cm e 25° → alinha, aproxima e para a 21,9 cm em 7 s; ignora outra tag quando há alvo definido; para quando a tag some ou quando o quadro é velho.
- No Pi real, simulado, com a tag ID 0 a 53,4 cm e +4,4°: `v = +0,106 m/s`, `w = −0,13 rad/s` (frente, virando para a direita), conforme a conta.
- No Pi real, `--agente`: 104 datagramas em 5 s (20 Hz) com a tag real, terminando em `PARADO` com v = w = 0. Uma mensagem que falha no terminal (ssh fechado) não derruba o controle.
- **Ainda não testado com motores**: o firmware do ESP32 existe (`firmware/`) e foi testado no computador; falta o primeiro teste no robô suspenso.
