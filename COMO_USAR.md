# Como usar o robô — guia da equipe (Windows e Mac)

Tudo roda com **um programa**: `robo.py`, na pasta principal do projeto. Ele funciona igual no Windows e no Mac. No Windows, use `python` (ou `py`) e, no Mac, `python3`. Os exemplos abaixo usam `python`.

| Comando | Para que serve |
|---|---|
| `python robo.py instalar` | **uma vez por computador**: instala as bibliotecas, pede a senha do servidor e configura o acesso ao Pi |
| `python robo.py checar` | confere se está tudo certo (Pi, ESP32, servidor) e diz o que está errado. Não muda nada |
| `python robo.py painel` | **teste no lab**: abre no navegador a página para dirigir, mexer o braço, seguir a AprilTag e ver todos os dados |
| `python robo.py competicao` | **dia da prova**: manda vídeo e telemetria para o servidor do professor e abre o dashboard |
| `python robo.py rede arena` / `rede labiot` | troca o Wi-Fi do robô |
| `python robo.py gravar-esp` | grava o firmware no ESP32, só se ele tiver sido apagado ou trocado |
| `python robo.py parar` | desliga tudo no robô (os motores param) |

---

## 1. Instalar (uma vez em cada computador)

1. **Python 3.12**: baixe em <https://www.python.org/downloads/>.
   - **Windows:** na primeira tela do instalador, marque **"Add python.exe to PATH"**.
   - **Mac:** o instalador do python.org serve; depois use `python3` nos comandos.
2. **Git**: <https://git-scm.com/downloads>. No Mac, basta rodar `xcode-select --install` no Terminal.
3. **Baixar o projeto.** Abra o **Terminal** (Mac) ou o **PowerShell** (Windows) e rode:
   ```
   git clone https://github.com/thadeu-ct/Proj_Robotica.git
   cd Proj_Robotica
   ```
   Para pegar atualizações depois: `git pull`.
4. **Modelo do YOLO** (`nano_LR.pt`, 5 MB). Ele **não está no git**. Baixe aqui e coloque em `visao/pi/models/nano_LR.pt`, com esse nome exato: <https://drive.google.com/file/d/1cCUODYfDTvR37pXZ-W56I93ek-b2t0Tz/view?usp=drivesdk>. Sem ele, tudo funciona, menos o reconhecimento de objetos.
5. **Ligue o robô** (veja a seção 2) com o computador na **mesma rede Wi-Fi** do robô e rode:
   ```
   python robo.py instalar
   ```
   - A primeira vez demora alguns minutos (baixa o YOLO e o relay de vídeo).
   - Ele pergunta o **IP do servidor** (Enter aceita 192.168.1.154), o **ID da equipe** (Enter aceita rover02) e a **senha da equipe** (peça a quem tem).
   - Depois pede **uma vez** a **senha do Raspberry Pi** (usuário `puc`; peça para a equipe). Daí em diante, o computador entra no Pi sem senha.
6. **Windows, Firewall:** na primeira vez que rodar `competicao` ou `painel`, aparece "Permitir acesso" para o Python. **Marque redes privadas e públicas** e permita. Sem isso, o vídeo do robô não chega no computador.

## 2. Antes de cada uso

1. Bateria conectada, **chave geral** e **chave lógica** ligadas. O Pi demora **~1 minuto** para ligar.
2. O computador precisa estar na **mesma rede do robô**:
   - **LabIoT**, para testar no lab;
   - **ARENA-5G**, no dia da prova (rede aberta; apesar do nome, é 2,4 GHz, e o Pi consegue entrar).
3. `python robo.py checar`: cada linha diz **OK**, **AVISO** ou **ERRO**, com o que fazer.

## 3. Testar no lab: o painel

```
python robo.py painel
```

O navegador abre a página do robô (`http://IP_DO_PI:8090`, ou `http://localhost:8090` no Mac). Deixe o terminal aberto; **Ctrl+C** fecha a parte do computador.

- **Dirigir:** os motores ficam **ligados enquanto a página estiver aberta**.
  - **Segure** as setas da tela (ou W A S D / as setas do teclado); soltou, o robô para. **Espaço** para o movimento.
  - Comece com a velocidade em ~40%. Abaixo de ~30%, as rodas podem não ter força para girar.
  - Fechou a página ou caiu a rede: os motores desligam sozinhos em 1,5 s.
- **DESLIGAR** (botão vermelho redondo, canto inferior direito): **segure 3 segundos**. Ele para tudo e desliga o Raspberry Pi; quando o LED verde do Pi parar de piscar (~20 s), pode tirar a bateria. Soltou antes dos 3 s, nada acontece. Precisa do `python robo.py instalar` feito com o robô na rede (é ele que dá essa permissão ao Pi).
- **SEGUIR APRILTAG:** o robô vira para a tag e anda até parar a ~20 cm dela. Clique de novo (ou espaço) para parar de seguir.
  - **Sem tag à vista, ele procura:** gira de 30 em 30° parando para olhar, dá a volta inteira, anda 40 cm e repete. Desiste depois de 3 tentativas. A linha "seguidor:" mostra a fase (OLHANDO, GIRANDO, AVANCANDO, DESISTIU).
  - **Andar reto:** o ESP32 usa o giroscópio para não puxar para um lado. Uma vez por robô (ou depois de mexer no MPU-6050), com o robô **no chão**, clique em **Calibrar giroscópio** (aba Rodas) e depois em **Salvar no ESP32**. Antes, o sentido dos motores precisa estar certo (mesma aba).
  - Segurar uma tecla de direção passa por cima do seguidor.
  - A linha "seguidor:" mostra a tag que ele vê (ID, distância, ângulo).
