# Documentação Completa de Pinagem e Hardware

Este documento detalha o mapeamento físico do **ESP32 DevKit**, as restrições elétricas de cada GPIO e a descrição funcional de todos os terminais dos módulos periféricos utilizados no robô (**INA219**, **MPU-6050**, **VL53L1X**, **DRV8833**, **Motores Lego Mindstorms NXT** e **PCA9685 com 4 Servomotores**).

---

## Diagrama de Referência — ESP32 DevKit

<p align="center">
  <img src="./pinagemESP32.png" alt="Pinagem ESP32 30 Pin DevBoard" width="50%">
</p>

---

## Resumo das Conexões do Projeto

| Subsistema                 | Pino do Componente                            |        GPIO ESP32        |   Pino Físico   | Observação Técnica                                                              |
| :------------------------- | :-------------------------------------------- | :----------------------: | :-------------: | :------------------------------------------------------------------------------ |
| **Barramento I2C**         | `SDA` (VL53L1X + MPU-6050 + INA219 + PCA9685) |       **GPIO 21**        |     Pino 26     | Comunicação de dados I2C (protoboard na ordem `VCC, GND, SCL, SDA`)             |
| **Barramento I2C**         | `SCL` (VL53L1X + MPU-6050 + INA219 + PCA9685) |       **GPIO 22**        |     Pino 29     | Clock do barramento I2C                                                         |
| **Alimentação Protoboard** | `VCC` / `GND` (I2C)                           |      **3.3V / GND**      |  Pinos 16 / 17  | Alimentação lógica $3{,}3\text{ V}$ da protoboard I2C                           |
| **DRV8833 (Ponte H)**      | `IN1` / `IN2`                                 |     **GPIO 12 / 13**     |  Pinos 12 / 13  | Controle PWM e Direção — Motor 1 (A)                                            |
| **DRV8833 (Ponte H)**      | `IN3` / `IN4`                                 |     **GPIO 18 / 19**     |  Pinos 24 / 25  | Controle PWM e Direção — Motor 2 (B)                                            |
| **DRV8833 (Habilitação)**  | `EEP` (`nSLEEP`)                              |       **GPIO 14**        |     Pino 11     | Mantido em `HIGH` via software para evitar modo *sleep* ou oscilação            |
| **Encoders NXT (Sinal A)** | `Canal A` (Fases 1 e 2)                       |     **GPIO 34 / 35**     |   Pinos 4 / 5   | _Input-only_, leitura em quadratura via Interrupção (`RISING`)                  |
| **Encoders NXT (Sinal B)** | `Canal B` (Fases 1 e 2)                       |     **GPIO 36 / 39**     |   Pinos 2 / 3   | _Input-only_, leitura em quadratura via Interrupção (`RISING`)                  |
| **Encoders NXT (Alim.)**   | `VCC` / `GND` (Lógica Aux.)                   |     **GPIO 32 / 33**     |   Pinos 6 / 7   | Sequência do conector: `GPIO 32 = HIGH` (`VCC`), `GPIO 33 = LOW` (`GND`)        |
| **Servomotores (4x)**      | `PWM` (Canais `0, 1, 14, 15` no PCA9685)      | **I2C (`GPIO 21 / 22`)** | Endereço `0x60` | Controlados pelo PCA9685 (`V+` externo em $5{,}9\text{ V}$). GPIOs 25–27 livres |

---

## Mapeamento Completo da Placa (Planilha de Alocação)

A tabela abaixo reflete o espelho físico da placa ESP32 DevKit, lado a lado, restrições de hardware e a alocação atual do projeto:

| Pino Esq. |   Nome    |      Uso no Projeto      |   Observação (Esquerda)   |   Observação (Direita)    |   Uso no Projeto    |   Nome    | Pino Dir. |
| :-------: | :-------: | :----------------------: | :-----------------------: | :-----------------------: | :-----------------: | :-------: | :-------: |
|   **1**   |   `EN`    |            —             |         _Enable_          |             —             |          —          | `GPIO 23` |  **30**   |
|   **2**   | `GPIO 36` |   **Encoder B (Ch1)**    |       _Input Only_        |     Padrão I2C _SCL_      |     **I2C SCL**     | `GPIO 22` |  **29**   |
|   **3**   | `GPIO 39` |   **Encoder B (Ch2)**    |       _Input Only_        |             —             |          —          | `GPIO 1`  |  **28**   |
|   **4**   | `GPIO 34` |   **Encoder A (Ch1)**    |       _Input Only_        |             —             |          —          | `GPIO 3`  |  **27**   |
|   **5**   | `GPIO 35` |   **Encoder A (Ch2)**    |       _Input Only_        |      Padrão I2C SDA       |     **I2C SDA**     | `GPIO 21` |  **26**   |
|   **6**   | `GPIO 32` | **VCC Encoder (`HIGH`)** |         _Output_          | Controle _PWM_ da rotação |  **Motor 2 (IN4)**  | `GPIO 19` |  **25**   |
|   **7**   | `GPIO 33` | **GND Encoder (`LOW`)**  |         _Output_          | Sentido de Rotação _1/0_  |  **Motor 2 (IN3)**  | `GPIO 18` |  **24**   |
|   **8**   | `GPIO 25` |            —             |    Livre (via PCA9685)    |             —             |          —          | `GPIO 5`  |  **23**   |
|   **9**   | `GPIO 26` |            —             |    Livre (via PCA9685)    |             —             |          —          | `GPIO 17` |  **22**   |
|  **10**   | `GPIO 27` |            —             |    Livre (via PCA9685)    |             —             |          —          | `GPIO 16` |  **21**   |
|  **11**   | `GPIO 14` | **DRV8833 `EEP/nSLEEP`** |    Mantido em `HIGH`      |             —             |          —          | `GPIO 4`  |  **20**   |
|  **12**   | `GPIO 12` |    **Motor 1 (IN1)**     | Sentido de Rotação _1/0_  |             —             |          —          | `GPIO 2`  |  **19**   |
|  **13**   | `GPIO 13` |    **Motor 1 (IN2)**     | Controle _PWM_ da rotação |             —             |          —          | `GPIO 15` |  **18**   |
|  **14**   |   `GND`   |            —             |   Pino _GND_ principal    |       Pino de terra       |    **Terra I2C**    |   `GND`   |  **17**   |
|  **15**   |   `VIN`   |            —             |  Alimentado via USB (Pi)  |   Saída regulada $3.3V$   | **Alimentação I2C** |  `3.3V`   |  **16**   |

---

## Protoboard do Barramento I2C

<p align="center">
  <img src="./protoboardI2C.jpg" alt="Diagrama da Protoboard I2C (VL53L1X, INA219, MPU-6050 e PCA9685)" width="65%">
</p>

Do ESP32 saem **apenas 4 fios** para a protoboard I2C, na seguinte ordem: **`VCC` (`3.3V`), `GND`, `SCL` (`GPIO 22`), `SDA` (`GPIO 21`)**.

Nessa protoboard ficam conectados em paralelo os 4 módulos I2C:

- **VL53L1X** (`0x29`) — com `XSHUT` curto-circuitado ao `VCC`.
- **INA219** (`0x40`) — apenas lógica (`VCC, GND, SCL, SDA`); `VIN+` e `VIN-` **não** passam pela protoboard.
- **PCA9685** (`0x60`) — apenas lógica lateral (`VCC, GND, SCL, SDA`); potência `V+` dos servos **não** passa pela protoboard.
- **MPU-6050** (`0x68`) — com `AD0` curto-circuitado ao `GND`.

---

## Dicionário de Pinos e Detalhamento por Componente

Abaixo está a explicação de **todos os pinos presentes em cada módulo**, sua função eletrônica e como eles estão configurados no nosso hardware.

---

### 1. Monitor de Corrente e Tensão — INA219

O **INA219** é um monitor de derivação de corrente (_shunt_) e tensão compatível com I2C. Ele mede a queda de tensão em um resistor shunt interno para calcular a corrente consumida, além de medir a tensão total da bateria. O módulo possui **6 pinos**:

- **`VCC`**: Entrada de alimentação lógica do módulo ($3.0V$ a $5.5V$).
- **`GND`**: Referência de terra lógica.
- **`SCL` (Serial Clock Line)**: Linha de sinal de clock do barramento I2C principal.
- **`SDA` (Serial Data Line)**: Linha bidirecional de dados do barramento I2C principal.
- **`VIN+`**: Conectado ao terminal positivo vindo da bateria.
- **`VIN-`**: Conectado ao positivo que vai para a placa de distribuição. A corrente flui do `VIN+` para o `VIN-` passando pelo resistor shunt.

#### O que é usado no projeto (INA219):

| Pino do Módulo |  Status   |  Conexão no ESP32 / Robô  | Justificativa no Projeto                                                                      |
| :------------: | :-------: | :-----------------------: | :-------------------------------------------------------------------------------------------- |
|     `VCC`      | **Usado** |    `3.3V` (Protoboard)    | Alimentação lógica do I2C.                                                                    |
|     `GND`      | **Usado** |    `GND` (Protoboard)     | Terra comum no barramento I2C.                                                                |
|     `SCL`      | **Usado** |  `GPIO 22` (Protoboard)   | Clock da comunicação I2C, compartilhado com VL53L1X, MPU-6050 e PCA9685.                      |
|     `SDA`      | **Usado** |  `GPIO 21` (Protoboard)   | Tráfego de dados no endereço padrão (`0x40`).                                                 |
|     `VIN+`     | **Usado** |  Fio positivo da Bateria  | Ligado em série no cabo adaptador T-Plug $\rightarrow$ XT60 (antes da placa de distribuição). |
|     `VIN-`     | **Usado** | Positivo do conector XT60 | Não passa pela protoboard para evitar que toda a corrente e tensão da bateria passem nela.    |

> 💡 **Observação sobre o Resistor Shunt (`R100`):** O módulo foi mantido com o resistor shunt original **`R100` ($0{,}1\,\Omega$)**, que limita a leitura máxima a $3{,}2\text{ A}$ (satura antes caso os motores/servos puxem picos maiores). Para medir correntes maiores sem saturar, deve-se **diminuir** a resistência equivalente — substituindo o `R100` por um **`R050` ($0{,}05\,\Omega$)** ou soldando **outro `R100` em paralelo** por cima do original (dobrando a faixa para $6{,}4\text{ A}$).

---

### 2. Sensor de Distância a Laser (ToF) — VL53L1X

O **VL53L1X** é um sensor _Time-of-Flight_ (Tempo de Voo) que mede a distância absoluta até o alvo independentemente da cor, calculando o tempo que fótons de um laser infravermelho levam para ir e voltar. O módulo possui **6 pinos**:

- **`VIN` (ou `VCC`)**: Entrada de alimentação principal ($2.6V$ a $5.5V$) em módulos com regulador onboard.
- **`GND`**: Referência de terra.
- **`SCL` (Serial Clock Line)**: Linha de sinal de clock do barramento I2C principal.
- **`SDA` (Serial Data Line)**: Linha bidirecional de dados do barramento I2C principal.
- **`XSHUT` (Shutdown / Reset)**: Pino de desligamento e reset de hardware (ativo em `LOW`). Necessário em `HIGH` para o sensor ficar ativo no barramento I2C.
- **`GPIO1` (Interrupt Output)**: Saída de interrupção programável (coletor aberto) que avisa quando uma nova medição terminou.

#### O que é usado no projeto (VL53L1X):

| Pino do Módulo    |   Status    | Conexão no ESP32 / Protoboard | Justificativa no Projeto                                                                       |
| :---------------- | :---------: | :---------------------------: | :--------------------------------------------------------------------------------------------- |
| **`VIN` / `VCC`** |  **Usado**  |      `3.3V` (Protoboard)      | Alimentação em $3.3V$ compatível com a lógica do ESP32.                                        |
| **`GND`**         |  **Usado**  |      `GND` (Protoboard)       | Terra comum do barramento.                                                                     |
| **`SDA`**         |  **Usado**  |    `GPIO 21` (Protoboard)     | Comunicação de dados I2C no endereço padrão **`0x29`**.                                        |
| **`SCL`**         |  **Usado**  |    `GPIO 22` (Protoboard)     | Clock I2C.                                                                                     |
| **`XSHUT`**       |  **Usado**  |  Curto-circuitado com `VCC`   | Garante que o sensor permaneça sempre habilitado sem depender de pino extra do ESP32.          |
| **`GPIO1`**       | _Não usado_ |        _Desconectado_         | Não há necessidade de discretizar a leitura do sensor por interrupção; opera em modo contínuo. |

