# AGENTS.md: mapa do projeto para IAs (e pessoas com pressa)

Rover de resgate da disciplina de Robótica (ENG4461, PUC-Rio). Este arquivo é o **ponto de partida para qualquer IA** que abrir o repositório (Claude Code lê pelo `CLAUDE.md`; Codex, Cursor e Copilot leem este arquivo). Ele diz: o que é o robô, o que roda onde, como tudo se conecta, como ligar, onde mexer, o que já foi validado e o que já deu errado. Os detalhes de cada parte estão no README da pasta.

**Para humanos que só querem usar o robô:** [`COMO_USAR.md`](COMO_USAR.md) e [`PASSO_A_PASSO_PROVA.md`](PASSO_A_PASSO_PROVA.md).

---

## 1. Regras para quem for mexer (IA ou pessoa)

- **Tudo em português** (código, comentários, commits, docs). Nos `.py`, os comentários vão **sem acento** (terminal do Pi).
- **O computador da equipe pode ser Windows.** Tudo o que roda no PC passa pelo `robo.py` (só biblioteca padrão + `ssh`/`scp` do sistema). Não crie dependência de bash, `tmux`, `curl` ou `ipconfig` no lado do PC. No Pi (Linux), bash é normal.
- Script mandado ao Pi por `ssh ... bash -s` vai **em bytes**, nunca em modo texto: no Windows, o modo texto troca `\n` por `\r\n` e o bash do Pi quebra (`robo.py: ssh()`).
- **O repositório é público.** Nunca commite senhas (`ground_station/config_local.json` está no `.gitignore`). O modelo do YOLO em uso (`visao/pi/models/nano_LR.pt`, 5 MB) está no git desde 11/12, por decisão da equipe; outros pesos e exportações (`visao/pi/models/*`, `*.pt`, `*.onnx`) continuam fora.
- Os arquivos do Pi em `~/yolo/robotica` são **cópias**: edite no repo. O `robo.py painel/competicao` (ou `subir_pi.sh`) reenvia a versão do git.
- Commits sem `Co-Authored-By`; `git add` arquivo por arquivo; `git pull --ff-only` antes do push.
- Valide antes de documentar. Sem robô, use os testes e simuladores da seção 9.

---

## 2. O robô (hardware)

```
LiPo 3S 1800 mAh ─► BMS ─► INA219 ─► chave GERAL ─┬─► XL4015 5 V ─► Raspberry Pi 3B + ESP32 (USB do Pi)
                                                   └─► chave LÓGICA ─┬─► XL4015 9 V   ─► DRV8833 ─► 2 motores LEGO NXT (com encoder)
                                                                     └─► XL4015 7,2 V ─► servos MG996R (pelo PCA9685)
```

| Peça | Detalhe | Onde no código |
|---|---|---|
| **Raspberry Pi 3 Model B** (hostname `puc1`, usuário `puc`, Debian 13) | **Wi-Fi só 2,4 GHz.** Câmera USB, AprilTag, vídeo, painel, agente MQTT, seguidor de tag. Python + OpenCV em `~/yolo/.venv` | `visao/pi/`, `controle/`, `mqtt/` |
| **ESP32 DevKit** (USB no Pi, `/dev/ttyUSB0`, 460800 baud) | rodas, encoders, servos, sensores I2C, watchdog | `firmware/esp32_locomocao/` |
| **DRV8833** | IN1/IN2 = GPIO 12/13 (motor A = roda **direita**), IN3/IN4 = GPIO 18/19 (motor B = roda **esquerda**), EEP/nSLEEP = GPIO 14 | `config.h` |
| **Encoders NXT** | A: GPIO 34/35, B: GPIO 36/39 (só entrada, sem pull-up), alimentados por GPIO 32 (HIGH) e 33 (LOW); ~720 contagens/volta (x4) | `config.h` |
| **PCA9685** (I2C **0x60**, jumper A5) | 4 servos nos canais **1, 2, 14, 15** (servo 3 = canal 14 = **garra**). Os servos 1-3 também saem nos GPIO 25/26/27 | parâmetros `sN_canal`, `garra_servo` |
| **INA219** (0x40) | corrente da bateria (shunt 0,1 Ω) | `sensores.h` |
| **MPU-6050** (0x68) | rumo (giroscópio Z integrado, calibrado no boot) | `sensores.h` |
| **ToF VL53L1X** (0x29) | distância frontal. É **L1X** (ID 0xEACC), não o L0X do diagrama; o firmware aceita os dois | `sensores.h` |
| Webcam USB (`/dev/video0`) | só YUYV 640x480; o Pi 3 faz ~11 fps com a AprilTag | `visao/pi/camera_server.py` |
| Roda | 19,5 cm por volta (raio 0,03104 m); bitola 0,12 m (estimada) | parâmetros `raio`, `bitola` |
| **Mecânica** | estrutura, braço (nomes das peças do EEZYbotARM MK2 no CAD) e torre da câmera **impressos em PLA**; CAD no Onshape (*Prototipo_Robo*) | `mecanica/README.md` |