- **Câmera com YOLO + tags:** mostra o vídeo com as caixas do YOLO, que roda no seu computador.
- **Dados do robô:** velocidade e encoder de cada roda, bateria, corrente, distância do sensor da frente (ToF), rumo, posição de cada servo, sensores I2C e falhas.
- **Aba Braço e garra:** cada servo tem um controle deslizante, botões ±1/±10, e **Marcar mín/máx/repouso** para os limites. **Salvar no ESP32** grava a calibração.
- **Aba Rodas:** teste de cada motor, sentido, encoders e equilíbrio entre as rodas. **Use com o robô suspenso.**

Ao terminar: o botão **DESLIGAR** (desliga o robô) ou `python robo.py parar` (só para o painel). Fechar o terminal **não** desliga o painel no robô.

## 4. Dia da prova

> **Roteiro completo, comando por comando (inclui achar o IP do Pi pelo monitor): [`PASSO_A_PASSO_PROVA.md`](PASSO_A_PASSO_PROVA.md).** Abaixo vai o resumo.

1. **Robô na ARENA-5G.**
   - Se o robô estava na LabIoT: com o computador ainda na LabIoT, rode `python robo.py rede arena` e digite a senha do Pi.
   - Depois **troque o computador para a ARENA-5G** e espere ~30 s.
   - Ao ligar, o robô procura a ARENA-5G primeiro.
2. `python robo.py checar`: precisa dar OK no **servidor** (MQTT e vídeo), no **Pi** e no **ESP32**.
3. Ligue tudo:
   ```
   python robo.py competicao
   ```
   - Abrem dois endereços:
     - **http://localhost:8000**: dashboard (câmera do robô com YOLO, câmera da arena, tempo e pontos). **F** = tela cheia.
     - **http://localhost:8001**: controle do operador. W A S D dirige, **espaço** = PARAR, **M/N** = modo manual/autônomo, **O/F** = abrir/fechar garra, botões de fase.
     - **N (autônomo) = seguir a AprilTag:** o seguidor sobe junto e segue qualquer tag. Use `--tag ID` para seguir só uma.
   - O vídeo vai sozinho para o servidor do professor, e a telemetria (MQTT) sai do robô.
4. **Ctrl+C** no terminal para tudo no computador. Sem comandos, o robô para sozinho em menos de 0,5 s (homem-morto).
5. Treino sem o servidor do professor: `python robo.py competicao --sem-servidor`.

Depois da prova, para voltar o robô ao lab: com o computador na ARENA-5G, rode `python robo.py rede labiot`, e então volte o computador para a LabIoT.

## 5. Problemas comuns

| O que aparece | O que fazer |
|---|---|
| **Pi não encontrado** | Robô ligado há mais de 1 min? Computador na **mesma rede** do robô? Se o robô estiver na outra rede, troque o computador de rede (ou use `rede`, seção 4). Se souber o IP do Pi: `python robo.py checar --pi 192.168.x.x` |
| **Servidor não responde** | Computador na **ARENA-5G**? Servidor do professor ligado? Se o professor passou outro IP, troque `"servidor"` em `ground_station/config_local.json` |
| **ESP32 não aparece no USB do Pi** | Cabo USB do ESP32 no Pi. Se acabou de gravar algo no ESP32 pela IDE, rode `python robo.py gravar-esp` |
| **Página do painel não abre (Mac)** | O `painel` já usa um túnel (`localhost:8090`). Se abrir pelo IP, ative em **Ajustes do Sistema → Privacidade e Segurança → Rede Local** o seu navegador |
| **Vídeo não chega no dashboard (Windows)** | Firewall: **Painel de Controle → Firewall do Windows → Permitir um aplicativo** e marque o Python em privada **e** pública. Rode `competicao` de novo |
| **Roda gira para o lado errado** | No painel, aba **Rodas**: inverter A/B e **Salvar no ESP32**. Motor A = roda direita, B = esquerda |
| **Rodas não giram no painel** | **LIGAR MOTORES** está verde? Velocidade ≥ 40%? Chave lógica ligada? Veja a corrente em "Dados do robô" |
| **O Pi reinicia sozinho** | Falta energia no 5 V quando motores ou servos puxam corrente: confira bateria, chave e reguladores |
| **Algo travou** | `python robo.py parar`, depois o comando de novo. Os registros de cada parte ficam na pasta `logs/` |

## 6. Onde está cada coisa (para quem for mexer)

- Mapa técnico do projeto: [`AGENTS.md`](AGENTS.md).
- Firmware do ESP32: [`firmware/README.md`](firmware/README.md). Os comandos de texto do ESP32 (`ajuda` no terminal do painel) e os 64 parâmetros calibráveis estão lá.
- Painel: `controle/painel_robo.py` + `.html`. Ground station: [`docs/ground_station.md`](docs/ground_station.md).
- O que roda no Pi fica em `~/yolo/robotica` (cópias; o `robo.py` envia a versão do git a cada `painel`/`competicao`). Usuário `puc`.
