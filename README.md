# Proj_Robotica

Rover de resgate (ENG4461).

**Dia da prova (vídeo e telemetria para o professor): [`PASSO_A_PASSO_PROVA.md`](PASSO_A_PASSO_PROVA.md).**

**Para usar o robô (Windows ou Mac): [`COMO_USAR.md`](COMO_USAR.md)**: instalar, testar no lab (`python robo.py painel`) e dia da prova (`python robo.py competicao`).

Para mexer no código: **[`AGENTS.md`](AGENTS.md)** (arquitetura, portas, armadilhas conhecidas). Scripts de Mac/Linux continuam valendo: `./subir_pi.sh [IP]`, `firmware/gravar_esp32.sh`, `ground_station/iniciar_gs.sh`.

- `arduino/pid_pwm/`: PID/PWM com leitura de RPM (aula 16/09)
- `arduino/cinematica_braco/`: cinemática direta e inversa do braço de 2 servos
- `servo_web/`: controle do servo pelo navegador (instruções no README da pasta)
- `visao/`: percepção. `visao/pi/` roda no Raspberry Pi (câmera, **AprilTag embarcada** com distância e ângulo, vídeo H.264/MJPEG); `visao/pc/` roda no Mac (**YOLO**, nomes de artefato do contrato e saída anotada para o dashboard). Guias em `visao/README.md`
- `controle/`: roda no Pi. O robô vai até a AprilTag e para a 20 cm (parâmetros em `config_seguir.json`), mais o protocolo Pi↔ESP32. Ver `controle/README.md`
- `firmware/`: firmware do ESP32 (rodas, 4 servos, INA219, MPU-6050, ToF, parâmetros na flash). Guia em `firmware/README.md`; firmware pronto para gravar em `firmware/bin/`
- `eletronica/`: ESP32 (motores NXT com DRV8833, encoders, sensores I2C, servos): pinagem e testes por componente. Ver `eletronica/README.md`
- `mecanica/`: estrutura do robô impressa em PLA (chassi, plataformas, torre da câmera, braço e garra), com o link do modelo no Onshape. Ver `mecanica/README.md`
- `dashboard/`: painel do robô para a tela (vista superior, câmera, modo, itens, tempo, bateria), atualizado por JSON. Ver `dashboard/README.md`
- `ground_station/`: relay de vídeo do Mac para o servidor da competição (WHIP) e câmera da arena no dashboard. Guia em `docs/ground_station.md`
- `docs/`: contrato de interface da competição (`contrato_interface.md`) e guia da ground station