Mecânica (peças, montagem, volumes, link do Onshape e diferenças entre o CAD e o robô real): `mecanica/README.md`.

I2C: SDA GPIO 21, SCL GPIO 22, 400 kHz. Padrão de pinos: `eletronica/Programação/DRV8833.ino` e `PCA9685.ino` (o relatório antigo e o `pinout.md` divergem; vale o código da eletrônica).

---

## 3. O que roda onde e como se conecta

```
                       ┌──────────────────────── Raspberry Pi 3B ────────────────────────┐
webcam ─► camera_server.py :8080 ─┬─ AprilTag ─► /tags ─► seguir_tag.py ──UDP :8095──┐    │
                                  ├─ MJPEG /stream (lab)                              ▼    │
                                  └─ H.264 ─UDP─► PC :5000            painel_robo.py :8090 (LAB)  ou
                                                                      robo_agente.py (PROVA, MQTT)
                                                                              │ USB serial 460800, protocolo binario
                       └──────────────────────────────────────────────────────┼──────────┘
                                                                              ▼
                                                     ESP32: rodas + servos + sensores (firmware/esp32_locomocao)

PC da equipe (Windows/Mac), tudo pelo robo.py:
  LAB:   navegador ─► Pi :8090 (painel)      + detector_pc.py (YOLO) :8091 lendo o MJPEG do Pi
  PROVA: gs_video.py :5000 ─► WHIP no servidor do professor (e cópias :5001 YOLO, :5002 vídeo cru)
         detector_pc.py :8091 · dashboard/servidor.py :8000 · gs_mqtt.py :8001 (controle do operador, MQTT)
         robo_agente.py no Pi ◄─MQTT─► broker do professor ◄─MQTT─► gs_mqtt.py
```

Dois modos, e **só um por vez**, porque os dois querem a serial do ESP32:
- **Lab / teste:** `python robo.py painel`. O `painel_robo.py` é dono da serial. Página com câmera, direção (motores ligados enquanto a página estiver aberta), braço, SEGUIR APRILTAG, todos os dados e o botão DESLIGAR (segurar 3 s: para tudo e desliga o Pi).
- **Prova:** `python robo.py competicao`. O `robo_agente.py` (MQTT) é dono da serial. O vídeo vai por WHIP para o servidor, e o operador usa `localhost:8001` (WASD, M/N manual/autônomo, O/F garra).

**Seguidor de AprilTag** (`controle/seguir_tag.py --agente`): lê `:8080/tags` e manda `(v, w, estado, tag)` por UDP 127.0.0.1:8095. Quem escuta é o painel (botão SEGUIR) ou o agente MQTT (modo AUTONOMO), e responde no mesmo socket com o rumo do giroscópio e se o seguidor está no comando. Com a tag, ele gira até alinhar e anda até `parar_a_cm` (20 cm). **Sem tag, ele busca:** gira de 30 em 30° (pelo giroscópio), parando para a câmera olhar; depois da volta inteira, anda 40 cm reto e recomeça; desiste depois de 3 ciclos. A busca não usa o ToF. Os parâmetros ficam em `controle/config_seguir.json` (`busca_*`); `--tag -1` = qualquer tag. Detalhes: `controle/README.md`.

