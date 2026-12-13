# Mecânica do rover

Estrutura do robô, braço e suporte da câmera. O modelo 3D fica no Onshape (documento **Prototipo_Robo**, aberto só para ver):

**https://cad.onshape.com/documents/22158f0833594f303d1f5e3c/w/7cc3aa5020db8e0b4ee31b6a/e/c7bf9a05f0adce4cc222fd05**

<p align="center">
  <img src="./montagem_onshape.png" alt="Montagem do rover no Onshape (Assembly 1)" width="70%">
</p>

## O robô pronto

<p align="center">
  <img src="./fotos/robo_lateral.jpg" alt="Rover visto de lado" width="70%">
</p>

<p align="center">
  <img src="./fotos/robo_tres_quartos.jpg" alt="Rover visto de três quartos, pela frente" width="40%">
  <img src="./fotos/robo_frente_camera_ligada.jpg" alt="Rover com os LEDs da webcam acesos" width="40%">
</p>

Nas fotos aparecem a estrutura cinza (chassi, torre e pernas da câmera), a base branca do braço, o braço verde, os motores LEGO NXT com as rodas LEGO, a webcam no alto da torre, o Raspberry Pi na caixa branca e o ESP32 com a fiação atrás da torre.

**Material:** todas as peças estruturais foram **impressas em 3D, em PLA**. Não são impressos os motores, os servos, a câmera e as peças padrão (parafusos).

Os dados abaixo foram tirados do Onshape em 12/12/2026 (lista de materiais da `Assembly 1` e a ferramenta de propriedades de massa).

---

## 1. Abas do documento no Onshape

| Aba | Tipo | O que é |
|---|---|---|
| `Assembly 1` | montagem | **o robô inteiro** (é a montagem principal) |
| `Assembly 2` | montagem | garra com servo, usada também dentro da `Assembly 1` |
| `ChassiV1_central` | peça (STEP importado) | chassi central, onde se prendem as laterais |
| `ChassiV1_lateral` e `ChassiV1_lateral-Mirrored` | peça (STEP importado) | laterais do chassi (esquerda e direita, espelhadas), que seguram o motor e a roda |
| `Chão` | peça | plataforma de baixo (parte traseira) |
| `Céu` | peça | plataforma de cima |
| `Base braço` | peça | placa da frente, onde fica a base giratória do braço |
| `Camera Mount` | peça | torre (mastro) que leva a câmera no alto |
| `Pernas Camera Mount` | 2 peças | as duas pernas diagonais que escoram a torre da câmera |
| `56x26_wheel` e `56x26_wheel-Mirrored` | peça (STEP importado) | rodas de tração (cubo + pneu), 56 x 26 mm |
| `servo_motor` | peça (STEP importado) | modelo genérico de motor e acoplamento usado no CAD para a tração (ver §5) |
| `Part Studio 1` | vazia | sem uso |
| `*.STEP` | arquivos | os STEP de origem do chassi, da roda e do motor |

O braço (`Articulated arm`), a garra (`Garra`/`Assembly 2`) e a câmera (`Assemblage1`) vêm de **outros documentos do Onshape**, inseridos como montagens versionadas.

---

## 2. Como o robô é montado

- **Base (chassi):** `ChassiV1_central` no meio, com uma `ChassiV1_lateral` de cada lado. Cada lateral leva o motor e a roda de tração (pastas `MotorLateral Esquerda` e `MotorLateral Direira` na árvore da montagem). São **2 rodas de tração** (tração diferencial).
- **Plataformas:** o `Chão` é a plataforma de baixo, atrás; o `Céu` fica por cima.
- **Câmera:** a `Camera Mount` é uma torre vertical, escorada pelas duas `Pernas Camera Mount`. A webcam (`Assemblage1`) fica no alto da torre.
- **Braço:** a `Base braço` é uma placa na frente do robô, com um recorte redondo onde fica a base giratória do braço. Ver §3.

---

## 3. Braço e garra

Os nomes das peças no CAD (`root_06_002_mainarm`, `root_07_007_trialink`, `gripper_0x_..._clawfinger...`, `base_xx_020_ball`) são os do **EEZYbotARM MK2**, um braço aberto e impresso em 3D, com algumas peças refeitas pela equipe (`Antebraço`, `Ombro-Cotovelo`, `Ombro base`, `Base da Garra`, `Base Rotacional`).

