# firmware — ESP32 do robô (rodas, braço/garra e sensores)

Um firmware só para toda a eletrônica do ESP32. Ele recebe do Pi a velocidade (v, w) e comandos de texto, e devolve telemetria. **Tudo o que se calibra muda com o robô ligado**, pela página do Pi ou por texto, e fica salvo na flash do ESP32. Não precisa recompilar para calibrar.

```
Pi (painel_robo.py, robo_agente.py ou seguir_tag.py) --CMD_VEL / MODE / TEXTO pela USB--> ESP32
ESP32: rodas (malha aberta ou PI por roda) -> DRV8833 -> motores NXT
       4 servos -> PCA9685 (0x60; canal de cada um = parametro s<N>_canal, padrao 1, 2, 14, 15) e, os 3 primeiros,
       tambem nos GPIO 25/26/27; qual deles e a garra = parametro garra_servo
       INA219 (bateria), MPU-6050 (rumo), ToF VL53L1X ou VL53L0X (pelo ID): todos opcionais, achados sozinhos
ESP32 --TELEMETRIA 50 Hz / STATUS 5 Hz / RESPOSTA (texto)--> Pi
```

| Arquivo | Papel |
|---|---|
| `esp32_locomocao/config.h` | O que é **fixo**: pinos, endereços I2C, canais dos servos. Mudou a fiação? Mude aqui e grave. |
| `esp32_locomocao/parametros.h` | O que se **calibra** (64 parâmetros): nome, padrão, faixa e explicação de cada um. |
| `esp32_locomocao/esp32_locomocao.ino` | Programa principal: motores, encoders, servos, sensores, comandos de texto, protocolo e watchdog. |
| `esp32_locomocao/sensores.h` | PCA9685, INA219, MPU-6050 e VL53L0X, sem bibliotecas externas além do VL53L0X. |
| `esp32_locomocao/VL53L0X.*`, `VL53L1X.*` | Bibliotecas Pololu VL53L0X e VL53L1X 1.3.1 copiadas para a pasta (licenças em `LICENSE_*.txt`), então não precisa instalar nada. O firmware escolhe pelo ID do sensor; o do robô é um **VL53L1X**. |
| `esp32_locomocao/protocolo.h` | Protocolo binário, igual ao `controle/protocolo_esp32.py`. |
| `esp32_locomocao/controle_roda.h` | Cinemática diferencial, PI da roda e medidor de velocidade. |
| `teste_host/rodar_testes.sh` | Testes no computador, sem ESP32: protocolo C++↔Python, PI contra o modelo do motor e tabela de parâmetros. |

## Gravar

```bash
firmware/gravar_esp32.sh --via-pi 192.168.1.70            # ESP32 no USB do Pi: compila no Mac e grava pelo Pi
firmware/gravar_esp32.sh                                  # ESP32 no USB do Mac
firmware/gravar_esp32.sh --via-pi 192.168.1.70 --monitor  # grava e abre o terminal de texto (460800)
```

Na Arduino IDE também funciona: placa **ESP32 Dev Module**, abrir `esp32_locomocao/esp32_locomocao.ino`. Não precisa de biblioteca nenhuma.

## Testar e calibrar: a página do Pi

```bash
controle/painel.sh 192.168.1.70     # no Mac: sobe tudo no Pi e abre http://192.168.1.70:8090
```

Na página: câmera, **dirigir** (WASD/setas ou botões, com homem-morto), **braço e garra** (cada servo com slider, ±1/±10 e marcar mín/máx/repouso) e **rodas** (teste de cada motor, sentido, encoders e ganhos). A aba **Todos os parâmetros** mostra a tabela completa e tem o terminal de texto. "Salvar no ESP32" grava na flash. Sem o robô, para ver a página: `python3 controle/painel_robo.py --simulado` e abrir `http://localhost:8090`.

### Roteiro do primeiro teste (robô SUSPENSO, rodas no ar)