---

## 4. Portas e protocolos

| Onde | Porta | Processo | Conteúdo |
|---|---|---|---|
| Pi | 8080 | `camera_server.py` | `/stream` (MJPEG), `/frame.jpg`, `/status`, `/tags` (`?depois=N` long-poll), `/tags/ligar?on=0\|1`, `/calibrar?ref=CM`, `/zerar` |
| Pi | 8090 | `controle/painel_robo.py` | página + `/api/estado`, `/api/vel`, `/api/auto`, `/api/parar`, `/api/desligar`, `/api/cmd` (texto ao ESP32), `/api/params` |
| Pi | UDP 8095 | painel ou `robo_agente.py` | (v, w, estado) do `seguir_tag.py --agente`; a resposta (rumo, v medida, ativo) volta pelo mesmo socket |
| PC | UDP 5000 | `ground_station/gs_video.py` | H.264 do Pi; relay WHIP para o servidor + cópias 5001/5002 |
| PC | 8000 | `dashboard/servidor.py` | tela da equipe (vídeo, câmera da arena por WHEP, tempo, pontos) |
| PC | 8001 | `ground_station/gs_mqtt.py` | controle do operador (`controle.html`) + heartbeat + detecções |
| PC | 8091 | `visao/pc/detector_pc.py` | vídeo anotado pelo YOLO, `/deteccoes` |
| PC | 8092 | `ground_station/ver_video.py` | vídeo cru, de reserva |
| Servidor | 1883 / 8889 | broker MQTT / MediaMTX (WHIP, WHEP) | contrato em `docs/contrato_interface.md` |

**Protocolo Pi ↔ ESP32** (referência: `controle/protocolo_esp32.py`; espelho em `firmware/esp32_locomocao/protocolo.h`; mude os dois e rode `firmware/teste_host/rodar_testes.sh`):
- Quadro: `0xAA 0x55 | tipo | seq | len | carga | CRC-16/CCITT-FALSE`.
- Pi → ESP32: `CMD_VEL` 0x01 (v mm/s, w mrad/s), `MODE` 0x03 (0 ESPERA, 1 AUTONOMO, 2 MANUAL), `HEARTBEAT` 0x04 e `TEXTO` 0x10 (comando de texto).
- ESP32 → Pi: `TELEMETRIA` 0x81 (50 Hz: encoders, velocidades, bateria, modo, falhas, rumo, ToF), `STATUS` 0x82 (5 Hz: 4 servos, corrente, PWM, I2C, flags) e `RESPOSTA` 0x90 (texto em pedaços de 64; o pedaço de 64 significa "continua").
- Sem quadro por 250 ms, o ESP32 vai para ESPERA. Quem comanda reenvia o MODE a cada 1 s.

**MQTT da competição** (`docs/contrato_interface.md` §3): o robô publica `rover/<id>/status|state|mode|battery`, assina `rover/<id>/cmd/#` (vel, stop, mode, arm, gripper) e tem homem-morto (0,35 s no manual). `cmd/gripper` vira o texto `garra abrir/fechar`, e `cmd/arm` vira `braco G1 G2 G3 G4`.

---

## 5. Firmware do ESP32 (`firmware/`)

- **Um firmware só** (`esp32_locomocao/`):
  - rodas em **malha aberta por padrão** (funciona sem encoder) ou PI por roda a 100 Hz;
  - 4 servos com limites e velocidade;
  - INA219, MPU-6050 e ToF, todos opcionais e redetectados a cada 2 s;
  - **manter o rumo** pelo giroscópio (`rumo_malha = 1`, padrão): com `w = 0` o robô anda reto mesmo com um motor mais fraco (PI no erro de rumo); em curva, o giro acompanha o `w` pedido. Se o erro ficar travado no limite (sinal do MPU invertido, roda presa), a correção desliga sozinha até o robô parar e avisa no terminal;
  - watchdog;
  - comandos de texto.
