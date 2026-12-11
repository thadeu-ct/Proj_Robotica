// ============================================================================
// sensores.h — dispositivos do barramento I2C (GPIO 21 SDA / 22 SCL), todos opcionais:
//   PCA9685 (servos), INA219 (bateria), MPU-6050 (rumo pelo giroscopio Z), ToF frontal (VL53L1X ou VL53L0X,
//   o modelo e descoberto pelo ID: o do robo, em 10/12, e um VL53L1X).
// Quem nao responde fica marcado como ausente e o resto continua. O .ino tenta de novo a cada 2 s
// (so com o robo parado), entao da para ligar um sensor com o ESP32 ja rodando.
// Nada aqui espera: as leituras do laco de controle sao de poucos bytes (< 0,3 ms a 400 kHz).
// ============================================================================
#pragma once
#include <Arduino.h>
#include <Wire.h>
#include "VL53L0X.h"   // Pololu VL53L0X 1.3.1 e VL53L1X 1.3.1, copiados para a pasta do sketch
#include "VL53L1X.h"   // (licencas em LICENSE_VL53L0X.txt e LICENSE_VL53L1X.txt)
#include "config.h"

namespace i2c {
inline bool existe(uint8_t end) {
  Wire.beginTransmission(end);
  return Wire.endTransmission() == 0;
}
inline bool escrever(uint8_t end, uint8_t reg, const uint8_t* d, uint8_t n) {
  Wire.beginTransmission(end);
  Wire.write(reg);
  for (uint8_t i = 0; i < n; i++) Wire.write(d[i]);
  return Wire.endTransmission() == 0;
}
inline bool escrever8(uint8_t end, uint8_t reg, uint8_t v) { return escrever(end, reg, &v, 1); }
inline bool ler(uint8_t end, uint8_t reg, uint8_t* d, uint8_t n) {
  Wire.beginTransmission(end);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(end, n) != n) return false;
  for (uint8_t i = 0; i < n; i++) d[i] = (uint8_t)Wire.read();
  return true;
}
}  // namespace i2c

// Conta erros seguidos: depois de 10, o dispositivo passa a ausente (o .ino tenta achar de novo).
struct DispositivoI2C {
  bool ok = false;
  uint8_t erros = 0;
  bool registrar(bool deu_certo) {
    if (deu_certo) { erros = 0; return true; }
    if (++erros >= 10) ok = false;
    return false;
  }
};

// ---------------------------------------------------------------- PCA9685: 16 canais de PWM (servos)
struct PCA9685 : DispositivoI2C {
  uint8_t end = 0x60;
  float tick_us = 4.88f;
  bool iniciar(uint8_t e) {
    end = e;
    ok = false;
    erros = 0;
    if (!i2c::existe(end)) return false;
    // Mesmo oscilador do PCA9685.ino (27 MHz: o "25 MHz" do datasheet costuma ser ~27 nos modulos).
    const float osc = 27000000.0f;
    uint8_t pre = (uint8_t)(lroundf(osc / (4096.0f * SERVO_FREQ_HZ)) - 1);
    bool b = i2c::escrever8(end, 0x00, 0x10);          // MODE1: dorme (so assim aceita o PRESCALE)
    b &= i2c::escrever8(end, 0xFE, pre);               // PRESCALE -> 50 Hz
    b &= i2c::escrever8(end, 0x01, 0x04);              // MODE2: saida totem-pole
    b &= i2c::escrever8(end, 0x00, 0x20);              // MODE1: acorda, auto-incremento
    delay(1);
    b &= i2c::escrever8(end, 0x00, 0xA0);              // MODE1: reinicia os PWM
    tick_us = 1e6f * (pre + 1) / osc;
    ok = b;
    return ok;
  }
  // us <= 0: canal desligado (sem pulso: o servo fica solto)
  bool pulso(uint8_t canal, float us) {
    if (!ok) return false;
    uint16_t off;
    if (us <= 0) {
      off = 0x1000;                                    // bit "full off"
    } else {
      long t = lroundf(us / tick_us);
      off = (uint16_t)(t < 1 ? 1 : (t > 4095 ? 4095 : t));
    }
    uint8_t d[4] = {0, 0, (uint8_t)(off & 0xFF), (uint8_t)(off >> 8)};
    return registrar(i2c::escrever(end, (uint8_t)(0x06 + 4 * canal), d, 4));
  }
};

// ---------------------------------------------------------------- INA219: tensao da bateria e corrente
struct INA219 : DispositivoI2C {
  float tensao_v = 0.0f, corrente_ma = 0.0f;
  bool iniciar() {
    ok = false;
    erros = 0;
    if (!i2c::existe(END_INA219)) return false;
    const uint8_t cfg[2] = {0x39, 0x9F};               // 32 V, shunt +-320 mV, 12 bits, continuo (padrao)
    ok = i2c::escrever(END_INA219, 0x00, cfg, 2);
    return ok;
  }
  bool ler(float shunt_ohm) {
    if (!ok) return false;
    uint8_t b[2];
    if (!registrar(i2c::ler(END_INA219, 0x02, b, 2))) return false;
    tensao_v = (float)((((uint16_t)b[0] << 8) | b[1]) >> 3) * 0.004f;            // LSB 4 mV
    if (!registrar(i2c::ler(END_INA219, 0x01, b, 2))) return false;
    int16_t shunt = (int16_t)(((uint16_t)b[0] << 8) | b[1]);                    // LSB 10 uV
    corrente_ma = shunt * 0.01f / shunt_ohm;                                     // mV / ohm = mA
    return true;
  }
};

