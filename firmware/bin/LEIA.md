# firmware/bin — firmware do ESP32 pronto para gravar

`parte1.bin` (bootloader + tabela de partições, endereço 0x0) e `parte2.bin` (app, a partir de 0xE000) são o
`firmware/esp32_locomocao` compilado (core esp32 3.3.12). A região 0x9000–0xDFFF (NVS) fica **de fora**: gravar não
apaga a calibração salva no ESP32.

Gravar (pelo Pi, sem instalar nada no PC): `python robo.py gravar-esp`.

Mudou o código do firmware? Recompile e gere de novo (precisa do arduino-cli com o core esp32):

```bash
arduino-cli compile --fqbn esp32:esp32:esp32 --output-dir /tmp/fw firmware/esp32_locomocao
python3 -c "d=open('/tmp/fw/esp32_locomocao.ino.merged.bin','rb').read(); b=d[0xE000:].rstrip(b'\xff'); b+=b'\xff'*(-len(b)%4); open('firmware/bin/parte1.bin','wb').write(d[:0x9000]); open('firmware/bin/parte2.bin','wb').write(b)"
```
