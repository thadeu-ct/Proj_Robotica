# AGENTS.md — mapa do projeto para agentes (e pessoas com pressa)

Rover de resgate da disciplina de Robótica (ENG4461). Este arquivo é o ponto de partida: o que roda onde, como ligar, onde mexer e o que já deu errado. Os detalhes estão nos README de cada pasta.

## Hardware e onde cada coisa roda

| Máquina | O que roda | Como acessar |
|---|---|---|
| **Raspberry Pi 3B** (hostname `puc1`, Debian 13 trixie) | `visao/pi/camera_server.py`: captura, **AprilTag embarcada** (distância e ângulo), H.264 para a ground station e MJPEG opcional | `ssh puc@<IP>` (no lab: 192.168.1.70). Código em `~/yolo/robotica/`; Python 3.10 + OpenCV 5.0 em `~/yolo/.venv` |
| **Mac** (ground station) | YOLO (`visao/pc/detector_pc.py`), relay de vídeo para o servidor da competição (`ground_station/`) e dashboard (`dashboard/`) | local |
| **ESP32 DevKit** | motores LEGO NXT (DRV8833) com encoders, servos do braço/garra (PCA9685 e GPIO 25/26/27) e sensores I2C (INA219, MPU-6050, VL53L0X). Firmware único: `firmware/esp32_locomocao/` (rodas em malha aberta ou PI, servos, sensores, comandos de texto, parâmetros na flash), ligado ao Pi pela USB. **Testado no computador; drivers I2C e servos ainda não no ESP32 real** | `firmware/`, `eletronica/` |

A webcam (`USB2.0 PC CAMERA`, `/dev/video0`) só entrega YUYV (640x480 a 30 ou 15 fps). O Pi 3 tira cerca de 11 fps com a AprilTag rodando.

## Fluxo de dados

```
webcam ─► Pi: camera_server.py ─┬─► AprilTag (apriltag_pi.py) ─► HTTP :8080/tags ─► controle/seguir_tag.py ─CMD_VEL─► ESP32
                                ├─► ffmpeg h264_v4l2m2m ─► MPEG-TS/UDP ─► Mac :5000 (ground_station/gs_video.py)
                                │                                         ├─► WHIP para o servidor da competição
                                │                                         ├─► udp://127.0.0.1:5001 ─► detector_pc.py (YOLO)
                                │                                         │        └─► :8091/stream (vídeo anotado) e :8091/deteccoes (JSON)
                                │                                         └─► udp://127.0.0.1:5002 ─► ver_video.py :8092
                                └─► MJPEG :8080/stream (só para o modo de laboratório, visao/pc/iniciar.sh)
```

A AprilTag roda **no Pi**, e não no Mac, para o controle autônomo não depender da rede nem do Mac (latência baixa e sem perda de quadros). O YOLO roda no Mac porque o Pi 3 só faz cerca de 4,5 fps com ele. Atenção: o contrato (§3) exige homem-morto, então o robô **para** se perder o broker MQTT, inclusive em modo autônomo. Quem garante isso é o agente MQTT, dono da serial do ESP32 (`controle/README.md`).

## Portas

| Porta | Processo | Conteúdo |
|---|---|---|
| Pi :8090 | `controle/painel_robo.py` | painel de teste: câmera, dirigir, braço/garra e calibração (`/api/estado`, `/api/vel`, `/api/ligar`, `/api/cmd`, `/api/params`) |
| Pi :8080 | `camera_server.py` | `/stream` (MJPEG), `/frame.jpg`, `/status` (JSON, inclui o estado do H.264 e `tags_on`), `/tags` (JSON; `?depois=N` faz long-poll), `/tags/ligar?on=0\|1`, `/calibrar?ref=CM`, `/zerar` |
| Mac UDP :5000 | `ground_station/gs_video.py` | H.264 do Pi (contrato §4.1) |
| Mac UDP :5001 / :5002 | cópias locais do relay | entrada do detector / do `ver_video.py` |
| Mac :8091 | `detector_pc.py --saida-mjpeg 8091` | `/stream` (vídeo anotado), `/frame.jpg`, `/deteccoes` (JSON com `artifact` no nome do contrato), `/controle?yolo=0\|1&tag=0\|1` (liga/desliga em tempo real) |
| Mac :8092 | `ground_station/ver_video.py` | vídeo cru, de reserva |
| Mac :8000 | `dashboard/servidor.py` | tela da equipe |

## Como ligar

- **Equipe (Windows/Mac): `python robo.py instalar | checar | painel | competicao | rede | gravar-esp | parar`**, guia em `COMO_USAR.md`. O `robo.py` só usa a biblioteca padrão + `ssh`/`scp`; as bibliotecas pesadas ficam no `.venv` da raiz (`requirements.txt`). Os itens abaixo são os scripts antigos de Mac/Linux, que continuam valendo.

