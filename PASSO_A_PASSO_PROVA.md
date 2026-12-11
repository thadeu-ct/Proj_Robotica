# Passo a passo da prova: enviar vídeo e telemetria para o professor

Siga **na ordem**. Onde aparece `IP_DO_PI`, use o número que você anotar na Parte B. No **Mac**, troque `python` por `python3`.

---

## Parte A: na véspera (com internet, no lab, com o robô ligado)

Faça uma vez em **cada computador** que pode ser usado na prova:

1. Baixe a versão final do projeto:
   ```
   cd CAMINHO\DA\PASTA\Proj_Robotica
   git pull
   ```
   Se ainda não tiver o projeto, veja `COMO_USAR.md`, seção 1.
2. Baixe o modelo do YOLO e coloque em `visao/pi/models/nano_LR.pt`. O nome tem de ser exatamente esse:
   <https://drive.google.com/file/d/1cCUODYfDTvR37pXZ-W56I93ek-b2t0Tz/view?usp=drivesdk>
3. Com o computador **na mesma rede do robô**, rode:
   ```
   python robo.py instalar
   ```
   Ele instala as bibliotecas (precisa de internet), pede o IP do servidor (`192.168.1.154`), o ID (`rover02`) e a senha da equipe. Depois pede **uma vez** a senha do Pi e instala a chave: na prova, ninguém vai precisar digitar a senha do Pi.
4. **Windows:** quando aparecer o aviso do **Firewall** para o Python, marque **redes privadas e públicas** e clique em **Permitir**.

---

## Parte B: no dia, no robô (Raspberry Pi com monitor e teclado)

1. Com o robô **desligado**, ligue no Raspberry Pi um **monitor (HDMI)** e um **teclado USB**.
2. Ligue o robô: bateria, **chave geral** e **chave lógica**. Espere ~1 minuto até aparecer o login.
3. Entre com o usuário **`puc`** e a **senha do Pi**. A senha não aparece enquanto você digita, é normal. Se abrir uma área de trabalho em vez de texto, abra o **Terminal**.
4. Veja em que rede o Pi está:
   ```
   nmcli -t -f ACTIVE,SSID dev wifi | grep '^yes'
   ```
   - Se aparecer `yes:ARENA-5G`, está certo: vá para o passo 5.
   - Se aparecer outra rede, ou nada, rode o comando abaixo (pede a senha do Pi) e repita o passo 4:
     ```
     sudo nmcli connection up ARENA-5G
     ```
     Se ele disser que a conexão não existe, use:
     ```
     sudo nmcli device wifi connect ARENA-5G
     ```
5. Veja o **IP do Pi** e **anote** o primeiro número que aparecer (ex.: `192.168.1.37`). Esse é o `IP_DO_PI`:
   ```
   hostname -I
   ```
6. Confira se o Pi alcança o servidor do professor:
   ```
   ping -c 3 192.168.1.154
   ```
   - **Certo:** aparecem 3 linhas `64 bytes from 192.168.1.154`.
   - **Errado:** se aparecer `Destination Host Unreachable` ou nada, o servidor está desligado ou tem outro IP. Pergunte ao professor e, se o IP for outro, veja a Parte D.
7. Pronto: pode tirar o monitor e o teclado. Não desligue o robô.

---

## Parte C: no dia, no computador

1. Conecte o **Wi-Fi do computador** na rede **ARENA-5G**.
2. Abra o **PowerShell** (Windows) ou o **Terminal** (Mac) e entre na pasta do projeto:
   ```
   cd CAMINHO\DA\PASTA\Proj_Robotica
   ```
3. Confira tudo (não liga nada, só testa):
   ```
   python robo.py checar --pi IP_DO_PI
   ```
   Todas as linhas precisam dar **OK**: servidor (MQTT e vídeo), Pi, ESP32. Se tiver **ERRO**, a própria linha diz o que fazer; veja também a Parte E.
4. **Ligue o envio para o professor:**
   ```
   python robo.py competicao --pi IP_DO_PI
   ```
   - Leva ~20 segundos. No fim, ele confere sozinho e mostra:
     ```
     OK    VIDEO: publicando no servidor (WHIP)
     OK    TELEMETRIA (ground station): conectada ao broker
     OK    TELEMETRIA (robo): agente do Pi conectado ao broker
     TUDO CERTO: video e telemetria chegando no servidor do professor.
     ```
   - Se alguma linha der **ERRO**, ele tenta de novo sozinho e confere outra vez a cada 20 s.
   - **Não feche esse terminal**: fechar desliga o envio.
5. Abrem duas páginas no navegador:
   - **http://localhost:8000**, o **dashboard**: câmera do robô com o YOLO, câmera da arena, tempo e pontos. Tecla **F** = tela cheia.
   - **http://localhost:8001**, o **controle do operador**:
     - **W A S D** dirige;
     - **espaço** = PARAR;
     - **M** = modo manual, **N** = modo autônomo;
     - **O** = abrir garra, **F** = fechar garra;
     - botões das fases da prova.
   - **Seguir a AprilTag sozinho:** aperte **N** (modo autônomo) no controle 8001. O robô vira para a tag e anda até ~20 cm dela.
     - **M** volta para o manual; **espaço** para tudo.
     - O seguidor já sobe junto no passo 4 e segue **qualquer tag**. Para seguir só uma: `python robo.py competicao --pi IP_DO_PI --tag 4`.
6. **Para terminar:** aperte **Ctrl+C** no terminal do passo 4 e depois rode:
   ```
   python robo.py parar --pi IP_DO_PI
   ```

---

## Parte D: se o professor passar OUTRO IP de servidor

Abra o arquivo `ground_station/config_local.json` no Bloco de Notas ou no TextEdit. Troque o número em `"servidor"` e salve. Depois volte para a Parte C, passo 3. Não mude o `"id"` nem a `"senha"`.

---

## Parte E: problemas na hora

| Aparece | Faça |
|---|---|
| `Pi nao encontrado` | O computador está na **ARENA-5G**? O `IP_DO_PI` está certo? Confira com `hostname -I` no monitor do Pi (Parte B, passo 5) |
| `telemetria MQTT ... nao responde` ou `video WHIP ... nao responde` | Computador na ARENA-5G? Servidor ligado? IP do servidor certo (Parte D)? |
| `ESP32 nao aparece no USB do Pi` | Confira o cabo USB entre o ESP32 e o Pi; desligue e ligue o robô |
| Pede a **senha do Pi** várias vezes | Este computador não fez a Parte A, passo 3. Digite a senha do Pi sempre que pedir; funciona igual |
| Dashboard sem a câmera do robô (Windows) | Firewall: **Painel de Controle → Windows Defender Firewall → Permitir um aplicativo**, marque o **Python** em privada **e** pública. Feche com Ctrl+C e rode o passo 4 de novo |
| `agente do Pi nao conectou ao broker` | O Pi não está na ARENA-5G ou não alcança o servidor: refaça a Parte B, passos 4 a 6 |
| Algo travou | **Ctrl+C**, depois `python robo.py parar --pi IP_DO_PI`, e de novo `python robo.py competicao --pi IP_DO_PI` |
| O robô não para | **Espaço** no controle (8001). Em último caso, a **chave lógica** corta os motores |

Treino sem o servidor (no lab): `python robo.py competicao --pi IP_DO_PI --sem-servidor`. Tem vídeo local e dashboard, sem MQTT.
