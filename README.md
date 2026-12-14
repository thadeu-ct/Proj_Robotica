<div align="center">

# 🤖 Rover de Resgate — ENG4461 (PUC-Rio)

**Rover autônomo e teleoperado desenvolvido para missão de busca, identificação de artefatos e manipulação com braço robótico.**

🏆 **2º Lugar na Competição**

![ESP32](https://img.shields.io/badge/MCU-ESP32_DevKit-00979D?style=for-the-badge&logo=espressif&logoColor=white)
![Raspberry Pi](https://img.shields.io/badge/Compute-Raspberry_Pi_3B-C51A4A?style=for-the-badge&logo=raspberrypi&logoColor=white)
![Python](https://img.shields.io/badge/Vision_%26_Control-Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![C++](https://img.shields.io/badge/Firmware-C%2B%2B_%2F_Arduino-00599C?style=for-the-badge&logo=cplusplus&logoColor=white)

<br>

<img src="./mecanica/fotos/robo_tres_quartos.jpg" alt="Rover de Resgate montado (vista de três quartos)" width="70%">

</div>

---

## Visão Geral do Projeto

O sistema foi projetado para operar em **dois modos** (teleoperação com baixa latência e navegação autônoma), integrando mecânica impressa em 3D, eletrônica modular, controle embarcado em tempo real e visão computacional:

- **🧭 Navegação e Controle Embarcado (ESP32):** Tração diferencial com dois motores **LEGO Mindstorms NXT** (com encoders em quadratura via interrupção), correção ativa de rumo pelo giroscópio (**MPU-6050**), leitura de distância frontal a laser (**VL53L1X/L0X**) e acionamento de braço robótico 4-DOF via **PCA9685** — com 64 parâmetros calibráveis em tempo real e salvos na flash (NVS).
- **👁️ Visão Computacional em Duas Camadas:**
  - **Na Raspberry Pi 3B:** Captura da câmera USB, detecção embarcada de **AprilTags** (`tag25h9`) com estimativa de distância/ângulo e transmissão de vídeo **H.264** via UDP.
  - **Na Ground Station (PC):** Inferência **YOLO** (`nano_LR.pt`) em tempo real para classificação dos artefatos da arena e relay **WHIP** para o servidor da competição.
- **🤖 Modo Autônomo (Seguidor de AprilTag):** Alinhamento visual automático, aproximação controlada até a distância-alvo e rotina de busca ativa por giros incrementais guiados pelo giroscópio quando nenhuma tag está visível.
- **🦾 Mecânica Impressa em 3D (`PLA`):** Chassi modular com torre para webcam, braço articulado baseado no **EEZYbotARM MK2** (com barras paralelas e base rotacional sobre rolamento de esferas) e garra dedicada.
- **⚡ Eletrônica Modular e Protegida:** Barramentos de potência isolados por reguladores dedicados (`5,0 V` para computação, `9,0 V` para locomoção e `5,9 V` para servos), distribuição com chave geral e fusível de `10 A`, monitoramento de tensão/corrente com **INA219** e botão físico de shutdown seguro para a Raspberry Pi.

---

## Arquitetura do Sistema

```text
┌─────────────────────────── GROUND STATION (PC) ───────────────────────────┐
│  • detector_pc.py (YOLO)       • gs_video.py (Relay H.264 → WHIP)         │
│  • gs_mqtt.py (Operador WASD)  • dashboard/ (Telemetria + Vídeo Arena)    │
└───────────────────────────────▲───────────────────────┬───────────────────┘
                                │ Vídeo H.264 (UDP)     │ Comandos / Telemetria (MQTT)
┌───────────────────────────────┴───────────────────────▼───────────────────┐
│                          RASPBERRY PI 3 MODEL B                           │
│  • camera_server.py (MJPEG / H.264 / AprilTag)                            │
│  • seguir_tag.py (Autônomo)  • painel_robo.py (Lab)  • robo_agente.py     │
└───────────────────────────────────────┬───────────────────────────────────┘
                                        │ Serial USB (460800 baud, CRC-16)
┌───────────────────────────────────────▼───────────────────────────────────┐
│                           ESP32 DEVKIT (30 PINOS)                         │
│  • DRV8833 (9,0 V) → 2x Motores LEGO NXT + Encoders                       │
│  • PCA9685 (5,9 V) → 4 Servos (Braço 3-DOF + Garra)                       │
│  • Barramento I2C  → INA219 (0x40) | VL53L1X (0x29) | MPU-6050 (0x68)     │
└───────────────────────────────────────────────────────────────────────────┘
```

---

## Início Rápido (`robo.py`)

Toda a operação do robô (Windows, Mac e Linux) é centralizada pelo utilitário [`robo.py`](robo.py):

| Comando | Finalidade |
| :--- | :--- |
| `python robo.py instalar` | Configuração inicial no computador (dependências, credenciais e acesso SSH ao Pi) |
| `python robo.py checar` | Diagnóstico rápido de rede, Raspberry Pi, ESP32 e servidor |
| `python robo.py painel` | **Modo Laboratório:** abre o painel web com câmera, direção, braço e parâmetros |
| `python robo.py competicao` | **Modo Prova:** sobe vídeo H.264/WHIP, YOLO, agente MQTT e dashboard |
| `python robo.py gravar-esp` | Grava o firmware compilado no ESP32 via Raspberry Pi (sem apagar calibração) |

> 📖 **Guias completos de operação:** [`COMO_USAR.md`](COMO_USAR.md) · [`PASSO_A_PASSO_PROVA.md`](PASSO_A_PASSO_PROVA.md) · [`AGENTS.md`](AGENTS.md) *(mapa técnico para desenvolvedores e IAs)*
> *(Scripts legados de Mac/Linux continuam disponíveis: `./subir_pi.sh`, `firmware/gravar_esp32.sh`, `ground_station/iniciar_gs.sh`.)*

---

## Estrutura do Repositório

| Diretório | Responsabilidade | Documentação |
| :--- | :--- | :--- |
| **`eletronica/`** | Arquitetura de potência, distribuição, pinout do ESP32, diagramas e códigos de teste unitário | [`eletronica/README.md`](eletronica/README.md) · [`pinout.md`](eletronica/ESP32%20DevKit/pinout.md) |
| **`mecanica/`** | Estrutura em PLA (chassi, torre da câmera, braço EEZYbotARM MK2 e garra), BOM e link do CAD no Onshape | [`mecanica/README.md`](mecanica/README.md) |
| **`firmware/`** | Firmware principal do ESP32 (malha aberta/PI, rumo por IMU, 4 servos, watchdog e NVS) | [`firmware/README.md`](firmware/README.md) |
| **`controle/`** | Protocolo binário Pi ↔ ESP32, painel web de laboratório e seguidor autônomo de AprilTag | [`controle/README.md`](controle/README.md) |
| **`visao/`** | Captura de câmera, detecção de AprilTag embarcada (`pi/`) e detecção YOLO (`pc/`) | [`visao/README.md`](visao/README.md) |
| **`mqtt/`** | Agente MQTT do robô e integração com o contrato da competição | [`docs/contrato_interface.md`](docs/contrato_interface.md) |
| **`ground_station/`** | Interface do operador (`WASD`, braço, garra) e relay de vídeo WHIP | [`docs/ground_station.md`](docs/ground_station.md) |
| **`dashboard/`** | Tela da equipe (vídeo da arena + robô, detecções, bateria e status em tempo real) | [`dashboard/README.md`](dashboard/README.md) |
| **`arduino/` · `servo_web/`** | Códigos históricos de aula (`pid_pwm`, `cinematica_braco`) e protótipos iniciais (referência) | — |

---

## Galeria do Projeto

| Vista Lateral | Vista Frontal (Câmera Ligada) | Modelagem 3D (Onshape) |
| :---: | :---: | :---: |
| <img src="./mecanica/fotos/robo_lateral.jpg" alt="Vista lateral do rover" width="280"> | <img src="./mecanica/fotos/robo_frente_camera_ligada.jpg" alt="Vista frontal com webcam ligada" width="280"> | <img src="./mecanica/montagem_onshape.png" alt="Montagem 3D no Onshape" width="280"> |

### Dashboard da Equipe

<p align="center">
  <img src="./dashboard/dashboard_preview.png" alt="Interface do Dashboard da Equipe (vista superior, modo, itens, tempo e bateria)" width="80%">
</p>

### Esquemática Eletrônica

<p align="center">
  <img src="./eletronica/esquematicaEletro.jpg" alt="Esquemática Eletrônica do Rover" width="85%">
</p>

> *Diagrama gerado com auxílio de IA a partir das especificações reais do projeto; detalhes e pinagem oficial em [`eletronica/README.md`](eletronica/README.md) e [`eletronica/ESP32 DevKit/pinout.md`](eletronica/ESP32%20DevKit/pinout.md).*

---

## Equipe — `rover02`

Desenvolvido para a disciplina **ENG4461 — Robótica (PUC-Rio)**.

- **Lucas Lucena** — [`@STimmy10`](https://github.com/STimmy10)
- **Lucas Raposo** — [`@codingfoxxx`](https://github.com/codingfoxxx)
- **Thadeu Cavalcanti** — [`@thadeu-ct`](https://github.com/thadeu-ct)
