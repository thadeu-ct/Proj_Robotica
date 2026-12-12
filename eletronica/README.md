# Eletrônica do Rover — Arquitetura Macro, Pinagem e Montagem

Documentação da eletrônica do rover: arquitetura de alimentação e distribuição de potência, mapeamento de pinos, passo a passo de montagem e códigos de validação unitária dos sensores e atuadores baseados em **ESP32** e **Raspberry Pi 3B**.

---

## Arquitetura Macro de Alimentação e Potência

Toda a energia do robô parte de uma bateria **LiPo 3S** ($11{,}1\text{ V}$ nominais) com conector **Deans (T-Plug)**, passando pelo monitor de energia antes de entrar na placa de distribuição:

```text
LiPo 3S (Deans / T-Plug)
   │
   ▼  Extensão adaptadora T-Plug (macho) ──► XT60 (fêmea)
   │  [Fio positivo interrompido e ligado em série ao INA219: VIN+ ──► VIN-]
   ▼
Placa de Distribuição de Potência
   │  Entrada XT60 ──► Chave Geral ──► Fusível (10 A) ──► 5 saídas XT30 em paralelo
   │
   ├── XT30 #1 ──► Mini 560 (5,0 V fixo)   ──(Micro-USB)──► Raspberry Pi 3B ──(USB)──► ESP32 DevKit
   │                                                          ├── Câmera USB
   │                                                          └── Botão físico de Shutdown (GPIO 3 / GND)
   ├── XT30 #2 ──► XL6019 (regulado 9,0 V) ──► Driver DRV8833    ──► 2 Motores LEGO NXT
   ├── XT30 #3 ──► XL6019 (regulado 5,9 V) ──► PCA9685 (V+)      ──► 4 Servos (braço e garra)
   ├── XT30 #4 ──► (Livre / reserva)
   └── XT30 #5 ──► (Livre / reserva)
```

### Por que o sistema foi montado assim?

- **Adaptador T-Plug $\rightarrow$ XT60 com INA219 em série:** A bateria utiliza conector Deans (T-Plug), enquanto a placa de distribuição recebe **XT60**. Na extensão adaptadora, o fio **positivo** foi interrompido e ligado ao **INA219** (`VIN+` vindo da bateria $\rightarrow$ `VIN-` indo para o XT60). Isso garante que o sensor meça a **corrente e a tensão totais** de todo o robô antes da distribuição (com `GND` comum ao restante do circuito).
- **Placa de Distribuição de Potência:** Placa pré-feita que centraliza a entrada da bateria em uma **Chave Geral** única (corta toda a alimentação do robô), um **fusível de $10\text{ A}$** de proteção contra curto-circuito e **5 saídas XT30 em paralelo** para ramificar a potência de forma modular. *(Tanto a placa de distribuição quanto o chicote dos motores NXT são conjuntos pré-montados).*
- **3 Reguladores de Tensão independentes:** Separar os barramentos evita que os picos de corrente dos motores e dos servos causem quedas de tensão (*brownout*) e reiniciem a Raspberry Pi ou o ESP32:
  1. **Linha de `5,0 V` — Mini 560 5V (Cérebro):** Regulador Step-Down fixo em $5{,}0\text{ V}$ ligado via cabo **Micro-USB** à **Raspberry Pi 3B**, que por sua vez alimenta e se comunica com o **ESP32 DevKit** diretamente pela porta **USB** (dispensando cabo em Y), além da **Câmera USB**.
  2. **Linha de `9,0 V` — XL6019 Buck-Boost (Locomoção):** Alimenta o estágio de potência da ponte H **DRV8833**, fornecendo a tensão nominal de trabalho dos motores **LEGO Mindstorms NXT**.
  3. **Linha de `5,9 V` — XL6019 Buck-Boost (Braço e Garra):** Alimenta o barramento de potência (`V+`) do módulo **PCA9685** para os **4 servomotores**. Foi regulado em **`5,9 V`** (abaixo de $6\text{ V}$, mas próximo) para que os servos **MG996R** não percam torque e, ao mesmo tempo, não ocorra *overvoltage* no micro servo da garra (que suporta no máximo **$6\text{ V}$**).