- **Fixo** (pinos, endereços): `config.h`. **Calibrável** (64 parâmetros, com faixa e explicação): `parametros.h`. Muda com o robô ligado (`p nome valor`, ou pela página) e `salvar` grava na NVS do ESP32.
- **Calibração em uso** (10/12, salva no ESP32 e igual ao padrão do `parametros.h`): `motor_esq=1` (B é a esquerda), `inv_a=0`, `inv_b=1`, `inv_enc_a=1`, `inv_enc_b=1`, `troca_enc=0`, `malha=0`, `duty_max=0.8`, servos 45–135° com repouso em 90°, `garra_servo=3`. **Inverter um motor também inverte o encoder dele** (de propósito, para manter a realimentação negativa).
- **Comandos de texto** (terminal do painel ou Monitor Serial a 460800):
  - estado: `info`, `scan`, `tel`;
  - parâmetros: `params`, `p NOME VALOR`, `salvar`, `padrao`;
  - servos: `servo N GRAUS|off`, `servos on|off`, `repouso`, `garra abrir|fechar`, `braco G1..G4`, `marcar N min|max|rep|aberta|fechada`;
  - rodas: `motor a|b PWM SEG` (teste, até 5 s), `calib_enc`, `calib_imu` (robô **no chão**: gira para a esquerda e acerta o `imu_inv`), `zerar`, `parar`;
  - diagnóstico: `i2c END REG N`, `i2c16 ...`, `pca` (lê do PCA9685 o pulso real de cada canal).
- **Gravar**: o firmware pronto está em `firmware/bin/` (`parte1.bin` em 0x0, `parte2.bin` em 0xE000). A NVS (0x9000–0xDFFF) é pulada, então **gravar não apaga a calibração**. Comando: `python robo.py gravar-esp`, pelo Pi, sem instalar nada no PC. Recompilar: `firmware/bin/LEIA.md` (arduino-cli + core esp32 3.3.12).
- Detalhes: `firmware/README.md`.

---

## 6. Como ligar (`robo.py`, Windows/Mac/Linux)

| Comando | O que faz por dentro |
|---|---|
| `python robo.py instalar` | cria `.venv` com `requirements.txt` e o `config_local.json` (servidor, id, senha); instala a chave SSH no Pi e o `/etc/sudoers.d/robo`, que libera `poweroff`, `reboot` e `nmcli` sem senha |
| `python robo.py checar [--pi IP]` | testa as portas do servidor, acha o Pi (`puc1.local` → 192.168.1.70), confere o ESP32 no USB e se o Pi alcança o servidor; mostra o que está rodando |
| `python robo.py painel` | envia os arquivos ao Pi, para o agente e o seguidor, liga a câmera, o painel e o `seguir_tag --agente` (tmux `cam`, `painel`, `seguir`), sobe o YOLO local e abre o navegador. No Mac, a página vem por túnel SSH (`localhost`), por causa da permissão de Rede Local do macOS |
| `python robo.py competicao [--pi IP] [--sem-servidor] [--sem-motores] [--tag N]` | equivale ao `ground_station/iniciar_gs.sh`: dashboard, relay WHIP, vídeo cru, câmera do Pi em H.264 para o PC, agente MQTT (`--motores`) e seguidor no Pi, `gs_mqtt` e YOLO. Depois confere nos logs se o vídeo e a telemetria chegaram ("TUDO CERTO"). Ctrl+C para |
| `python robo.py rede arena\|labiot` | `nmcli --wait 0 connection up ...` no Pi (termina mesmo com o SSH caindo) e ajusta a prioridade da ARENA-5G |
| `python robo.py gravar-esp` | copia `firmware/bin` para o Pi e grava com o esptool do Pi |
| `python robo.py parar` | mata o painel, o seguidor e o agente no Pi (o ESP32 para em 0,25 s pelo watchdog) |

Os logs dos processos do PC ficam em `logs/`. Os scripts antigos de Mac/Linux continuam funcionando: `subir_pi.sh`, `controle/painel.sh`, `ground_station/iniciar_gs.sh`/`arena.sh`/`pi_rede.sh`/`parar_gs.sh`, `firmware/gravar_esp32.sh`, `visao/pc/iniciar.sh`.