1. Gravar: `firmware/gravar_esp32.sh --via-pi IP`. Depois `controle/painel.sh IP`.
2. Cabeçalho da página: o **I2C** mostra quem respondeu (PCA, INA, MPU, ToF). Se faltar algum, clique **scan I2C** no terminal: ele lista os endereços encontrados. Esperados: 0x29 ToF, 0x40 INA219, 0x60 PCA9685, 0x68 MPU-6050. PCA9685 em 0x40 com o INA219 desligado? Mude `pca_end` para 64.
3. **Rodas** (aba Rodas):
   1. Clique **Motor A +** e veja qual roda girou e para onde. Marque qual motor é a roda **esquerda** e, se com `+` ela foi para trás, **inverter A**. Faça o mesmo com o B.
   2. **Calibrar encoders**: gira A e B para frente e acerta o sinal de cada encoder sozinho. Se responder "sem sinal", o encoder não está chegando: confira os fios 34/35 e 36/39, e o VCC no GPIO 32.
   3. **Zerar encoders**, gire uma roda **1 volta** à mão e clique **usar A** ou **usar B**. Isso grava o `cpr` (esperado ~720).
   4. **LIGAR MOTORES** e dirija devagar (velocidade 20–30%). Se o robô puxar para um lado, ajuste **ganho A/B**. Se a roda só chia em baixa velocidade, aumente a **zona_morta**.
   5. Com os dois encoders funcionando, troque para **PI**. Se ficar ruim, volte para malha aberta: ela não depende do encoder.
4. **Braço e garra** (aba Braço): para cada servo, **Liberar 0–180** e mova com **±1/±10** até o limite seguro da mecânica. Depois **Marcar mín** e **Marcar máx**, e **Marcar repouso** na posição de descanso. Na garra, também **Marcar aberta/fechada**. Os servos começam soltos e só recebem pulso no primeiro comando, que leva o servo direto para o ângulo pedido; depois disso ele anda com a velocidade `sN_vel`.
5. **Salvar no ESP32**. Depois, **Exportar valores** e mande os números para o repo: eles viram o padrão no `parametros.h`, e um ESP32 novo já nasce calibrado.

### Pelo terminal de texto (sem página)

Monitor Serial a **460800** com "Nova linha" (ou o terminal da página). `ajuda` lista tudo:

| Comando | Faz |
|---|---|
| `info` · `scan` · `tel` | estado geral · endereços I2C · uma linha de telemetria |
| `params [prefixo]` · `p NOME [VALOR]` | lista · lê/muda um parâmetro (vale na hora) |
| `salvar` · `padrao` | grava na flash · volta ao padrão do firmware (na RAM) |
| `servo N GRAUS` · `servo N off` · `servos on/off` · `repouso` | servo N = 1..4 (canal `sN_canal` do PCA9685); sempre limitado a `sN_min..sN_max` |
| `garra abrir/fechar` · `braco G1 G2 [G3 G4]` | servo `garra_servo` em `garra_aberta/fechada` · vários de uma vez |
| `i2c END REG [N]` · `i2c16 END REG [N]` | lê registrador cru (diagnóstico) |
| `pca` | lê do PCA9685 o pulso que cada canal está mandando (µs e graus) ou "sem pulso": separa problema de software de problema de fio/servo |
| `marcar N min/max/rep/aberta/fechada` | grava a posição **atual** do servo N como limite/repouso |
| `motor a/b PWM [SEG]` | teste de motor, PWM -1..1, até 5 s (liga a ponte sozinho; não precisa de MODE) |
| `calib_enc` · `zerar` · `parar` | acerta o sinal dos encoders · zera encoders e rumo · para tudo |
| `calib_imu` | robô **no chão**: gira para a esquerda (roda direita +0,5 por 1 s) e acerta o sinal do giroscópio (`imu_inv`). Os motores precisam estar no sentido certo antes. Depois, `salvar` |

## Comportamento