- **Competição / cadeia completa**: `PI_IP=<ip> ground_station/iniciar_gs.sh`. Reinicia o Pi com `--h264` e sobe relay, detector e dashboard. Ver `docs/ground_station.md`.
- **Laboratório (só visão, MJPEG)**: `visao/pc/iniciar.sh [IP]`. Envia os arquivos ao Pi, sobe o servidor e abre a janela do detector. Ver `visao/pc/README.md`.
- **Só o Pi**: `ssh puc@<IP> 'bash yolo/robotica/iniciar_servidor.sh 8080 --tag-mm 42 --tag-familias 25h9 [--h264 udp://IP_DO_MAC:5000]'`. A saída aparece com `tmux attach -t cam` no Pi.
- **Parar o Pi**: `visao/pc/parar.sh [IP]`.
- **Atualizar o Pi** (tudo o que roda nele: visão, controle, agente MQTT): `./subir_pi.sh [IP]` (`--reiniciar` reinicia a câmera).
- **Gravar o ESP32**: `firmware/gravar_esp32.sh` (USB do Mac) ou `firmware/gravar_esp32.sh --via-pi [IP]` (USB do Pi); `--monitor` abre o terminal de texto (460800).
- **Testar e calibrar o robô pela tela** (sem MQTT): `controle/painel.sh [IP]` → `http://IP:8090`. Sem robô: `python3 controle/painel_robo.py --simulado`.

Os arquivos que ficam em `~/yolo/robotica` no Pi são **cópias**: edite no repo e reenvie com `iniciar.sh` ou `scp`. Nunca edite direto no Pi.

## Onde mexer

| Quero mudar... | Arquivo |
|---|---|
| nome dos artefatos (modelo → contrato) | `visao/pc/classes_contrato.json` (não precisa mexer em código) |
| tamanho e família da tag | `--tag-mm` / `--tag-familias` no `camera_server.py` (padrão 42 mm, 25h9) e `TAG_MM` no `visao/pc/iniciar.sh` |
| calibração da câmera | `visao/pi/camera_lab.json` (padrão) ou `visao/pi/camera_pi.json` (gerado pelo `visao/pc/calibrar_camera.py --auto`) |
| ajuste fino da distância | tecla `c` no detector, ou `GET :8080/calibrar?ref=CM`. Fica salvo em `visao/pi/ajuste_distancia.json`, no Pi |
| detecção e pose da tag (código único, usado pelo Pi e pelo Mac) | `visao/pi/apriltag_pi.py` |
| parâmetros do H.264 (§4.1) | `H264Sender` em `visao/pi/camera_server.py` |
| relay, WHIP e dashboard | `ground_station/`, `dashboard/` (ver `docs/ground_station.md`) |
| tag alvo, distância de parada, ganhos do seguir a tag | `controle/config_seguir.json` |
| formato dos quadros Pi↔ESP32 | `controle/protocolo_esp32.py` **e** `firmware/esp32_locomocao/protocolo.h` (mude os dois; `firmware/teste_host/rodar_testes.sh` confere) |
| pinos, endereços I2C, canais dos servos | `firmware/esp32_locomocao/config.h` (padrão da eletrônica, `eletronica/Programação/DRV8833.ino` e `PCA9685.ino`) |
| sentido dos motores, roda, bitola, ganhos, limites dos servos, garra, bateria | **com o robô ligado**: painel (`controle/painel.sh`) ou `p nome valor` + `salvar` (fica na flash do ESP32). O padrão para um ESP32 novo fica em `firmware/esp32_locomocao/parametros.h` |
| posições prontas do braço (competição) | `ground_station/config_gs.json` → `braco.presets` (ângulos dos servos S1, S2, S3, os mesmos do painel) |

## Convenções

- Tudo em **português** (código, comentários e commits). Nos `.py`, os comentários vão sem acento, por compatibilidade de terminal.
- Commits **sem** `Co-Authored-By`. Use `git add` arquivo por arquivo (nunca `git add .`) e `git pull --ff-only` antes do push.
- **Fora do git**: modelos (`visao/pi/models/`, vêm do `visao_pi.tar.gz`), venvs, `ajuste_distancia.json`, logs e `ground_station/config_local.json` (senha). O dataset de treino fica em `~/Downloads/fotos_robotica_yolo` no Mac do Lucas.
- Valide no Pi real antes de documentar. Para testar sem o Pi, `camera_server.py --source video.mp4` roda no Mac.

## Armadilhas já encontradas (não repetir)