**Rede:**
- **Lab:** **LabIoT** (Pi em 192.168.1.70).
- **Prova:** **ARENA-5G**, rede aberta e de 2,4 GHz apesar do nome. Servidor `192.168.1.154`, equipe `rover02`, senha no `config_local.json`.
- As duas redes estão salvas no Pi. Pela ARENA-5G não há internet.

---

## 7. Onde mexer

| Quero mudar... | Arquivo |
|---|---|
| sentido dos motores, roda, ganhos, limites dos servos, garra, bateria | com o robô ligado, na página (abas Rodas/Braço/Parâmetros) + **Salvar**. Padrão para ESP32 novo: `firmware/esp32_locomocao/parametros.h` |
| pinos, endereços I2C | `firmware/esp32_locomocao/config.h` (depois recompilar e atualizar `firmware/bin/`) |
| página de teste (layout, botões) | `controle/painel_robo.html`; servidor e simulador em `controle/painel_robo.py` |
| comportamento do seguidor de tag (alvo, distância, ganhos) | `controle/config_seguir.json` (lógica em `controle/seguir_tag.py`) |
| formato dos quadros Pi↔ESP32 | `controle/protocolo_esp32.py` **e** `firmware/esp32_locomocao/protocolo.h` |
| MQTT do robô (homem-morto, estados, bateria) | `mqtt/robo_agente.py`, `mqtt/config_robo.json` |
| ground station, dashboard, controle do operador, presets do braço | `ground_station/` (`config_gs.json` → `braco.presets`), `dashboard/`; ver `docs/ground_station.md` |
| nomes dos artefatos (YOLO → contrato) | `visao/pc/classes_contrato.json` |
| detecção e pose da AprilTag | `visao/pi/apriltag_pi.py` (tag do lab: 25h9, 42 mm: `--tag-mm 42 --tag-familias 25h9`) |
| vídeo H.264 (contrato §4.1) | `H264Sender` em `visao/pi/camera_server.py` |
| o que o PC da equipe faz | `robo.py` (lembre: tem de funcionar no Windows) |
| peças impressas, braço, suporte da câmera | modelo no Onshape (link em `mecanica/README.md`); documente a mudança no README da pasta |

Pastas antigas, só de referência: `arduino/` (PID e cinemática de aula), `servo_web/` (servo por navegador, Arduino Uno), os `.py` soltos e as fotos na raiz de `visao/`, e `eletronica/Programação/*.ino` (testes unitários da eletrônica).

---

## 8. Estado (11/12/2026)

**Validado no robô real:**
- I2C: os 4 dispositivos respondem; ToF VL53L1X lendo (7,6 cm medido).
- Rodas: as duas giram (~770 contagens/s a PWM 0,4) e os dois encoders contam.
- Painel: dirigir pela página (0,11 m/s a 40%).
- Servos: os 4 receberam o comando de ±10° sem erro no PCA.
- AprilTag e YOLO: ~10–11 fps.
- Seguidor: lendo a tag real.
- Calibração: salva na NVS e mantida ao regravar.

**Validado antes (novembro):**
- vídeo H.264 conforme o §4.1;
- WHIP, MQTT e WHEP no servidor real do professor (18/11);
- homem-morto do agente (367 ms).

**Testado só no computador ou simulador:**
- **manter o rumo pelo giroscópio** (firmware de 11/12, ainda não gravado nem compilado; antes de usar, rodar `calib_imu` com o robô no chão e `salvar`);
- **busca de tag** (giros de 30°, avanço, desistência) com o painel simulado e com o agente sem broker;
- `robo.py painel`/`competicao` de ponta a ponta;
- o botão DESLIGAR (poweroff) no Pi real;
- SEGUIR APRILTAG movendo o robô;
- o comando `pca`;
- qualquer coisa no **Windows**.