---

### 3. Unidade de Medida Inercial (IMU) — MPU-6050 (GY-521)

O módulo **GY-521 (MPU-6050)** combina um acelerômetro de 3 eixos e um giroscópio de 3 eixos com um processador interno chamado DMP (_Digital Motion Processor_). Ele possui **8 pinos**:

- **`VCC`**: Entrada de alimentação do módulo ($3.3V$ a $5V$).
- **`GND`**: Referência de terra comum com o microcontrolador.
- **`SCL` (Serial Clock Line)**: Linha de sinal de clock do barramento I2C principal.
- **`SDA` (Serial Data Line)**: Linha bidirecional de dados do barramento I2C principal.
- **`XDA` (Auxiliary Serial Data)**: Linha de dados do barramento I2C _auxiliar_ para conectar um magnetômetro externo.
- **`XCL` (Auxiliary Serial Clock)**: Linha de clock do barramento I2C _auxiliar_.
- **`AD0` (Address Select Pin)**: Pino de seleção do endereço I2C (`LOW` = **`0x68`**, `HIGH` = **`0x69`**).
- **`INT` (Interrupt Output)**: Pino de saída de interrupção de hardware (_Data Ready_, FIFO, etc.).

#### O que é usado no projeto (MPU-6050):

| Pino do Módulo    |   Status    | Conexão no ESP32 / Protoboard | Justificativa no Projeto                                                 |
| :---------------- | :---------: | :---------------------------: | :----------------------------------------------------------------------- |
| **`VCC`**         |  **Usado**  |      `3.3V` (Protoboard)      | Alimenta o módulo em $3.3V$.                                             |
| **`GND`**         |  **Usado**  |      `GND` (Protoboard)       | Referência de terra comum do circuito.                                   |
| **`SCL`**         |  **Usado**  |    `GPIO 22` (Protoboard)     | Compartilhado no barramento I2C.                                         |
| **`SDA`**         |  **Usado**  |    `GPIO 21` (Protoboard)     | Tráfego de dados através do endereço `0x68`.                             |
| **`AD0`**         |  **Usado**  |  Curto-circuitado com `GND`   | Garante nível lógico `LOW` fixo no endereço **`0x68`**.                  |
| **`XDA` / `XCL`** | _Não usado_ |        _Desconectados_        | Não há outro sensor/magnetômetro conectado em paralelo ao MPU.           |
| **`INT`**         | _Não usado_ |        _Desconectado_         | Não precisa da resposta de interrupção/erro do MPU; leitura via polling. |

---

### 4. Driver de Motores (Ponte H Dupla) — DRV8833

O **DRV8833** é um driver de ponte H dupla baseado em MOSFETs de baixa resistência interna, capaz de controlar até 2 motores DC independentemente com corrente contínua de até $1.2A$ por canal (picos de $2A$). O módulo possui **12 terminais**:

- **`VCC`**: Tensão de alimentação dos motores ($2.7V$ a $10.8V$).
- **`GND`**: Terra comum entre o regulador e a lógica do ESP32.
- **`IN1` e `IN2`**: Entradas lógicas de controle da Ponte H do **Motor 1 (A)**.
- **`IN3` e `IN4`**: Entradas lógicas de controle da Ponte H do **Motor 2 (B)**.
- **`OUT1` e `OUT2`**: Saídas conectadas diretamente aos terminais do **Motor 1 (A)**.
- **`OUT3` e `OUT4`**: Saídas conectadas diretamente aos terminais do **Motor 2 (B)**.
- **`EEP` (`nSLEEP`)**: Pino de habilitação do driver. Em `LOW`, coloca o chip em modo _Sleep_; em `HIGH`, mantém as pontes H ativas.
- **`ULT` (`nFAULT`)**: Saída de diagnóstico de falha (ativo em `LOW`).

