# Como compilar e rodar o `DRV8833.ino` no ESP32 pelo VS Code (Windows)

Este guia usa o **`arduino-cli`** direto pelo terminal integrado do VS Code — o mesmo padrão usado no firmware principal em `firmware/gravar_esp32.sh`.

---

## 1. Instalação inicial (fazer apenas uma vez no PC)

Abra o terminal do VS Code (`Ctrl + '`) e execute:

```powershell
winget install --id ArduinoSA.CLI --exact --accept-package-agreements --accept-source-agreements
```

Depois de instalar, **feche e abra o terminal** do VS Code para atualizar o `PATH` (se ainda não reconhecer `arduino-cli`, use `"C:\Program Files\Arduino CLI\arduino-cli.exe"`).

Configure o suporte ao ESP32 e instale o core:

```powershell
arduino-cli config init
arduino-cli config add board_manager.additional_urls https://espressif.github.io/arduino-esp32/package_esp32_index.json
arduino-cli core update-index
arduino-cli core install esp32:esp32
```

---

## 2. Conectar o ESP32 e descobrir a porta `COM`

1. Conecte o ESP32 ao PC usando um **cabo USB com suporte a dados** (cabos apenas de carregamento causam *"Dispositivo USB Desconhecido"* no Windows).
2. Verifique qual porta `COM` apareceu:

```powershell
arduino-cli board list
```

> **Se não aparecer nenhuma porta `COM`:**
> - Troque o cabo USB ou a porta USB do PC.
> - Confira no **Gerenciador de Dispositivos > Portas (COM e LPT)** se o driver da placa está instalado (normalmente **CP210x** da Silicon Labs ou **CH340**, dependendo do seu ESP32 DevKit).

---

## 3. Compilar e gravar o `DRV8833.ino`

O `arduino-cli` exige que o `.ino` esteja dentro de uma pasta com o **mesmo nome do arquivo** (`DRV8833\DRV8833.ino`). Para não alterar a organização atual de `eletronica\Programação\DRV8833.ino`, copie para uma pasta temporária na hora de compilar e gravar.

A partir da raiz do repositório (`Proj_Robotica`), rode:

```powershell
New-Item -ItemType Directory -Force -Path "$env:TEMP\DRV8833" | Out-Null
Copy-Item "eletronica\Programação\DRV8833.ino" "$env:TEMP\DRV8833\DRV8833.ino" -Force
arduino-cli compile --fqbn esp32:esp32:esp32 "$env:TEMP\DRV8833"
arduino-cli upload -p COMx --fqbn esp32:esp32:esp32 "$env:TEMP\DRV8833"
```

*(Troque `COMx` pela porta que apareceu no passo 2, por exemplo `COM3`.)*

> **Dica:** se o upload ficar parado em `Connecting........_____`, segure o botão **BOOT** do ESP32 até começar a aparecer a porcentagem de gravação.

---

## 4. Ver a saída no Monitor Serial

O `DRV8833.ino` usa `Serial.begin(115200);`. Para acompanhar os valores do encoder (`cont`) no terminal do VS Code:

```powershell
arduino-cli monitor -p COMx -c baudrate=115200
```

Para sair do monitor serial, pressione `Ctrl + C`.