**Problemas em aberto:**
- **Servos 2 e 4 "não respondiam direito"** no painel, na mesma hora em que o Pi reiniciou sozinho. Suspeitas: pico de corrente ou alimentação, primeiro comando brusco, servo de 360°, fio. Diagnóstico com `pca` no terminal (roteiro na conversa de 11/12 e em `firmware/README.md`).
- **INA219**: a corrente está certa, mas a tensão do barramento dá 0 V. Ele parece estar no fio negativo ou sem GND comum. Para medir a bateria, precisa estar no positivo.
- **O Pi reiniciou sozinho** algumas vezes: provável queda no 5 V com motores ou servos.
- **A fiação muda entre os dias:** encoders cruzados em 09/12, certos em 10/12; sentido dos motores invertido mais de uma vez. Depois de mexer em fio, rode a aba Rodas: teste A+/B+, inverter, `calib_enc`, Salvar.
- O ESP32 do lab precisa ser regravado com o firmware atual (`gravar-esp`), porque a versão com `pca` ainda não foi gravada.

---

## 9. Testar sem o robô

```
python3 controle/protocolo_esp32.py               # autoteste do protocolo (Python)
bash firmware/teste_host/rodar_testes.sh          # protocolo C++<->Python, PI contra o modelo do motor, tabela de parametros
python3 controle/painel_robo.py --simulado        # painel com um ESP32 falso: http://localhost:8090
python3 robo.py checar                            # diz o que falta (sem mudar nada)
SEM_PI=1 ground_station/iniciar_gs.sh --sem-servidor   # GS sem robo (Mac), com ground_station/robo_simulado.py
```

---

## 10. Armadilhas já encontradas (não repetir)

- **Pi 3B só tem Wi-Fi 2,4 GHz.** A "ARENA-5G" funciona porque, apesar do nome, é 2,4 GHz (canal 6).
- **O `sudo` do Pi pede senha** (usuário `puc`). O `robo.py instalar` libera só `poweroff`, `reboot` e `nmcli` (`/etc/sudoers.d/robo`). Trocar de rede por SSH derruba a conexão no meio: use `nmcli --wait 0` ou rode no próprio Pi.
- **macOS bloqueia o navegador na rede local** (permissão "Rede Local") e a página do Pi dá "unreachable", enquanto o terminal acessa normalmente. Por isso, no Mac, o `robo.py painel` usa túnel SSH. Não passe a câmera e a página pelo mesmo túnel: ele engasgou.
- **Abrir a serial do ESP32 costuma reiniciá-lo:** espere ~1 s e peça os parâmetros de novo até chegarem (o painel já faz isso).
- **Alguém da equipe pode gravar outro sketch no ESP32** (aconteceu em 10/12: um teste do PCA9685). Sintoma: o painel conecta, mas não chega telemetria. Solução: `python robo.py gravar-esp`.
- **Gravar a imagem "merged" inteira apaga a NVS** (calibração). Grave em duas partes, pulando 0x9000–0xDFFF (`firmware/bin`).
- **O ToF do robô é VL53L1X.** O driver do L0X recusa o sensor (ID 0xEACC).
- **PCA9685 em 0x60**, porque o INA219 já usa 0x40.
- **A tag do lab é `tag25h9` de 42 mm** (o relatório fala em 36h11 de 100 mm; com 100 mm a distância sai 2,4 vezes maior). O `pupil_apriltags` não detecta: use `cv2.aruco` + `solvePnP` (IPPE_SQUARE), como em `apriltag_pi.py`.
- **`pkill -f camera_server.py` por SSH mata a própria sessão:** use `pkill -f '[c]amera_server.py'`.
- **`h264_v4l2m2m`:** perfil por número (`-profile:v 578`); ele ignora `-maxrate`.
- **Não dê o nome `_stderr`, `_target`, `_args`... a métodos de subclasses de `threading.Thread`.**
- **Latência do H.264 no PC:** não use `cv2.VideoCapture` padrão, que segura 1 quadro por thread de decodificação. O `UdpReader` (`visao/pc/visao_lib.py`) tem leitor TS próprio; use `-omit_video_pes_length 0`.
- **Wi-Fi do Pi 3 ≈ 300 KB/s:** H.264 (~110 KB/s) e MJPEG juntos ficam no limite. Use buffer de envio pequeno (`--sndbuf-kb`). Se o SSH cair, `sudo iw wlan0 set power_save off`.
- **Rodas em PWM baixo** (< ~0,2) só chiam: na página, use velocidade ≥ 40%, ou ajuste `zona_morta`.