#### Tabela Verdade de Controle (DRV8833)

|    `IN1`     |    `IN2`     | Comportamento da Saída (`OUT1` / `OUT2`)                                       |
| :----------: | :----------: | :----------------------------------------------------------------------------- |
| `LOW` ($0$)  | `LOW` ($0$)  | **Solto:** Saídas em alta impedância ($Z$), deixa os motores em inércia.       |
| `HIGH` ($1$) | `LOW` ($0$)  | **Giro Direto:** Corrente flui de `OUT1` $\rightarrow$ `OUT2`.                 |
| `LOW` ($0$)  | `HIGH` ($1$) | **Giro Reverso:** Corrente flui de `OUT2` $\rightarrow$ `OUT1`.                |
| `HIGH` ($1$) | `HIGH` ($1$) | **Brake:** Ambos os terminais do motor são curto-circuitados, freando o rotor. |

> ⚠️ **Nota sobre PWM em `Slow Decay` (como usado no código `DRV8833.ino`):**
> Quando mantemos `IN2 = HIGH` fixo e aplicamos `analogWrite(IN1, velocidade)`, o ciclo ativo em `HIGH` aplica freio e o ciclo em `LOW` aplica tensão reversa. Portanto, com `IN2 = HIGH`, um valor de PWM `0` resulta em velocidade máxima e `255` resulta no motor parado/freado.

#### O que é usado no projeto (DRV8833):

|    Pino do Módulo    |   Status    |  Conexão no ESP32 / Robô   | Justificativa no Projeto                                                       |
| :------------------: | :---------: | :------------------------: | :----------------------------------------------------------------------------- |
|  **`VCC` / `GND`**   |  **Usado**  | Regulador Buck **`9,0 V`** | Alimentação dos motores LEGO NXT e terra comum com o ESP32.                    |
|  **`IN1` / `IN2`**   |  **Usado**  |       `GPIO 12 / 13`       | Controle de velocidade PWM e sentido do **Motor 1 (A)**.                       |
|  **`IN3` / `IN4`**   |  **Usado**  |       `GPIO 18 / 19`       | Controle de velocidade PWM e sentido do **Motor 2 (B)**.                       |
| **`OUT1`...`OUT4`**  |  **Usado**  | Fio especial (motores NXT) | Alimentam os dois motores Lego Mindstorms NXT.                                 |
| **`EEP` (`nSLEEP`)** |  **Usado**  |     `GPIO 14` (`HIGH`)     | Mantido ativamente em `HIGH` pelo ESP32; deixá-lo flutuante pode causar oscilações na performance. |
| **`ULT` (`nFAULT`)** | _Não usado_ |       _Desconectado_       | Alerta de falhas térmicas e de sobrecorrente.                                  |

---

### 5. Sistema de Locomoção — Lego Mindstorms NXT (com Encoder Óptico)

Os motores do **Lego Mindstorms NXT** utilizam um conector proprietário de 6 vias (RJ12 modificado com trava lateral deslocada) que integra tanto a alimentação de potência do motor DC com caixa de redução planetária quanto um **encoder óptico incremental em quadratura** de alta precisão ($360\text{ pulsos por rotação}$ no eixo de saída, ou $720\text{ bordas}$ contando ambas as fases).

Os **6 fios do cabo Lego NXT** possuem o seguinte padrão oficial de cores e funções:

<p align="center">
  <img src="./padraoCaboNXT.png" alt="Padrão interno do cabo RJ12 usado pelo NXT" width="50%">
</p>