- **Ponte H** começa desligada (nSLEEP baixo). Só liga em `MODE` AUTÔNOMO/MANUAL ou durante um teste de motor. Em ESPERA, o `CMD_VEL` é ignorado.
- **Watchdog**: `watchdog` ms (250) sem quadro válido → zera, desliga a ponte e vai para ESPERA (falha bit 0). Quem comanda reenvia o `MODE` a cada 1 s.
- **Rodas**: `malha = 0` (padrão), **malha aberta**: PWM = ganho × velocidade da roda / `k_planta`, com rampa e zona morta. Funciona sem encoder. `malha = 1`: PI por roda a 100 Hz (`u = ff·(ref + τ·dref/dt)/K + Kp·e + Ki·∫e`, rampa, anti-windup). Os dois são limitados a `duty_max`.
- **Inverter um motor também inverte o encoder dele**: a relação física entre motor e encoder não muda, só o que chamamos de frente. Assim o PI continua com realimentação negativa.
- **Manter o rumo** (`rumo_malha = 1`, padrão; precisa do MPU-6050): o rumo desejado anda junto com o comando (`ref += w·dt`) e o erro entre ele e o giroscópio corrige o `w` antes da cinemática. Andando reto (`|w| < 0,05 rad/s`), é um PI (`rumo_kp`, `rumo_ki`; a correção vai até `rumo_corr` rad/s): o integral aprende quanto um motor é mais fraco, e o robô segue reto. Em curva, o erro fica limitado a 3° e o integral congela, para o robô não passar do ângulo ao parar. Parado (`v = w = 0`), a correção desliga e zera. Se o erro andando reto ficar 1,5 s preso em `rumo_erro` graus, a correção desliga até o robô parar e o ESP32 avisa no terminal. As causas prováveis são `imu_inv` errado (realimentação positiva: rode `calib_imu`) ou roda presa. Vale para tudo: painel, operador e seguidor. Para desligar: `p rumo_malha 0`.
- **Giroscópio**: o bias é medido no boot (robô parado) e depois acompanha a deriva devagar (~10 s) sempre que o robô está parado sem comando.
- **Servos**: soltos até o primeiro comando (ou `servo_boot = 1` para ir ao repouso ao ligar). Movimento com velocidade máxima `sN_vel` graus/s. **Não soltam no watchdog**, porque soltar derruba o braço; `servos off` solta.
- **Sensores**: quem não responde fica ausente (falha bit 3) e o firmware tenta achar de novo a cada 2 s, só com o robô parado. Bateria vem do INA219, com aviso em `bat_min`. O rumo é o giro Z do MPU-6050 integrado, calibrado no boot com o robô parado. O ToF é lido sem esperar, a cada medida nova (~30 Hz).
- **Protocolo**: `CMD_VEL`, `MODE`, `HEARTBEAT` e `TEXTO` (Pi → ESP32). `TELEMETRIA` 20 bytes a 50 Hz, `STATUS` 21 bytes a 5 Hz e `RESPOSTA` em texto (ESP32 → Pi). Formatos no topo de `controle/protocolo_esp32.py`. Linhas de texto digitadas também valem quando o Pi não está mandando quadros (Monitor Serial).

## Testes

| Teste | Resultado (08/12/2026) |
|---|---|
| `teste_host/rodar_testes.sh`: protocolo C++↔Python (CMD_VEL, MODE, TEXTO, TELEMETRIA, STATUS, quadro partido, CRC errado) | ok |
| PI contra a planta do relatório (K 17,8, τ 0,10 s), ±8 rad/s, motor 33% mais fraco / 35% mais forte | 95% em 0,21 s, sobressinal 0,1% (1,6% / 14,5%), erro < 0,1% |
| Tabela de parâmetros: nomes ≤ 15 letras (NVS), faixas, nenhum campo sem parâmetro, inverter motor inverte encoder | ok (59 parâmetros; 64 desde 11/12, não rodado: sem compilador C++ no Mac) |
| Manter o rumo (`teste_controle.cpp`, modelo com a roda esquerda 20% mais fraca; conferido com o mesmo modelo em Python, porque o compilador C++ do Mac estava quebrado em 11/12) | andar reto 5 s: 70° de desvio sem o giroscópio, 0,1° com ele; girar 90°: para em 92°; curva de 28,6°: 28,6°; sinal do MPU invertido: a correção desiste em 1,5 s |
| Compilação para ESP32 (core 3.3.12, `--warnings all`) | sem avisos; 342 KB (26%) |
| `painel_robo.py --simulado`: dirigir, homem-morto (0,3 s sem comando → v = w = 0; 1,5 s sem a página → motores desligados), servos e limites, parâmetros fora da faixa recusados, `calib_enc` | ok |
| `robo_agente.py`: `cmd/gripper` e `cmd/arm` viram `garra abrir/fechar` e `braco G1 G2` | ok (sem broker, chamando o agente direto) |

**No robô (10/12, ESP32 no USB do Pi, tudo ligado):** os 4 dispositivos I2C respondem (PCA9685 0x60, INA219 0x40, MPU-6050 0x68, ToF 0x29). O ToF é um **VL53L1X** (ID 0xEACC), não o L0X do diagrama; o firmware aceita os dois. Os 4 servos (canais 1, 2, 14, 15, do teste da eletrônica) recebem comando. Rodas: A = direita, B = esquerda, os dois invertidos (`inv_a = 1`, `inv_b = 0`); a fiação dos encoders mudou de 09/12 para 10/12 (cruzados → certos), e `calib_enc` / `troca_enc` acertam isso sem mexer em fio. A calibração fica na flash e sobrevive a regravar o firmware.
**INA219:** a corrente bate (~300–500 mA parado), mas a tensão do barramento dá 0 V. Ele parece estar no fio **negativo** (ou sem GND comum com a bateria); para medir a bateria, o VIN+/VIN- tem de estar no fio **positivo**, com GND comum.