| Junta | Como funciona (no CAD) | Peças |
|---|---|---|
| **Base (giro)** | servo (`Servo Giratorio`) com uma engrenagem pequena que move a engrenagem maior. O giro corre sobre um **rolamento de esferas** feito com bolinhas entre duas pistas | `Base Rotacional`, `Base de engrenagem`, `little engrenagem`, `engrenagem maior`, `rolamento servo`, `little rolamento`, `tampinha`, `Bola1..9`, `base_xx_020_ball` |
| **Ombro** e **cotovelo** | um servo para cada (`base_shoulder_01` e `_03`, modelados como MG946R). O cotovelo é movido por **barras paralelas** (`Link135`, `Link147`, `trialink`), então os dois servos ficam parados na base e o braço fica leve | `root_06_002_mainarm`, `Antebraço`, `Ombro-Cotovelo`, `Ombro base`, `Link135` (2), `Link147`, `root_07_007_trialink` |
| **Garra** | servo que gira uma engrenagem, e ela abre e fecha os dois dedos | `gripper_01..07` (`clawbase`, `clawfingerdx`, `clawfingersx`, `clawgeardriven`), `Base da Garra` |

**Diferença entre o CAD e o robô real:** no CAD, os servos aparecem como MG946R (ombro e cotovelo) e SG90 (garra). O `AGENTS.md` §2 diz que os servos do robô são MG996R, nos canais 1, 2, 14 e 15 do PCA9685 (o servo 3, canal 14, é a garra). Mas, **nas fotos, a garra usa um micro servo azul (tipo SG90)**, e os servos pretos maiores (tipo MG996R) ficam na base do braço. Ver `firmware/README.md`.

---

## 4. Peças impressas (PLA): volume e massa estimada

O volume vem do Onshape. A massa é estimada com o PLA **100% maciço** (1,24 g/cm³, a densidade que o Onshape usa). Como a impressão usa preenchimento parcial, a peça real pesa **menos**.

| Peça | Qtd. | Volume (cm³) | Massa maciça estimada (g) |
|---|---|---|---|
| `Chão` | 1 | 304,1 | 377 |
| `Base braço` | 1 | 202,1 | 251 |
| `Camera Mount` | 1 | 167,3 | 208 |
| `Céu` | 1 | 166,1 | 206 |
| `ChassiV1_central` | 1 | 127,4 | 158 |
| `Pernas Camera Mount` | 2 | 70,2 cada | 87 cada |
| **Soma das peças acima** | 7 | **≈ 1107** | **≈ 1370** |

Não medidos: as duas `ChassiV1_lateral` e as peças impressas do braço e da garra (vêm de outros documentos).

---

## 5. Peças compradas ou padrão

| Item | Qtd. no CAD | Observação |
|---|---|---|
| Parafuso sextavado M4 x 20 | 3 | aço inox |
| Parafuso escareado Phillips M3 x 12 | 1 | |
| Parafuso escareado Phillips M3 x 16 | 2 | |
| Parafuso escareado Phillips M3 x 20 | 2 | |
| Parafuso escareado Phillips M4 x 16 | 1 | |
| Servos do braço | 4 | servos pretos (tipo MG996R) na base do braço e um micro servo azul (tipo SG90) na garra, pelas fotos (ver §3) |
| Webcam USB | 1 | modelada como `Assemblage1` (corpo, anel giratório e base) |
| Motores de tração | 2 | no robô real, **motores LEGO NXT** com encoder. No CAD, a tração aparece como o modelo genérico `servo_motor` + `servo_wheel` |
| Rodas | 2 | `56x26_wheel` (cubo + pneu) no CAD; no robô, rodas LEGO presas direto no motor NXT |

**Furos para parafusos** nas peças da equipe: Ø 4 mm (passante para M4, no `Chão` e na `Base braço`) e Ø 3,8 mm (para o M4 abrir rosca no plástico, na `Camera Mount` e no `Céu`).

**Roda:** o CAD usa uma roda de 56 mm de diâmetro, mas o firmware usa **19,5 cm por volta** (raio 0,03104 m, ou seja, ~62 mm de diâmetro), **medido no robô**. Para a odometria, vale o valor medido (parâmetro `raio` do ESP32).

---

## 6. Pontos em aberto no modelo

- A `Assembly 1` tem **erros de mate** (aviso vermelho na árvore) e mais de uma peça fixada. O modelo serve para ver e imprimir as peças, mas não para simular o movimento.
- A **bitola** (distância entre as rodas) do firmware, 0,12 m, é estimada. Pode ser medida no CAD (centro de uma roda ao centro da outra) ou no robô, e o valor vai no parâmetro `bitola`.
- A tração e os servos do CAD não são os do robô real (§3 e §5).

## 7. Como exportar uma peça para imprimir

No Onshape, clique com o botão direito na aba da peça (por exemplo `Céu`) → **Export** → formato **STL** (ou 3MF), unidade **milímetro**.