- **Botão físico de Shutdown (Raspberry Pi):** Desligar a Raspberry Pi cortando a energia diretamente pela Chave Geral pode causar travamentos ou corrupção no sistema operacional. Por isso, foi adicionado um botão físico habilitado no kernel da Pi: ao pressioná-lo, a Raspberry executa o desligamento seguro (*shutdown*) e, somente após isso, desliga-se o robô pela Chave Geral.

---

## Hardware Utilizado

- **Alimentação e Distribuição:** Bateria LiPo 3S (Deans / T-Plug), cabo adaptador T-Plug $\rightarrow$ XT60, Placa de Distribuição pré-feita (XT60 + Chave Geral + Fusível $10\text{ A}$ + 5x XT30), 1x **Conversor DC/DC Step-Down Mini 560 5V** e 2x **Conversores DC/DC Buck-Boost (Step-Up/Down) XL6019**
- **Computação e Controle:** **Raspberry Pi 3 Model B** (com **Câmera USB** e **Botão físico de Shutdown**) + **ESP32 DevKit V1 (30 Pinos)**
- **Monitor de Energia:** **INA219** (I2C — Endereço `0x40`)
- **Sensor de Distância (ToF):** **VL53L1X** (I2C — Endereço `0x29`)
- **Unidade Inercial (IMU):** **MPU-6050 6-DOF** (I2C — Endereço `0x68`)
- **Controlador PWM de Servos:** **PCA9685 16 Canais** (I2C — Endereço `0x60`, jumper `A5` fechado)
- **Driver de Motores:** Ponte H Dupla **DRV8833**
- **Atuadores de Locomoção:** 2 Motores DC **LEGO Mindstorms NXT** com Encoders Ópticos integrados
- **Atuadores do Braço e Garra:** 4 Servomotores (3x **MG996R** + 1 micro servo de até $6\text{ V}$)

---

## Passo a Passo de Montagem e Validação

> 📌 **Referência obrigatória:** A pinagem exata de cada GPIO do ESP32 e a ligação de cada módulo estão detalhadas em [**`ESP32 DevKit/pinout.md`**](./ESP32%20DevKit/pinout.md).

### Passo 1 — Regulagem dos Conversores de Tensão (em bancada)
> ⚠️ **Atenção:** **NÃO conecte nenhuma placa, sensor ou motor na saída durante a configuração.** Use somente uma **fonte externa** (ex.: fonte de bancada ajustada em $12\text{ V}$, ou a própria bateria) ligada nos bornes de entrada (`IN+` e `IN-`) e um **multímetro** na saída.

1. **Regulador de `5,0 V` (Mini 560 5V):** Por ser um regulador fixo de $5\text{ V}$, alimente a entrada com $12\text{ V}$ da fonte externa e apenas confira com o multímetro se a saída está estável em $5{,}0\text{ V}$.
2. **Reguladores `XL6019` (Buck-Boost 2 em 1):** Possuem potenciômetro para ajuste da tensão de saída.
   - *Nota:* Devido à característica Buck-Boost (Step-Up e Step-Down), quando a tensão de entrada for menor que a regulada ou durante o ajuste inicial, podem aparecer leituras estranhas no multímetro — não se assuste, continue girando o potenciômetro até estabilizar na tensão desejada.
   - Regule **um XL6019 para `9,0 V`** e reserve-o para os motores **LEGO NXT** (DRV8833).
   - Regule o **segundo XL6019 para `5,9 V`** (abaixo de $6\text{ V}$, mas próximo) para manter boa potência nos **MG996R** sem causar *overvoltage* no micro servo da garra.

### Passo 2 — Montagem e Teste do Barramento I2C (Protoboard + ESP32)
1. Monte a protoboard do barramento I2C seguindo o diagrama em [`ESP32 DevKit/protoboardI2C.jpg`](./ESP32%20DevKit/protoboardI2C.jpg) e as instruções de [`pinout.md`](./ESP32%20DevKit/pinout.md) (4 fios do ESP32 na ordem `VCC, GND, SCL, SDA`).
2. Solde o jumper **`A5`** do PCA9685 para fixar o endereço em **`0x60`**.
3. Utilize os códigos da pasta [`Programação/`](./Programação/) para testar os sensores separadamente:
   - [`scanner.ino`](./Programação/scanner.ino) para confirmar os endereços `0x29`, `0x40`, `0x60` e `0x68`.
   - [`VL53L1X.ino`](./Programação/VL53L1X.ino), [`MPU-6050.ino`](./Programação/MPU-6050.ino), [`INA219.ino`](./Programação/INA219.ino) e [`PCA9685.ino`](./Programação/PCA9685.ino) (usando o regulador de `5,9 V` no borne verde do PCA9685 para testar os servos).