// ---------------------------------------------------------------- MPU-6050: rumo integrando o giroscopio Z
struct MPU6050 : DispositivoI2C {
  float bias_dps = 0.0f, gz_dps = 0.0f, rumo_graus = 0.0f;
  bool iniciar() {
    ok = false;
    erros = 0;
    if (!i2c::existe(END_MPU6050)) return false;
    bool b = i2c::escrever8(END_MPU6050, 0x6B, 0x01);   // acorda, relogio do giro X
    b &= i2c::escrever8(END_MPU6050, 0x1A, 0x03);       // filtro passa-baixa ~44 Hz
    b &= i2c::escrever8(END_MPU6050, 0x1B, 0x08);       // giro +-500 graus/s (65,5 LSB por grau/s)
    ok = b;
    return ok;
  }
  bool ler_dps(float* dps) {
    uint8_t b[2];
    if (!registrar(i2c::ler(END_MPU6050, 0x47, b, 2))) return false;
    *dps = (int16_t)(((uint16_t)b[0] << 8) | b[1]) / 65.5f;
    return true;
  }
  // Media de 200 leituras (~0,4 s). Robo PARADO. Bloqueia: so no boot e no comando "zerar".
  void calibrar() {
    if (!ok) return;
    float soma = 0.0f;
    int n = 0;
    for (int i = 0; i < 200; i++) {
      float d;
      if (ler_dps(&d)) { soma += d; n++; }
      delay(2);
    }
    if (n > 50) bias_dps = soma / n;
    rumo_graus = 0.0f;
  }
  // parado = motores sem comando e rodas sem girar: o bias acompanha devagar a deriva do giroscopio
  // (temperatura), com constante de tempo de ~10 s. So leituras pequenas contam (robo carregado na mao nao).
  void passo(float dt, bool inverte, bool parado) {
    if (!ok) return;
    float d;
    if (!ler_dps(&d)) return;
    if (parado && fabsf(d - bias_dps) < 1.0f) bias_dps += (d - bias_dps) * dt / 10.0f;
    gz_dps = d - bias_dps;
    if (fabsf(gz_dps) < 0.3f) gz_dps = 0.0f;           // zona morta: tira a deriva com o robo parado
    rumo_graus += (inverte ? -gz_dps : gz_dps) * dt;
    while (rumo_graus > 180.0f) rumo_graus -= 360.0f;
    while (rumo_graus < -180.0f) rumo_graus += 360.0f;
  }
};

// ---------------------------------------------------------------- ToF frontal: VL53L1X ou VL53L0X (mesmo endereco 0x29)
struct ToF : DispositivoI2C {
  VL53L0X s0;
  VL53L1X s1;
  bool l1x = false;         // modelo achado pelo ID
  uint16_t mm = 0;          // 0 = sem leitura
  uint32_t t_leitura = 0;
  // ID do modelo: VL53L1X tem 0xEACC no registrador de 16 bits 0x010F; VL53L0X tem 0xEE no 0xC0
  static bool e_l1x() {
    Wire.beginTransmission(END_TOF);
    Wire.write(0x01);
    Wire.write(0x0F);
    if (Wire.endTransmission(false) != 0 || Wire.requestFrom((uint8_t)END_TOF, (uint8_t)2) != 2) return false;
    uint8_t a = Wire.read(), b = Wire.read();
    return a == 0xEA && b == 0xCC;
  }
  bool iniciar() {
    ok = false;
    erros = 0;
    if (!i2c::existe(END_TOF)) return false;
    l1x = e_l1x();
    if (l1x) {                                          // como eletronica/Programacao/VL53L1X.ino
      s1.setBus(&Wire);
      s1.setTimeout(100);
      if (!s1.init()) return false;
      s1.setDistanceMode(VL53L1X::Long);                // ate ~4 m
      s1.setMeasurementTimingBudget(50000);             // 50 ms por medida
      s1.startContinuous(50);
    } else {
      s0.setBus(&Wire);
      s0.setTimeout(100);
      if (!s0.init()) return false;
      s0.setMeasurementTimingBudget(33000);             // 33 ms por medida (~30 Hz)
      s0.startContinuous(0);
    }
    ok = true;
    return true;
  }
  const char* modelo() const { return l1x ? "VL53L1X" : "VL53L0X"; }
  // Sem esperar: so le quando o sensor avisa que tem medida nova.
  void passo() {
    if (!ok) return;
    if (millis() - t_leitura > 500) mm = 0;             // medida velha nao vale
    if (l1x) {
      bool pronto = s1.dataReady();
      if (!registrar(s1.last_status == 0) || !pronto) return;
      s1.read(false);
      if (!registrar(s1.last_status == 0)) return;
      mm = s1.ranging_data.range_status == VL53L1X::RangeValid ? s1.ranging_data.range_mm : 0;
      t_leitura = millis();
      return;
    }
    uint8_t st = s0.readReg(0x13);                      // RESULT_INTERRUPT_STATUS
    if (!registrar(s0.last_status == 0)) return;
    if ((st & 0x07) == 0) return;
    uint16_t r = s0.readReg16Bit(0x14 + 10);            // RESULT_RANGE_STATUS + 10
    s0.writeReg(0x0B, 0x01);                            // SYSTEM_INTERRUPT_CLEAR
    if (!registrar(s0.last_status == 0)) return;
    mm = (r == 0 || r >= 8190) ? 0 : r;                 // 8190/8191 = fora de alcance
    t_leitura = millis();
  }
};