1. **Pino 1 | Fio Branco (`MA`):** Primeiro terminal do motor DC (tensão nominal de $9V$).
2. **Pino 2 | Fio Preto (`MB`):** Segundo terminal do motor DC. Inverter a polaridade entre os fios Branco e Preto inverte o sentido de rotação.
3. **Pino 3 | Fio Vermelho (`GND`):** Terra comum para o sensor óptico e placa interna.
4. **Pino 4 | Fio Verde (`VCC`):** Alimentação lógica ($4.3V$ a $5V$) do circuito do encoder óptico interno.
5. **Pino 5 | Fio Amarelo (`DIG0`):** Saída digital do canal A do encoder óptico (onda quadrada).
6. **Pino 6 | Fio Azul (`DIG1`):** Saída digital do canal B do encoder óptico com uma defasagem física de _90º_ em relação ao fio amarelo.

> Créditos ao dado das cores dos fios para: https://github.com/RBinsonB/LEGO_NXT_myRIO/blob/master/README.md

#### O que é usado no projeto (Chicote Especial — Motores e Encoders NXT):

Para o projeto atual, foi construído um **fio especial que junta 2 conectores RJ12** em um único chicote:

- **4 fios dedicados** para a potência dos 2 motores (ligados às saídas `OUT1..OUT4` do DRV8833).
- **6 pinos sequenciais** para os encoders e sua alimentação lógica (originalmente pensados para encaixar em sequência num Arduino, mas ligados diretamente na sequência **`GPIO 36, 39, 34, 35, 32, 33`** do ESP32).

| Fio / Pino NXT    |  Status   |   Conexão no Hardware   | Justificativa no Projeto                                                                                              |
| :---------------- | :-------: | :---------------------: | :-------------------------------------------------------------------------------------------------------------------- |
| **Alimentação**   | **Usado** | Saídas `OUT` do DRV8833 | Recebem a potência modulada por PWM ($9{,}0\text{ V}$) diretamente da Ponte H.                                        |
| **Encoder A**     | **Usado** |     `GPIO 34 / 35`      | Conectados às portas _Input-Only_ do ESP32 com interrupção externa (`attachInterrupt`) na borda de subida (`RISING`). |
| **Encoder B**     | **Usado** |     `GPIO 36 / 39`      | Conectados às portas _Input-Only_ do ESP32 com interrupção externa (`attachInterrupt`) na borda de subida (`RISING`). |
| **`VCC` Encoder** | **Usado** |   `GPIO 32` (`HIGH`)    | Fornece alimentação lógica de $3.3V$ via software (`digitalWrite(32, HIGH)`) para os circuitos ópticos dos encoders.  |
| **`GND` Encoder** | **Usado** |    `GPIO 33` (`LOW`)    | Fornece referência de terra via software (`digitalWrite(33, LOW)`).                                                   |

> ⚠️ **Atenção Crítica às GPIOs 34, 35, 36 e 39 do ESP32:**
> Estes 4 pinos pertencem ao bloco de entrada pura (_GPIs_) do ESP32. Eles não possuem circuitos de saída que gerem capacitância parasita, **porém NÃO possuem resistores de pull-up ou pull-down internos (`INPUT_PULLUP` não tem efeito neles)**. Como o encoder do Lego NXT possui saída ativa interna, o sinal funciona diretamente; caso haja ruído eletromagnético dos motores, recomenda-se adicionar resistores externos de $10\text{ k}\Omega$ entre os fios Amarelo/Azul e o $3.3\text{ V}$.

---

### 6. Controlador PWM 16 Canais I2C — PCA9685 (4 Servomotores)

O **PCA9685** é um gerador PWM dedicado de 16 canais com resolução de 12 bits controlado via barramento I2C. A utilização deste módulo no projeto retira a carga de processamento do ESP32 para geração de sinais PWM de $50\text{ Hz}$, além de liberar as GPIOs 25, 26 e 27, centralizando o controle do braço e da garra (3x **MG996R** + 1 servo de até $6\text{ V}$) no barramento I2C.

<p align="center">
  <img src="./PCA9685.png" alt="Módulo PCA9685 - Pinagem e Conexões" width="60%">
</p>

#### Alteração de Endereço I2C (_solder bridge_)