### Passo 3 — Teste da Locomoção (DRV8833 + Regulador de `9 V` + ESP32)
1. Reserve os sensores e monte o teste do **DRV8833** alimentado pelo regulador **XL6019 de `9,0 V`**, conectado ao ESP32 e ao chicote especial dos motores LEGO NXT.
2. **LEMBRE-SE:** ligue um fio conectando o **`GND` do regulador de tensão de `9 V` ao `GND` do ESP32** para garantir um terra (*ground*) comum entre potência e lógica.
3. Grave e rode o [`DRV8833.ino`](./Programação/DRV8833.ino) (veja [`Programação/como-rodar.md`](./Programação/como-rodar.md)) para validar o acionamento PWM e a leitura dos encoders.

### Passo 4 — Teste Integrado no ESP32
Com todos os módulos validados individualmente, junte o barramento I2C (todos os sensores + PCA9685) ao driver DRV8833 no ESP32 e finalize os testes integrados (ex.: [`I2C_preview.ino`](./Programação/I2C_preview.ino) + firmware principal).

### Passo 5 — Configuração Paralela da Raspberry Pi 3B
1. **Botão físico de Shutdown:**
   - Para evitar desligar a Raspberry Pi cortando a energia direto (o que pode corromper o sistema), conecte **qualquer botão de pulso (normalmente aberto — NA)** entre os pinos **GPIO 3 (pino físico 5)** e **GND (pino físico 6)** da Raspberry Pi 3B, sem necessidade de resistor externo.
   - Habilite o suporte nativo do kernel adicionando a linha abaixo no arquivo `/boot/firmware/config.txt` (ou `/boot/config.txt` em versões anteriores do Raspberry Pi OS) e reinicie a placa:
     ```ini
     dtoverlay=gpio-shutdown
     ```
2. **Câmera USB:**
   - Conecte a câmera em uma das portas USB da Raspberry Pi e verifique se ela foi reconhecida pelo sistema (o detalhamento de captura e visão computacional está documentado na pasta de visão):
     ```bash
     ls /dev/video*
     ```
3. **Alimentação pelo Regulador de `5,0 V` e Verificação de Tensão:**
   - Solde/conecte um **conector Micro-USB** na saída do regulador **Mini 560 5V** para alimentar a Raspberry Pi 3B (e conecte o ESP32 em uma porta USB da Pi).
   - A Raspberry Pi 3B possui tolerância de **$\pm 0{,}25\text{ V}$** na linha de $5\text{ V}$. Rode o comando abaixo no terminal da Pi para verificar se há *undervoltage* ou *throttling*:
     ```bash
     vcgencmd get_throttled
     ```
     *(O retorno esperado é `throttled=0x0`; qualquer valor diferente de zero indica que houve queda de tensão ou sobreaquecimento).*

### Passo 6 — Integração Final e Procedimento de Desligamento
1. Conecte a extensão adaptadora **T-Plug $\rightarrow$ XT60** (com o **INA219** em série no positivo) entre a bateria LiPo 3S e a Placa de Distribuição, e ligue os 3 reguladores nas saídas **XT30 #1, #2 e #3**.
2. **Para desligar o robô:** sempre pressione o **Botão de Shutdown** na Raspberry Pi, aguarde o LED de atividade apagar indicando o encerramento completo do sistema operacional, e **somente após isso desligue a Chave Geral**.

---

## Esquemática do Sistema

<p align="center">
  <img src="./esquematicaEletro.jpg" alt="Diagrama esquemático eletrônico do Rover" width="85%">
</p>

> *Nota de transparência: diagrama visual gerado com auxílio de Inteligência Artificial (Gemini Pro) a partir das especificações reais de hardware e pinagem do projeto. Obs.: as setas de `9,0V` e `5,9V` passam visualmente próximas ao bloco do ESP32 apenas por simplificação gráfica — na montagem real, elas alimentam diretamente o DRV8833 e o borne verde do PCA9685, nunca o ESP32.*

---

## Arquitetura do Diretório (`/eletronica`)

