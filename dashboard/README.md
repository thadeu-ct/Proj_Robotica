# Dashboard do robô

Tela para todo mundo acompanhar o robô: vista superior, câmera, modo, itens vistos, tempo e bateria.
Só usa Python 3 (biblioteca padrão), sem instalar nada.

```
python servidor.py        # abre em http://localhost:8000  (F = tela cheia)
python simulador.py       # dados falsos para testar a tela
```

## Mandando dados

`POST /api/estado` com JSON. Mande só os campos que mudaram; o resto continua como está.

```
curl -X POST localhost:8000/api/estado -d '{"bateria": 80, "modo": "AUTONOMO"}'
```

Do Python, sem travar o laço de visão:

```python
from cliente import Dashboard
dash = Dashboard("http://IP_DO_PC:8000")
dash.enviar(bateria=80, deteccoes=[{"classe": "cilindro", "conf": 0.91}])
```

| Campo | Exemplo | Na tela |
|---|---|---|
| `bateria` | `80` | % de 0 a 100; a bateria esvazia e muda de cor (verde, amarelo, vermelho) |
| `tensao` | `7.9` | volts embaixo da % (opcional) |
| `modo` | `"MANUAL"` | texto livre; MANUAL, AUTONOMO, RETORNO e PARADO ganham cor |
| `estado` | `"BUSCA_ARTEFATO"` | fase do contrato, em letra menor sob o modo |
| `tempo` | `"iniciar"` | `iniciar`, `pausar`, `continuar` ou `zerar`; ou `{"duracao": 240}` (padrão 4:00) |
| `deteccoes` | `[{"classe": "cilindro", "conf": 0.91, "caixa": [x1, y1, x2, y2]}]` | acende o ícone da classe; apaga sozinho 1,5 s depois do último envio |
| `video` | `{"vc": "http://127.0.0.1:8091/stream", "vs": "http://SERVIDOR:8889/arena/whep"}` | URL de MJPEG/imagem, ou WebRTC se terminar em `/whep`; `vc` = câmera do robô, `vs` = vista superior (o `gs_video.py` já manda a da arena) |
| `pose` | `{"x": 1.2, "y": 0.4, "rumo": 90}` | robô no mapa da arena (metros, origem no canto inferior esquerdo, rumo em graus a partir do eixo x); aparece quando `vs` está vazio |
| `arena` | `{"resgate": "SO"}` | canto da área de resgate no mapa: `NO`, `NE`, `SO` ou `SE` |
| `mensagem` | `"capturando cilindro"` | texto verde no rodapé |

Classes (nomes do contrato): `hiperboloide`, `argola_pequena`, `argola_grande`, `cilindro`, `exotico`.
Cada detecção pode trazer `artifact` (nome do contrato; é o que acende o ícone) e `classe` (nome do modelo). O `detector_pc.py --dashboard` manda os itens; o `ground_station/gs_mqtt.py` preenche modo, estado, bateria e tempo.
A `caixa` é opcional: em pixels do vídeo ou normalizada (0 a 1). Se o vídeo já vier anotado, não mande `caixa`, senão aparecem caixas duplicadas.

`GET /api/estado` devolve o estado atual.

## Botões YOLO e AprilTag (rodapé)

Ligam e desligam sem cortar o vídeo. O servidor repassa o clique por `POST /api/controle` (`{"yolo": true|false}` ou `{"tag": true|false}`):
- **YOLO**: `detector_pc.py` em `--detector` (padrão `http://127.0.0.1:8091`, `/controle?yolo=`). Desligado, o vídeo continua, sem caixas.
- **AprilTag**: o cálculo no Pi (`--pi`, padrão `http://192.168.1.70:8080`, `/tags/ligar?on=`) e o desenho no detector. Desligada, o Pi gasta ~40% de CPU, em vez de ~110%.

O estado aparece no campo `controle` (`null` = programa fora do ar, botão apagado) e é consultado a cada 2 s. Atenção: qualquer pessoa na mesma rede que abrir o dashboard pode clicar nos botões.