Por padrão de fábrica, o PCA9685 vem no endereço `0x40`, o que **causa conflito** com o monitor de corrente INA219.
Para solucionar isso no hardware, foi feita uma **solda curto-circuitando o pad `A5`**.
Olhando a imagem acima com o borne de parafuso verde voltado para cima, os pads de endereço ficam no canto superior direito (`A0, A1, A2, A3, A4, A5`, da direita para a esquerda). Ao soldar o `A5`, somamos `+0x20` ao endereço base, mudando o módulo definitivamente para **`0x60`**.

#### Conexões Físicas do Módulo (Lógica e Potência):

| Pino do Módulo PCA9685     |   Status    |          Conexão no Hardware           | Justificativa / Função no Projeto                                                                                         |
| :------------------------- | :---------: | :------------------------------------: | :------------------------------------------------------------------------------------------------------------------------ |
| **`VCC` (Pino Lateral)**   |  **Usado**  |          `3.3V` (Protoboard)           | Alimentação exclusiva do chip lógico PCA9685 e nivelamento do I2C.                                                        |
| **`GND` (Pino Lateral)**   |  **Usado**  |           `GND` (Protoboard)           | Referência de terra comum da lógica e do barramento I2C.                                                                  |
| **`SDA`**                  |  **Usado**  |         `GPIO 21` (Protoboard)         | Linha de dados I2C (respondendo no endereço `0x60`).                                                                      |
| **`SCL`**                  |  **Usado**  |         `GPIO 22` (Protoboard)         | Linha de clock I2C compartilhada.                                                                                         |
| **`V+` (Pino Lateral)**    | _Não usado_ |             _Desconectado_             | Não passa pela protoboard para evitar que a corrente dos servos sobrecarregue os trilhos lógicos.                         |
| **`OE` (Output Enable)**   | _Não usado_ |             _Desconectado_             | Possui pull-down interno; mantém a placa sempre ativa sem necessidade de travamento/desligamento externo dos servos.      |
| **`V+` (Borne Verde)**     |  **Usado**  |       Regulador Buck **`5,9 V`**       | Entrada de **POTÊNCIA** exclusiva para os 4 servos (limitada a $5{,}9\text{ V}$ pelo servo que suporta até $6\text{ V}$). |
| **Canais `0, 1, 14 e 15`** |  **Usado**  | 4 Servos (3x MG996R + 1x $6\text{ V}$) | Controle individual de ângulo para os 4 atuadores do braço e da garra.                                                    |

#### Mapeamento dos 4 Servos nos Canais do PCA9685

| Canal no PCA9685 | Servo no Firmware | Modelo          | Função Mecânica no Robô                                                    |
| :--------------: | :---------------: | :-------------- | :------------------------------------------------------------------------- |
|      **`0`**     |    **Servo 2**    | `MG996R`        | Move o braço para **frente e para trás**                                   |
|      **`1`**     |    **Servo 1**    | `MG996R`        | **Gira a base** do braço                                                   |
|     **`14`**     |    **Servo 3**    | Micro servo 6 V | **Garra** (abre e fecha; limita o regulador de potência a **$5{,}9\text{ V}$**) |
|     **`15`**     |    **Servo 4**    | `MG996R`        | **Sobe e desce** a garra                                                   |

> 💡 **Observação sobre cabos extensores:** Para os servos da base e do braço (canais `0`, `1` e `15`) não há necessidade obrigatória de extensores (embora sejam recomendados para folga mecânica). Já para o servo da **garra** (canal `14`), o uso de extensor é **necessário** devido ao tamanho e alcance da própria garra.

#### Orientação do Conector dos Servos (MG996R)

Nos 16 canais da placa (colunas de 3 pinos numeradas de `0` a `15`), o plugue fêmea de cada servo motor deve ser encaixado na seguinte orientação (com a placa deitada e o borne de alimentação apontando para baixo):

1. **Pino Inferior (Preto - GND):** Recebe o fio **Marrom** (Terra) do servo (mais próximo da borda externa da placa).
2. **Pino Central (Vermelho - V+):** Recebe o fio **Vermelho** (Potência) do servo.
3. **Pino Superior (Amarelo - PWM):** Recebe o fio **Laranja** (Sinal) do servo (mais próximo ao chip preto no centro da placa).