- **A tag do lab é `tag25h9` com 42 mm de lado** (borda preta). O relatório fala em tag36h11 de 100 mm; está errado para o lab. Com 100 mm, a distância sai 2,4 vezes maior.
- **O `pupil_apriltags` não detecta a tag25h9 nas fotos reais.** Use `cv2.aruco` (`DICT_APRILTAG_25h9`) com `solvePnP` (IPPE_SQUARE), como em `apriltag_pi.py`.
- **`pkill -f camera_server.py` por ssh mata a própria sessão**, porque o texto aparece na linha de comando. Use `pkill -f '[c]amera_server.py'`.
- **O `h264_v4l2m2m` não aceita o perfil pelo nome**: use `-profile:v 578` (Constrained Baseline). Ele também ignora `-maxrate`.
- **Não dê o nome `_stderr` (nem `_target`, `_args`...) a métodos de subclasses de `threading.Thread`**: esses nomes são atributos internos do Python.
- **Latência do vídeo H.264 no receptor: não use `cv2.VideoCapture` com as configurações padrão.** O decodificador do FFmpeg usa 1 thread de quadro por núcleo, e cada thread segura 1 quadro: 1,3 s num Mac de 12 núcleos a 10 fps. Use 1 thread. Também ajuda gravar o tamanho do PES no MPEG-TS (`-omit_video_pes_length 0`); sem ele, cada demux no caminho segura 1 quadro até o próximo começar. O `UdpReader` (`visao/pc/visao_lib.py`) tem um leitor TS próprio que entrega o quadro em ~1 ms; a tabela de medições está no docstring dele.
- **Wi-Fi do Pi 3 ≈ 300 KB/s.** H.264 (~110 KB/s) e MJPEG juntos ficam no limite; sem o buffer de envio pequeno (`--sndbuf-kb`), o vídeo acumulava 3 s de atraso.
- **O `sudo` do Pi pede senha**: o power save do Wi-Fi (`sudo iw wlan0 set power_save off`) precisa ser desligado à mão se o SSH começar a cair.

## Estado (08/12/2026) e próximos passos

- Feito e validado no Pi real: AprilTag embarcada (11 fps; distância bate com a trena), H.264 conforme o §4.1 (verificado pacote a pacote pelo relay), YOLO no Mac a cerca de 10 fps e nomes de artefato do contrato.
- Feito, mas sem motores: `controle/seguir_tag.py` (tag alvo 0, para a 20 cm, tudo em `config_seguir.json`) e `controle/protocolo_esp32.py`, testados no Pi em modo simulado com a tag real.
- Firmware do ESP32 feito (12/11): `firmware/esp32_locomocao/` com PI por roda a 100 Hz, encoders x4, protocolo do relatório, watchdog de 250 ms e telemetria a 50 Hz. Compila sem avisos para o ESP32 (core 3.3.12); protocolo e PI testados no computador.
- Bancada de 25/11 (robô suspenso, gravado pelo Pi): canal B do DRV8833 (GPIO 18/19 → OUT3/OUT4) e encoder B funcionam (~165 rpm a 100%); o canal A (GPIO 12/13 → OUT1/OUT2) não girou, mesmo com o ESP32 lendo IN1=1, IN2=0, EEP=1. Falta achar o defeito (fiação ou driver). Roda: 19,5 cm por volta.
- Firmware completo (08/12): rodas em **malha aberta por padrão** (funciona sem encoder) ou PI, 3 servos com limites/velocidade, INA219, MPU-6050, VL53L0X, comandos de texto e 59 parâmetros salvos na flash; painel de teste no navegador (`controle/painel.sh`); agente MQTT repassa `cmd/gripper` e `cmd/arm`. Testado no computador (`firmware/teste_host/rodar_testes.sh`, `painel_robo.py --simulado`); **falta o ESP32 real**.
- Robô (10/12): os 4 I2C respondem; ToF é **VL53L1X**; 4 servos no PCA9685 (canais 1, 2, 14, 15); INA219 lê corrente mas 0 V de bateria (está no fio negativo?). Rodas: A = direita, B = esquerda, os dois invertidos.
- ESP32 real (09/12, USB do Mac): os dois motores giram para frente (A = roda direita, B = esquerda) e os dois encoders contam; os encoders estão cruzados na fiação (`troca_enc = 1`). Calibração salva na flash e mantida ao regravar. I2C ainda vazio (nenhum sensor responde).
- **Próximo**: roteiro do primeiro teste em `firmware/README.md` (I2C, sentido das rodas, encoders, limites de cada servo, salvar). Depois, exportar os valores calibrados para o padrão do `parametros.h` e preencher os presets do braço. O padrão de pinos da eletrônica é o do `DRV8833.ino` (nSLEEP no GPIO 14); o relatório e o `pinout.md` divergem dele.
- Telemetria MQTT do contrato (§3): pendente (ground station).