```text
📂 eletronica
 ┣ 📂 ESP32 DevKit/
 ┃ ┣ 📜 LEGO MINDSTORMS EV3 Hardware Developer Kit.pdf  # Datasheet oficial de referência dos motores/encoders Lego
 ┃ ┣ 🖼️ padraoCaboNXT.png                               # Pinagem interna do conector RJ12 modificado (NXT)
 ┃ ┣ 🖼️ PCA9685.png                                     # Pinagem e mapa de endereço I2C do PCA9685
 ┃ ┣ 🖼️ pinagemESP32.png                                # Diagrama de referência do ESP32 DevKit (30 pinos)
 ┃ ┣ 🖼️ protoboardI2C.jpg                               # Diagrama da protoboard com o barramento I2C completo
 ┃ ┗ 📜 pinout.md                                       # Documentação detalhada de pinos e módulos
 ┣ 📂 Programação/
 ┃ ┣ 📜 como-rodar.md                                   # Guia de compilação e upload no ESP32 via VS Code (arduino-cli)
 ┃ ┣ 📜 scanner.ino                                     # Diagnóstico de barramento e endereços I2C
 ┃ ┣ 📜 VL53L1X.ino                                     # Teste unitário do sensor de distância a laser (ToF)
 ┃ ┣ 📜 MPU-6050.ino                                    # Teste unitário do acelerômetro e giroscópio (IMU)
 ┃ ┣ 📜 INA219.ino                                      # Teste unitário do sensor de corrente e tensão
 ┃ ┣ 📜 PCA9685.ino                                     # Teste unitário dos servomotores via PCA9685 (0x60)
 ┃ ┣ 📜 I2C_preview.ino                                 # Teste integrado dos sensores no barramento I2C
 ┃ ┗ 📜 DRV8833.ino                                     # Teste da Ponte H com leitura dos encoders Lego NXT
 ┣ 🖼️ esquematicaEletro.jpg                             # Diagrama esquemático de referência da eletrônica
 ┗ 📜 README.md                                         # Visão macro, passo a passo e documentação principal
```

---

## Estrutura de Testes (`Programação/`)

Os códigos na pasta `Programação/` permitem validar cada subsistema de forma isolada antes de rodar o firmware completo do robô:

1. **`scanner.ino`**: Varre o barramento I2C a 100 kHz para confirmar que todos os módulos respondem sem conflito de endereços (`0x29`, `0x40`, `0x60` e `0x68`).
2. **`VL53L1X.ino`**: Valida o sensor a laser VL53L1X em Fast Mode (400 kHz) e modo `Long` com *Timing Budget* de 50 ms.
3. **`MPU-6050.ino`**: Lê os registradores do MPU-6050 (`0x3B` a `0x48` via *burst read* de 14 bytes) em Fast Mode (400 kHz), convertendo para aceleração ($\text{g}$), velocidade angular ($^\circ/\text{s}$) e temperatura ($^\circ\text{C}$).
4. **`INA219.ino`**: Monitora tensão do barramento ($\text{V}$), queda no shunt ($\text{mV}$), corrente total ($\text{mA}$) e potência ($\text{mW}$).
5. **`PCA9685.ino`**: Testa os servomotores conectados ao PCA9685 (`0x60`) a $50\text{ Hz}$ com varredura automática ou ângulo fixo via Monitor Serial.
6. **`I2C_preview.ino`**: Valida a leitura simultânea dos sensores no mesmo barramento I2C.
7. **`DRV8833.ino`**: Executa rampas PWM no driver DRV8833 enquanto contabiliza os pulsos dos encoders ópticos dos motores Lego NXT via interrupções (`IRAM_ATTR`).

---

## Como Executar os Testes

Para compilar e gravar via **VS Code + `arduino-cli`**, siga o passo a passo em [**`Programação/como-rodar.md`**](./Programação/como-rodar.md).

Caso prefira a **Arduino IDE**:
1. Instale o pacote de placas **ESP32 by Espressif Systems**.
2. No Gerenciador de Bibliotecas, instale:
   - `VL53L1X` by **Pololu**
   - `Adafruit INA219` by **Adafruit**
   - `Adafruit PWM Servo Driver Library` by **Adafruit**
3. Abra o `.ino` desejado (confirme se a IDE pedir para criar uma pasta com o mesmo nome), selecione **ESP32 Dev Module**, faça o upload e abra o Monitor Serial em **`115200` baud**.
