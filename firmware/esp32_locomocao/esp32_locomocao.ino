// ============================================================================
// esp32_locomocao.ino — firmware completo do ESP32 do rover: rodas, servos do braco/garra e sensores I2C.
//
//   Pi --CMD_VEL/MODE/TEXTO pela USB--> ESP32 --TELEMETRIA 50 Hz / STATUS 5 Hz / RESPOSTA--> Pi
//   Rodas: cinematica inversa -> malha ABERTA (PWM direto) ou PI por roda com encoder -> DRV8833
//   Servos: 4 no PCA9685 (canal de cada um e parametro; 1-3 tambem nos GPIO 25/26/27), com limites e velocidade
//   Sensores: INA219 (bateria), MPU-6050 (rumo), ToF VL53L1X ou VL53L0X. Todos opcionais.
//
// Calibrar: tudo o que se ajusta esta em parametros.h e muda com o robo ligado, sem recompilar:
//   - pagina do Pi: controle/painel_robo.py (camera + dirigir + servos + parametros), ou
//   - texto pela serial (Monitor Serial a 460800 com "Nova linha", ou quadro TEXTO do Pi). "ajuda" lista tudo.
//
// Seguranca: a ponte H so liga em modo AUTONOMO/MANUAL (MODE do Pi) ou durante um teste de motor
// ("motor a 0.4 1", no maximo 5 s). Sem quadro valido por "watchdog" ms -> zera e vai para ESPERA.
// Os servos NAO soltam no watchdog (soltar derruba o braco): "servos off" solta.
//
// Ajustes fixos (pinos): config.h. Protocolo: protocolo.h (= controle/protocolo_esp32.py).
// Placa: "ESP32 Dev Module" (core esp32 da Espressif 2.x ou 3.x). Gravar: firmware/gravar_esp32.sh.
// ============================================================================
#include <Arduino.h>
#include <Preferences.h>
#include <Wire.h>
#include <soc/gpio_reg.h>
#include <stdarg.h>
#include "esp_arduino_version.h"
#include "config.h"
#include "parametros.h"
#include "protocolo.h"
#include "controle_roda.h"
#include "sensores.h"

#if USAR_UART2
#define PORTA Serial2
#else
#define PORTA Serial
#endif

#define VERSAO "robo-2026-12-11"

static Parametros P;
static Preferences nvs;

static const uint8_t PINO_IN1[2] = {MOTOR_A_IN1, MOTOR_B_IN1};
static const uint8_t PINO_IN2[2] = {MOTOR_A_IN2, MOTOR_B_IN2};
DRAM_ATTR static const uint8_t PINO_CH1[2] = {ENC_A_CH1, ENC_B_CH1};
DRAM_ATTR static const uint8_t PINO_CH2[2] = {ENC_A_CH2, ENC_B_CH2};
static const uint32_t PWM_MAX = (1u << PWM_BITS) - 1;
static const uint32_t SERVO_PWM_MAX = (1u << SERVO_PWM_BITS) - 1;

// ---------------------------------------------------------------- PWM (API do LEDC mudou no core 3.x)
static void pwm_iniciar(uint8_t pino, uint8_t canal, uint32_t freq, uint8_t bits) {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  (void)canal;
  ledcAttach(pino, freq, bits);
#else
  ledcSetup(canal, freq, bits);
  ledcAttachPin(pino, canal);
#endif
}
static void pwm_escrever(uint8_t pino, uint8_t canal, uint32_t duty) {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  (void)canal;
  ledcWrite(pino, duty);
#else
  (void)pino;
  ledcWrite(canal, duty);
#endif
}
// canais LEDC (core 2.x): motor m -> IN1 = 2m, IN2 = 2m+1; servo i -> 4+i (timers diferentes dos motores)
static uint8_t canal_motor(uint8_t m, uint8_t in) { return (uint8_t)(2 * m + in); }
static uint8_t canal_servo(uint8_t i) { return (uint8_t)(4 + i); }

// ================================================================ respostas de texto
// Comando que veio em quadro TEXTO -> resposta em quadro RESPOSTA. Comando digitado no Monitor Serial
// -> resposta em texto puro. Mensagens espontaneas (boot, fim de teste) vao do jeito do ultimo comando.
static bool resposta_em_quadro = false;
static uint8_t seq_tx = 0;

static void enviar_quadro(uint8_t tipo, const uint8_t* carga, uint8_t len, bool pode_esperar) {
  uint8_t q[7 + proto::MAX_CARGA];
  size_t n = proto::montar(q, tipo, seq_tx++, carga, len);
  if (pode_esperar || (size_t)PORTA.availableForWrite() >= n) PORTA.write(q, n);   // telemetria nunca bloqueia
}

static void responder(const char* fmt, ...) {
  char linha[200];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(linha, sizeof linha, fmt, ap);
  va_end(ap);
  if (!resposta_em_quadro) {
    PORTA.println(linha);
    return;
  }
  // Linha longa vai em pedacos de 64 bytes; o ultimo pedaco tem menos de 64 (pode ser vazio).
  // Assim o Pi sabe juntar: pedaco de 64 = "continua".
  size_t n = strlen(linha), i = 0;
  for (;;) {
    size_t k = n - i;
    if (k >= proto::MAX_CARGA) {
      enviar_quadro(proto::RESPOSTA, (const uint8_t*)linha + i, proto::MAX_CARGA, true);
      i += proto::MAX_CARGA;
    } else {
      enviar_quadro(proto::RESPOSTA, (const uint8_t*)linha + i, (uint8_t)k, true);
      break;
    }
  }
}

// ================================================================ motores
static float pwm_atual[2] = {0, 0};                     // por motor (0 = A, 1 = B), ja com sinal

static bool inv_motor(uint8_t m) { return (m == 0 ? P.inv_a : P.inv_b) > 0.5f; }
static bool inv_encoder(uint8_t m) { return (m == 0 ? P.inv_enc_a : P.inv_enc_b) > 0.5f; }
static uint8_t m_esq() { return P.motor_esq > 0.5f ? 1 : 0; }
static uint8_t m_dir() { return 1 - m_esq(); }

// u em [-1, 1]. Slow decay (freio entre pulsos), como no DRV8833.ino.
// DRV8833: IN1=1, IN2=0 -> frente; IN1=1, IN2=1 -> freio. Frente com duty u: IN1 fixo em 1 e IN2 em 1 durante (1-u).
static void acionar(uint8_t m, float u) {
  u = ctrl::limitar(u, P.duty_max);
  pwm_atual[m] = u;
  if (inv_motor(m)) u = -u;
  uint32_t d = (uint32_t)(fabsf(u) * PWM_MAX + 0.5f);
  if (d == 0) {                                         // parado: freio
    pwm_escrever(PINO_IN1[m], canal_motor(m, 0), PWM_MAX);
    pwm_escrever(PINO_IN2[m], canal_motor(m, 1), PWM_MAX);
  } else if (u > 0) {
    pwm_escrever(PINO_IN1[m], canal_motor(m, 0), PWM_MAX);
    pwm_escrever(PINO_IN2[m], canal_motor(m, 1), PWM_MAX - d);
  } else {
    pwm_escrever(PINO_IN1[m], canal_motor(m, 0), PWM_MAX - d);
    pwm_escrever(PINO_IN2[m], canal_motor(m, 1), PWM_MAX);
  }
}
static void soltar_motores() {                          // IN1 = IN2 = 0: roda livre
  for (uint8_t m = 0; m < 2; m++) {
    pwm_escrever(PINO_IN1[m], canal_motor(m, 0), 0);
    pwm_escrever(PINO_IN2[m], canal_motor(m, 1), 0);
    pwm_atual[m] = 0.0f;
  }
}

// ---------------------------------------------------------------- encoders: quadratura x4 por interrupcao
volatile int32_t contagem[2] = {0, 0};
volatile uint8_t estado_enc[2] = {0, 0};
DRAM_ATTR static const int8_t TAB_QUAD[16] = {0, -1, 1, 0, 1, 0, 0, -1, -1, 0, 0, 1, 0, 1, -1, 0};
static inline uint8_t IRAM_ATTR ler_pino_alto(uint8_t pino) { return (REG_READ(GPIO_IN1_REG) >> (pino - 32)) & 1; }
static void IRAM_ATTR isr_encoder(uint8_t m) {
  uint8_t s = (uint8_t)((ler_pino_alto(PINO_CH1[m]) << 1) | ler_pino_alto(PINO_CH2[m]));
  contagem[m] += TAB_QUAD[(estado_enc[m] << 2) | s];
  estado_enc[m] = s;
}
static void IRAM_ATTR isr_enc_a() { isr_encoder(0); }
static void IRAM_ATTR isr_enc_b() { isr_encoder(1); }

static int32_t contagem_crua(uint8_t m) {      // m = motor; troca_enc = encoder do A nos pinos do B e vice-versa
  uint8_t e = P.troca_enc > 0.5f ? 1 - m : m;
  noInterrupts();
  int32_t c = contagem[e];
  interrupts();
  return c;
}
static int32_t ler_contagem(uint8_t m) { return inv_encoder(m) ? -contagem_crua(m) : contagem_crua(m); }

// ================================================================ servos
struct ServoEstado {
  bool ligado = false;
  float alvo = 90.0f, atual = 90.0f;
  float us_enviado = -1.0f;                             // -1 = reenviar na proxima atualizacao
};
static ServoEstado servo[NUM_SERVOS];
static PCA9685 pca;

static float limitar_servo(uint8_t i, float g) {
  float lo = fminf(P.s_min[i], P.s_max[i]), hi = fmaxf(P.s_min[i], P.s_max[i]);
  return g < lo ? lo : (g > hi ? hi : g);
}
static float graus_para_us(uint8_t i, float g) { return P.s_us0[i] + (P.s_us180[i] - P.s_us0[i]) * g / 180.0f; }

static uint8_t canal_pca(uint8_t i) { return (uint8_t)P.s_canal[i]; }
static uint8_t servo_garra() { uint8_t g = (uint8_t)P.garra_servo; return g >= 1 && g <= NUM_SERVOS ? g - 1 : 2; }

static void servo_saida(uint8_t i, float us) {           // us <= 0: sem pulso
  int saida = (int)P.servo_saida;
  pca.pulso(canal_pca(i), saida != 2 ? us : 0);           // saida que nao e usada fica sem pulso
  if (SERVO_GPIO[i] == SEM_GPIO) return;
  uint32_t d = (saida != 1 && us > 0) ? (uint32_t)(us * SERVO_PWM_MAX * SERVO_FREQ_HZ / 1e6f + 0.5f) : 0;
  pwm_escrever(SERVO_GPIO[i], canal_servo(i), d);
}

static void servo_mover(uint8_t i, float graus) {
  ServoEstado& s = servo[i];
  s.alvo = limitar_servo(i, graus);
  if (!s.ligado) {                                      // sem retorno de posicao: a 1a vez vai direto
    s.ligado = true;
    s.atual = s.alvo;
    s.us_enviado = -1.0f;
  }
}
static void servo_soltar(uint8_t i) {
  servo[i].ligado = false;
  servo[i].us_enviado = -1.0f;
}
static void servos_reenviar() { for (uint8_t i = 0; i < NUM_SERVOS; i++) servo[i].us_enviado = -1.0f; }

static void servos_passo(float dt) {                    // a cada 20 ms: rampa de velocidade e saida
  for (uint8_t i = 0; i < NUM_SERVOS; i++) {
    ServoEstado& s = servo[i];
    if (!s.ligado) {
      if (s.us_enviado != 0.0f) { servo_saida(i, 0); s.us_enviado = 0.0f; }
      continue;
    }
    s.alvo = limitar_servo(i, s.alvo);                  // limite mudou com o servo ligado
    float passo = P.s_vel[i] > 0 ? P.s_vel[i] * dt : 1000.0f;
    s.atual += ctrl::limitar(s.alvo - s.atual, passo);
    float us = graus_para_us(i, s.atual);
    if (fabsf(us - s.us_enviado) >= 0.5f) { servo_saida(i, us); s.us_enviado = us; }
  }
}

// ================================================================ sensores I2C
static INA219 ina;
static MPU6050 mpu;
static ToF tof;
static uint8_t i2c_bits() {
  return (pca.ok ? proto::I2C_PCA : 0) | (ina.ok ? proto::I2C_INA : 0) | (mpu.ok ? proto::I2C_MPU : 0) |
         (tof.ok ? proto::I2C_TOF : 0);
}
// Tenta achar quem esta ausente. Bloqueia alguns ms (o ToF ~50 ms): so com o robo parado.
static void i2c_procurar(bool avisar) {
  if (!pca.ok && pca.iniciar((uint8_t)P.pca_end)) { servos_reenviar(); if (avisar) responder("i2c: PCA9685 encontrado (0x%02X)", (int)P.pca_end); }
  if (!ina.ok && ina.iniciar() && avisar) responder("i2c: INA219 encontrado (0x40)");
  if (!mpu.ok && mpu.iniciar()) { mpu.calibrar(); if (avisar) responder("i2c: MPU-6050 encontrado (0x68), giro calibrado"); }
  if (!tof.ok && tof.iniciar() && avisar) responder("i2c: ToF %s encontrado (0x29)", tof.modelo());
  static bool avisou_tof = false;
  if (avisar && !tof.ok && !avisou_tof && i2c::existe(END_TOF)) {   // responde em 0x29 mas nao iniciou: qual modelo e?
    avisou_tof = true;
    uint8_t id0 = 0, id1[2] = {0, 0};
    i2c::ler(END_TOF, 0xC0, &id0, 1);                      // VL53L0X: 0xEE
    Wire.beginTransmission(END_TOF); Wire.write(0x01); Wire.write(0x0F);
    if (Wire.endTransmission(false) == 0 && Wire.requestFrom((uint8_t)END_TOF, (uint8_t)2) == 2) {
      id1[0] = Wire.read(); id1[1] = Wire.read();          // VL53L1X: 0xEA 0xCC
    }
    responder("i2c: ToF em 0x29 nao iniciou. id(0xC0)=0x%02X (L0X=0xEE), id(0x010F)=0x%02X%02X (L1X=0xEACC)",
              id0, id1[0], id1[1]);
  }
}

// ================================================================ estado da locomocao
static proto::Leitor leitor;
static ctrl::PIRoda pi[2];
static ctrl::MedidorVelocidade vel[2];
static float ref_rampa[2] = {0, 0};                     // malha aberta: referencia de cada motor com rampa [rad/s]
static uint8_t modo = proto::MODO_ESPERA;
static uint8_t falhas = 0;
static float v_cmd = 0.0f, w_cmd = 0.0f;                // ultimo CMD_VEL [m/s, rad/s]
static uint32_t t_ultimo_quadro = 0;
static bool ja_teve_quadro = false;

// teste de motor ("motor a 0.4 1") e calibracao do sentido dos encoders ("calib_enc")
struct Teste {
  bool ativo = false;
  uint8_t m = 0;
  float pwm = 0;
  uint32_t t0 = 0, dur_ms = 0;
  int32_t c0[2] = {0, 0}, cru0 = 0;
  float soma_ma = 0;
  int n_ma = 0;
  bool calib = false;                                   // parte do calib_enc (motor A e depois B)
  bool calib_imu = false;                               // calib_imu: gira o robo para a esquerda e confere o rumo
  float rumo0 = 0;
};
static Teste teste;

static ctrl::ManterRumo rumo;                             // manter o rumo pelo giroscopio (rumo_malha)
static bool avisou_rumo = false;

static void aplicar_parametros() {                       // depois de mudar parametro: refaz PI e medidores
  rumo.kp = P.rumo_kp;
  rumo.ki = P.rumo_ki;
  rumo.corr_max = P.rumo_corr;
  rumo.erro_max = P.rumo_erro * (float)M_PI / 180.0f;
  rumo.zerar();
  for (uint8_t m = 0; m < 2; m++) {
    pi[m] = ctrl::PIRoda{P.kp, P.ki, P.k_planta, P.tau, P.acel, P.wmax, P.zona_morta, P.ff, 5, 0.5f};
    vel[m] = ctrl::MedidorVelocidade{P.cpr, 0.5f, 5};
    ref_rampa[m] = 0.0f;
  }
}

static void entrar_espera() {
  modo = proto::MODO_ESPERA;
  v_cmd = w_cmd = 0.0f;
  for (uint8_t m = 0; m < 2; m++) { pi[m].zerar(); ref_rampa[m] = 0.0f; }
  rumo.zerar();
  if (!teste.ativo) {
    soltar_motores();
    digitalWrite(PINO_NSLEEP, LOW);
  }
}

static void parar_teste(const char* motivo) {
  if (!teste.ativo) return;
  teste.ativo = false;
  teste.calib = false;
  soltar_motores();
  if (modo == proto::MODO_ESPERA) digitalWrite(PINO_NSLEEP, LOW);
  if (motivo) responder("teste interrompido: %s", motivo);
}

static void iniciar_teste(uint8_t m, float pwm, float seg, bool calib) {
  teste = Teste{};
  teste.ativo = true;
  teste.m = m;
  teste.pwm = pwm;
  teste.dur_ms = (uint32_t)(seg * 1000.0f);
  teste.t0 = millis();
  teste.c0[0] = ler_contagem(0);
  teste.c0[1] = ler_contagem(1);
  teste.cru0 = contagem_crua(m);
  teste.calib = calib;
  teste.rumo0 = mpu.rumo_graus;
  v_cmd = w_cmd = 0.0f;
  digitalWrite(PINO_NSLEEP, HIGH);
  acionar(m, pwm);
  acionar(1 - m, 0.0f);
}

static void fim_teste() {
  const char* nome = teste.m == 0 ? "A" : "B";
  int32_t da = ler_contagem(0) - teste.c0[0], db = ler_contagem(1) - teste.c0[1];
  int32_t dm = teste.m == 0 ? da : db;
  int32_t cru = contagem_crua(teste.m) - teste.cru0;
  float ma = teste.n_ma ? teste.soma_ma / teste.n_ma : 0.0f;
  bool calib = teste.calib, calib_imu = teste.calib_imu;
  uint8_t m = teste.m;
  teste.ativo = false;
  teste.calib_imu = false;
  soltar_motores();
  if (modo == proto::MODO_ESPERA) digitalWrite(PINO_NSLEEP, LOW);
  responder("teste motor %s (%s) pwm %+.2f %.1f s: enc A %+ld, enc B %+ld (%.2f voltas), corrente media %.0f mA",
            nome, m == m_esq() ? "roda ESQ" : "roda DIR", teste.pwm, teste.dur_ms / 1000.0f, (long)da, (long)db,
            dm / P.cpr, ma);
  if (labs(dm) < 20)
    responder("  -> encoder %s quase parado: roda nao girou ou encoder sem sinal (fios 34/35 ou 36/39, VCC 32)", nome);
  if (calib_imu) {
    float giro = mpu.rumo_graus - teste.rumo0;
    while (giro > 180.0f) giro -= 360.0f;
    while (giro < -180.0f) giro += 360.0f;
    if (!mpu.ok) return responder("calib_imu: MPU-6050 ausente (veja scan)");
    if (fabsf(giro) < 5.0f)
      return responder("calib_imu: rumo mudou so %.1f graus: o robo girou? (precisa estar no CHAO)", giro);
    if (giro < 0.0f) {                                  // virou para a esquerda e o rumo caiu: sinal invertido
      P.imu_inv = 1.0f - P.imu_inv;
      mpu.rumo_graus = -mpu.rumo_graus;
    }
    return responder("calib_imu: girou %.0f graus para a esquerda; imu_inv=%d (use \"salvar\" para gravar)",
                     fabsf(giro), (int)P.imu_inv);
  }
  if (!calib) return;
  if (labs(cru) < 20) {
    responder("calib_enc: encoder %s sem sinal; sentido dele nao mudou", nome);
  } else {
    float inv = ((cru > 0) == (teste.pwm > 0)) ? 0.0f : 1.0f;   // + no comando tem de dar + na contagem
    if (m == 0) P.inv_enc_a = inv; else P.inv_enc_b = inv;
    responder("calib_enc: inv_enc_%s=%d (use \"salvar\" para gravar)", m == 0 ? "a" : "b", (int)inv);
  }
  if (m == 0) {
    iniciar_teste(1, teste.pwm, teste.dur_ms / 1000.0f, true);
  } else {
    aplicar_parametros();
    responder("calib_enc: fim. Agora o comando + deve dar contagem + nos dois motores");
  }
}

// ================================================================ flash (NVS)
static void carregar_parametros() {
  param_padrao(P);
  nvs.begin("robo", true);
  for (int i = 0; i < N_PARAMS; i++) {
    float* p = param_ptr(P, DEF_PARAMS[i]);
    float v = nvs.getFloat(DEF_PARAMS[i].nome, *p);
    if (v >= DEF_PARAMS[i].minimo && v <= DEF_PARAMS[i].maximo) *p = v;
  }
  nvs.end();
}
static void salvar_parametros() {
  nvs.begin("robo", false);
  int n = 0;
  for (int i = 0; i < N_PARAMS; i++)
    if (nvs.putFloat(DEF_PARAMS[i].nome, *param_ptr(P, DEF_PARAMS[i])) == sizeof(float)) n++;
  nvs.end();
  responder("salvo: %d de %d parametros na flash", n, N_PARAMS);
}

// ================================================================ comandos de texto
static void listar_parametros(const char* filtro) {
  for (int i = 0; i < N_PARAMS; i++) {
    if (filtro && strncmp(DEF_PARAMS[i].nome, filtro, strlen(filtro)) != 0) continue;
    responder("%s=%g", DEF_PARAMS[i].nome, *param_ptr(P, DEF_PARAMS[i]));
  }
}

// "meta|nome|min|max|padrao|ajuda": a pagina do Pi monta a tabela de parametros com isso
static void listar_meta(const char* filtro) {
  for (int i = 0; i < N_PARAMS; i++) {
    const DefParam& d = DEF_PARAMS[i];
    if (filtro && strncmp(d.nome, filtro, strlen(filtro)) != 0) continue;
    responder("meta|%s|%g|%g|%g|%s", d.nome, d.minimo, d.maximo, d.padrao, d.ajuda);
  }
}

static void info() {
  responder("versao %s | modo %d | falhas 0x%02X | malha %s | ponte %s", VERSAO, modo, falhas,
            P.malha > 0.5f ? "fechada(PI)" : "aberta", digitalRead(PINO_NSLEEP) ? "LIGADA" : "desligada");
  responder("i2c: PCA9685 %s, INA219 %s, MPU-6050 %s, ToF %s", pca.ok ? "ok" : "--", ina.ok ? "ok" : "--",
            mpu.ok ? "ok" : "--", tof.ok ? tof.modelo() : "--");
  responder("bateria %.2f V, %.0f mA | rumo %.1f graus | tof %u mm", ina.tensao_v, ina.corrente_ma, mpu.rumo_graus,
            tof.mm);
  responder("encoders A %ld, B %ld | pwm A %+.2f, B %+.2f | roda esq = motor %s", (long)ler_contagem(0),
            (long)ler_contagem(1), pwm_atual[0], pwm_atual[1], m_esq() == 0 ? "A" : "B");
  for (uint8_t i = 0; i < NUM_SERVOS; i++)
    responder("servo %d (canal %d%s): %s, em %.1f, alvo %.1f graus (limites %g..%g, repouso %g)", i + 1, canal_pca(i),
              i == servo_garra() ? ", garra" : "", servo[i].ligado ? "ligado" : "solto", servo[i].atual, servo[i].alvo,
              P.s_min[i], P.s_max[i], P.s_rep[i]);
}

static void scan() {
  int n = 0;
  for (uint8_t e = 1; e < 127; e++)
    if (i2c::existe(e)) {
      const char* nome = e == END_INA219 ? "INA219" : e == END_MPU6050 ? "MPU-6050" : e == END_TOF ? "ToF (VL53L1X/L0X)"
                       : e == (uint8_t)P.pca_end ? "PCA9685" : e == 0x70 ? "PCA9685 (all-call)" : "?";
      responder("scan: 0x%02X %s", e, nome);
      n++;
    }
  responder("scan: %d dispositivo(s). Esperados: 0x29 ToF, 0x40 INA219, 0x%02X PCA9685, 0x68 MPU-6050", n,
            (int)P.pca_end);
}

// Le N bytes crus de um registrador (diagnostico): "i2c 0x29 0xC0 1" (registrador de 8 bits) ou
// "i2c16 0x29 0x010F 2" (registrador de 16 bits, como no VL53L1X)
static void ler_i2c_cru(const char* se, const char* sr, const char* sn, bool reg16) {
  long e = strtol(se, nullptr, 0), r = strtol(sr, nullptr, 0), n = sn ? strtol(sn, nullptr, 0) : 1;
  if (e < 1 || e > 127 || n < 1 || n > 16) return responder("uso: i2c END REG [N]  |  i2c16 END REG [N]");
  Wire.beginTransmission((uint8_t)e);
  if (reg16) Wire.write((uint8_t)(r >> 8));
  Wire.write((uint8_t)(r & 0xFF));
  if (Wire.endTransmission(false) != 0 || Wire.requestFrom((uint8_t)e, (uint8_t)n) != n)
    return responder("i2c 0x%02lX reg 0x%lX: sem resposta", e, r);
  char txt[64] = {0};
  for (long i = 0; i < n; i++) snprintf(txt + strlen(txt), sizeof txt - strlen(txt), " %02X", Wire.read());
  responder("i2c 0x%02lX reg 0x%lX:%s", e, r, txt);
}

// "pca": le do proprio PCA9685 o pulso que cada canal esta mandando (prova se o problema e software ou fio/servo)
static void diag_pca() {
  if (!pca.ok) return responder("pca: PCA9685 ausente (0x%02X). Veja scan", (int)P.pca_end);
  uint8_t m1 = 0, pre = 0;
  i2c::ler(pca.end, 0x00, &m1, 1);
  i2c::ler(pca.end, 0xFE, &pre, 1);
  responder("pca: MODE1=0x%02X (%s) PRESCALE=%d (~%.1f Hz)", m1, (m1 & 0x10) ? "DORMINDO!" : "ativo", pre,
            27000000.0f / (4096.0f * (pre + 1)));
  for (uint8_t c = 0; c < 16; c++) {
    uint8_t r[4];
    if (!i2c::ler(pca.end, (uint8_t)(0x06 + 4 * c), r, 4)) { responder("pca: canal %d sem resposta", c); continue; }
    int servo = 0;
    for (uint8_t i = 0; i < NUM_SERVOS; i++) if (canal_pca(i) == c) servo = i + 1;
    bool desl = r[3] & 0x10;
    uint16_t on = (uint16_t)(r[0] | ((r[1] & 0x0F) << 8)), off = (uint16_t)(r[2] | ((r[3] & 0x0F) << 8));
    float us = desl ? 0.0f : (float)((off - on) & 0x0FFF) * pca.tick_us;
    if (!servo && (desl || us == 0.0f)) continue;           // canal sem servo e sem pulso: nao mostra
    if (desl || us == 0.0f)
      responder("pca: canal %2d (servo %d): sem pulso (servo solto)", c, servo);
    else if (servo)
      responder("pca: canal %2d (servo %d): pulso %.0f us = %.1f graus", c, servo, us,
                (us - P.s_us0[servo - 1]) * 180.0f / (P.s_us180[servo - 1] - P.s_us0[servo - 1]));
    else
      responder("pca: canal %2d (sem servo configurado!): pulso %.0f us", c, us);
  }
}

static void ajuda() {
  responder("--- comandos (um por linha) ---");
  responder("info | scan | tel | params [prefixo] | params_info [prefixo] | ajuda");
  responder("p NOME [VALOR]  le/muda parametro (vale na hora) | salvar | padrao");
  responder("servo N GRAUS | servo N off | servos on|off | repouso | garra abrir|fechar");
  responder("braco G1 G2 [G3 G4]  (servos 1..4) | marcar N min|max|rep|aberta|fechada");
  responder("motor a|b PWM [SEG]  (teste, PWM -1..1, max 5 s) | calib_enc | calib_imu | parar | zerar");
  responder("i2c END REG [N] | i2c16 END REG [N]  (le registrador cru) | pca  (pulso de cada canal do PCA9685)");
}

// Le um numero do texto; devolve false se nao for numero
static bool numero(const char* s, float* v) {
  if (!s || !*s) return false;
  char* fim;
  *v = strtof(s, &fim);
  return fim != s && *fim == '\0';
}

static void comando(char* linha) {
  char* tok[6] = {0};
  int n = 0;
  for (char* t = strtok(linha, " \t"); t && n < 6; t = strtok(nullptr, " \t")) tok[n++] = t;
  if (n == 0) return;
  const char* c = tok[0];
  float v = 0, v2 = 0;

  if (!strcmp(c, "ajuda") || !strcmp(c, "help") || !strcmp(c, "?")) return ajuda();
  if (!strcmp(c, "info")) return info();
  if (!strcmp(c, "scan")) return scan();
  if (!strcmp(c, "pca")) return diag_pca();
  if (!strcmp(c, "i2c") || !strcmp(c, "i2c16")) {
    if (n < 3) return responder("uso: i2c END REG [N]  |  i2c16 END REG [N]");
    return ler_i2c_cru(tok[1], tok[2], n > 3 ? tok[3] : nullptr, c[3] == '1');
  }
  if (!strcmp(c, "params")) return listar_parametros(n > 1 ? tok[1] : nullptr);
  if (!strcmp(c, "params_info")) return listar_meta(n > 1 ? tok[1] : nullptr);
  if (!strcmp(c, "tel")) {
    return responder("tel enc %ld %ld pwm %+.2f %+.2f bat %.2f %.0fmA rumo %.1f tof %u modo %d falhas 0x%02X",
                     (long)ler_contagem(0), (long)ler_contagem(1), pwm_atual[0], pwm_atual[1], ina.tensao_v,
                     ina.corrente_ma, mpu.rumo_graus, tof.mm, modo, falhas);
  }
  if (!strcmp(c, "p")) {
    if (n < 2) return responder("uso: p NOME [VALOR]");
    int i = param_indice(tok[1]);
    if (i < 0) return responder("erro: parametro '%s' nao existe (veja \"params\")", tok[1]);
    if (n >= 3) {
      if (!numero(tok[2], &v)) return responder("erro: '%s' nao e numero", tok[2]);
      int r = param_mudar(P, tok[1], v);
      if (r == 2) return responder("erro: %s fora da faixa %g..%g", tok[1], DEF_PARAMS[i].minimo, DEF_PARAMS[i].maximo);
      aplicar_parametros();
      if (!strcmp(tok[1], "pca_end")) { pca.ok = false; i2c_procurar(true); }
      if (!strcmp(tok[1], "servo_saida") || strstr(tok[1], "_canal")) {   // canal antigo fica sem pulso
        for (uint8_t k = 0; k < 16; k++) pca.pulso(k, 0);
        servos_reenviar();
      }
      if (!strcmp(tok[1], "inv_a")) responder("inv_enc_a=%g", P.inv_enc_a);
      if (!strcmp(tok[1], "inv_b")) responder("inv_enc_b=%g", P.inv_enc_b);
    }
    responder("%s=%g", tok[1], *param_ptr(P, DEF_PARAMS[i]));
    if (n < 3) responder("  (%s; faixa %g..%g, padrao %g)", DEF_PARAMS[i].ajuda, DEF_PARAMS[i].minimo,
                         DEF_PARAMS[i].maximo, DEF_PARAMS[i].padrao);
    return;
  }
  if (!strcmp(c, "salvar")) return salvar_parametros();
  if (!strcmp(c, "padrao")) {
    param_padrao(P);
    aplicar_parametros();
    servos_reenviar();
    return responder("parametros no padrao do firmware (na RAM; \"salvar\" para gravar)");
  }
  if (!strcmp(c, "servo")) {
    if (n < 3 || !numero(tok[1], &v) || v < 1 || v > NUM_SERVOS) return responder("uso: servo N GRAUS | servo N off");
    uint8_t i = (uint8_t)v - 1;
    if (!strcmp(tok[2], "off")) { servo_soltar(i); return responder("servo %d solto", i + 1); }
    if (!numero(tok[2], &v2)) return responder("erro: '%s' nao e numero", tok[2]);
    servo_mover(i, v2);
    return responder("servo %d alvo %.1f", i + 1, servo[i].alvo);
  }
  if (!strcmp(c, "servos")) {
    bool liga = n > 1 && !strcmp(tok[1], "on");
    for (uint8_t i = 0; i < NUM_SERVOS; i++) {
      if (liga) servo_mover(i, servo[i].ligado ? servo[i].alvo : P.s_rep[i]);
      else servo_soltar(i);
    }
    return responder(liga ? "servos ligados" : "servos soltos");
  }
  if (!strcmp(c, "repouso")) {
    for (uint8_t i = 0; i < NUM_SERVOS; i++) servo_mover(i, P.s_rep[i]);
    return responder("servos indo para o repouso");
  }
  if (!strcmp(c, "garra")) {
    if (n < 2) return responder("uso: garra abrir|fechar");
    bool abrir = !strcmp(tok[1], "abrir") || !strcmp(tok[1], "open");
    uint8_t g = servo_garra();
    servo_mover(g, abrir ? P.garra_aberta : P.garra_fechada);
    return responder("garra %s (servo %d alvo %.1f)", abrir ? "abrindo" : "fechando", g + 1, servo[g].alvo);
  }
  if (!strcmp(c, "braco")) {
    for (int k = 1; k < n && k <= NUM_SERVOS; k++)
      if (numero(tok[k], &v)) servo_mover((uint8_t)(k - 1), v);
    return responder("braco alvo %.1f %.1f %.1f %.1f", servo[0].alvo, servo[1].alvo, servo[2].alvo, servo[3].alvo);
  }
  if (!strcmp(c, "marcar")) {           // grava a posicao ATUAL do servo como limite/repouso
    if (n < 3 || !numero(tok[1], &v) || v < 1 || v > NUM_SERVOS) return responder("uso: marcar N min|max|rep|aberta|fechada");
    uint8_t i = (uint8_t)v - 1;
    if (!servo[i].ligado) return responder("erro: servo %d esta solto; mova ele ate a posicao antes de marcar", i + 1);
    float g = roundf(servo[i].atual * 10.0f) / 10.0f;
    char nome[16];
    if (!strcmp(tok[2], "aberta") || !strcmp(tok[2], "fechada")) snprintf(nome, sizeof nome, "garra_%s", tok[2]);
    else snprintf(nome, sizeof nome, "s%d_%s", i + 1, tok[2]);
    if (param_mudar(P, nome, g) != 0) return responder("erro: nao deu para marcar %s", nome);
    return responder("%s=%g", nome, g);
  }
  if (!strcmp(c, "motor")) {
    if (n < 3 || (strcmp(tok[1], "a") && strcmp(tok[1], "b")) || !numero(tok[2], &v))
      return responder("uso: motor a|b PWM [SEG]   (PWM -1..1; robo SUSPENSO)");
    float seg = (n > 3 && numero(tok[3], &v2)) ? v2 : 1.0f;
    seg = seg < 0.1f ? 0.1f : (seg > 5.0f ? 5.0f : seg);
    iniciar_teste(tok[1][0] == 'a' ? 0 : 1, ctrl::limitar(v, 1.0f), seg, false);
    return responder("motor %c pwm %+.2f por %.1f s (limitado a duty_max %.2f)", tok[1][0] - 32, v, seg, P.duty_max);
  }
  if (!strcmp(c, "calib_enc")) {
    responder("calib_enc: gira A e depois B para FRENTE (pwm +0.4, 1 s cada). Robo SUSPENSO");
    iniciar_teste(0, 0.4f, 1.0f, true);
    return;
  }
  if (!strcmp(c, "calib_imu")) {
    responder("calib_imu: robo no CHAO, gira para a esquerda (roda direita +0.5 por 1 s) e acerta o sinal do rumo."
              " Antes: sentido dos motores certo (motor a/b + = roda para FRENTE)");
    iniciar_teste(m_dir(), 0.5f, 1.0f, false);
    teste.calib_imu = true;
    return;
  }
  if (!strcmp(c, "parar")) {
    parar_teste(nullptr);
    entrar_espera();
    return responder("parado (ESPERA)");
  }
  if (!strcmp(c, "zerar")) {
    noInterrupts();
    contagem[0] = 0;
    contagem[1] = 0;
    interrupts();
    if (modo == proto::MODO_ESPERA && !teste.ativo) mpu.calibrar();
    mpu.rumo_graus = 0.0f;
    rumo.zerar();
    return responder("encoders e rumo zerados");
  }
  responder("comando desconhecido: '%s' (digite ajuda)", c);
}

// ================================================================ protocolo binario
static void tratar_quadro(const proto::Quadro& q) {
  t_ultimo_quadro = millis();
  ja_teve_quadro = true;
  falhas &= (uint8_t)~proto::FALHA_WATCHDOG;
  switch (q.tipo) {
    case proto::CMD_VEL:
      if (q.len >= 4 && modo != proto::MODO_ESPERA && !teste.ativo) {   // em ESPERA o comando e ignorado
        v_cmd = proto::le_i16(q.carga) / 1000.0f;
        w_cmd = proto::le_i16(q.carga + 2) / 1000.0f;
      }
      break;
    case proto::MODE:
      if (q.len >= 1) {
        if (q.carga[0] == proto::MODO_ESPERA) {
          entrar_espera();
        } else if (q.carga[0] == proto::MODO_AUTONOMO || q.carga[0] == proto::MODO_MANUAL) {
          if (modo == proto::MODO_ESPERA) { for (uint8_t m = 0; m < 2; m++) { pi[m].zerar(); ref_rampa[m] = 0; } }
          modo = q.carga[0];
          digitalWrite(PINO_NSLEEP, HIGH);
        }
      }
      break;
    case proto::TEXTO: {
      char linha[proto::MAX_CARGA + 1];
      memcpy(linha, q.carga, q.len);
      linha[q.len] = '\0';
      resposta_em_quadro = true;
      comando(linha);
      break;
    }
    default:                                            // HEARTBEAT e outros: so alimentam o watchdog
      break;
  }
}

static void enviar_telemetria() {
  uint8_t carga[proto::TAM_TELEMETRIA];
  uint16_t bat_mv = ina.ok ? (uint16_t)(ina.tensao_v * 1000.0f) : 0;
  proto::carga_telemetria(carga, ler_contagem(m_esq()), ler_contagem(m_dir()), vel[m_esq()].w * P.raio,
                          vel[m_dir()].w * P.raio, bat_mv, modo, falhas, mpu.rumo_graus, tof.ok ? tof.mm : 0);
  enviar_quadro(proto::TELEMETRIA, carga, proto::TAM_TELEMETRIA, false);
}

static void enviar_status() {
  uint8_t carga[proto::TAM_STATUS];
  float g[NUM_SERVOS];
  for (uint8_t i = 0; i < NUM_SERVOS; i++) g[i] = servo[i].atual;
  uint8_t lig = 0;
  for (uint8_t i = 0; i < NUM_SERVOS; i++) lig |= servo[i].ligado ? (1 << i) : 0;
  uint8_t flags = (P.malha > 0.5f ? proto::FLAG_MALHA_FECHADA : 0) | (teste.ativo ? proto::FLAG_TESTE : 0) |
                  (digitalRead(PINO_NSLEEP) ? proto::FLAG_PONTE : 0);
  proto::carga_status(carga, g, lig, ina.corrente_ma, pwm_atual[0], pwm_atual[1], i2c_bits(), flags,
                      (uint16_t)leitor.erros_crc(), millis());
  enviar_quadro(proto::STATUS, carga, proto::TAM_STATUS, false);
}

// ================================================================ setup / loop
void setup() {
  pinMode(PINO_NSLEEP, OUTPUT);
  digitalWrite(PINO_NSLEEP, LOW);                       // ponte desligada ate o Pi mandar MODE
  pinMode(PINO_ENC_VCC, OUTPUT);
  pinMode(PINO_ENC_GND, OUTPUT);
  digitalWrite(PINO_ENC_GND, LOW);
  digitalWrite(PINO_ENC_VCC, HIGH);

  carregar_parametros();

  for (uint8_t m = 0; m < 2; m++) {
    pwm_iniciar(PINO_IN1[m], canal_motor(m, 0), PWM_FREQ_HZ, PWM_BITS);
    pwm_iniciar(PINO_IN2[m], canal_motor(m, 1), PWM_FREQ_HZ, PWM_BITS);
    pinMode(PINO_CH1[m], INPUT);
    pinMode(PINO_CH2[m], INPUT);
    estado_enc[m] = (uint8_t)((digitalRead(PINO_CH1[m]) << 1) | digitalRead(PINO_CH2[m]));
  }
  soltar_motores();
  attachInterrupt(digitalPinToInterrupt(ENC_A_CH1), isr_enc_a, CHANGE);
  attachInterrupt(digitalPinToInterrupt(ENC_A_CH2), isr_enc_a, CHANGE);
  attachInterrupt(digitalPinToInterrupt(ENC_B_CH1), isr_enc_b, CHANGE);
  attachInterrupt(digitalPinToInterrupt(ENC_B_CH2), isr_enc_b, CHANGE);
  aplicar_parametros();

  for (uint8_t i = 0; i < NUM_SERVOS; i++) {
    if (SERVO_GPIO[i] == SEM_GPIO) continue;
    pwm_iniciar(SERVO_GPIO[i], canal_servo(i), SERVO_FREQ_HZ, SERVO_PWM_BITS);
    pwm_escrever(SERVO_GPIO[i], canal_servo(i), 0);
  }

  PORTA.setTxBufferSize(1024);                         // antes do begin(): respostas longas nao travam o laco
#if USAR_UART2
  PORTA.begin(BAUD_PI, SERIAL_8N1, PINO_UART2_RX, PINO_UART2_TX);
#else
  PORTA.begin(BAUD_PI);
#endif

  Wire.begin(I2C_SDA, I2C_SCL, I2C_HZ);
  Wire.setTimeOut(10);
  i2c_procurar(false);
  if (P.servo_boot > 0.5f)
    for (uint8_t i = 0; i < NUM_SERVOS; i++) servo_mover(i, P.s_rep[i]);

  entrar_espera();
  t_ultimo_quadro = millis();
  responder("ESP32 robo %s pronto. i2c: PCA %s INA %s MPU %s ToF %s. Digite ajuda.", VERSAO, pca.ok ? "ok" : "--",
            ina.ok ? "ok" : "--", mpu.ok ? "ok" : "--", tof.ok ? "ok" : "--");
}

void loop() {
  // 1) entrada: quadros do Pi e, se o Pi nao estiver falando binario, linhas de texto (Monitor Serial)
  static char linha[96];
  static uint8_t n_linha = 0;
  while (PORTA.available()) {
    uint8_t b = (uint8_t)PORTA.read();
    if (leitor.alimentar(b)) tratar_quadro(leitor.quadro());
    bool texto_permitido = !ja_teve_quadro || millis() - t_ultimo_quadro > 2000;
    if (b == '\n' || b == '\r') {
      if (n_linha && texto_permitido) {
        linha[n_linha] = '\0';
        resposta_em_quadro = false;
        comando(linha);
      }
      n_linha = 0;
    } else if (b >= 0x20 && b < 0x7F && n_linha < sizeof(linha) - 1) {
      linha[n_linha++] = (char)b;
    } else {
      n_linha = 0;                                      // byte binario: nao e linha de texto
    }
  }

  uint32_t agora = millis();

  // 2) watchdog: sem quadro valido -> ESPERA (o teste de motor tem tempo proprio e nao depende do Pi)
  if (agora - t_ultimo_quadro > (uint32_t)P.watchdog) {
    if (modo != proto::MODO_ESPERA) entrar_espera();
    falhas |= proto::FALHA_WATCHDOG;
  }

  // 3) controle a 100 Hz
  static uint32_t t_ctrl = 0;
  if (agora - t_ctrl >= 10) {
    float dt = (agora - t_ctrl) / 1000.0f;
    if (t_ctrl == 0 || dt > 0.1f) dt = 0.01f;
    t_ctrl = agora;
    float w_med[2];
    for (uint8_t m = 0; m < 2; m++) w_med[m] = vel[m].passo(ler_contagem(m), dt);
    bool parado = !teste.ativo && (modo == proto::MODO_ESPERA || (v_cmd == 0.0f && w_cmd == 0.0f)) &&
                  fabsf(w_med[0]) < 0.2f && fabsf(w_med[1]) < 0.2f;
    mpu.passo(dt, P.imu_inv > 0.5f, parado);
    tof.passo();

    if (teste.ativo) {
      acionar(teste.m, teste.pwm);
      acionar(1 - teste.m, 0.0f);
      if (agora - teste.t0 >= teste.dur_ms) fim_teste();
    } else if (modo != proto::MODO_ESPERA) {
      // manter o rumo: o giroscopio corrige o w (anda reto com w = 0, gira o angulo pedido)
      float w_ef = w_cmd;
      if (P.rumo_malha > 0.5f && mpu.ok) {
        w_ef = rumo.passo(v_cmd, w_cmd, mpu.rumo_graus * (float)M_PI / 180.0f, dt);
        if (rumo.desistiu && !avisou_rumo)
          responder("rumo: erro preso em %.0f graus por 1,5 s; correcao desligada ate parar. imu_inv certo? "
                    "(calib_imu) roda travada ou sem forca?", P.rumo_erro);
        avisou_rumo = rumo.desistiu;
      } else {
        rumo.zerar();
      }
      float ref[2];                                     // por MOTOR (0 = A, 1 = B)
      ctrl::cinematica_inversa(v_cmd, w_ef, P.raio, P.bitola, &ref[m_esq()], &ref[m_dir()]);
      for (uint8_t m = 0; m < 2; m++) {
        if (P.malha > 0.5f) {
          acionar(m, pi[m].passo(ref[m], w_med[m], dt));
        } else {                                        // malha aberta: PWM proporcional a velocidade pedida
          float r = ctrl::limitar(ref[m], P.wmax);
          ref_rampa[m] += ctrl::limitar(r - ref_rampa[m], P.acel * dt);
          float u = (m == 0 ? P.ganho_a : P.ganho_b) * ref_rampa[m] / P.k_planta;
          if (fabsf(u) < 1e-3f) u = 0.0f;
          else if (P.zona_morta > 0) u = copysignf(P.zona_morta + (1.0f - P.zona_morta) * fminf(fabsf(u), 1.0f), u);
          acionar(m, u);
        }
      }
    }
  }

  // 4) servos a 50 Hz
  static uint32_t t_servo = 0;
  if (agora - t_servo >= 20) {
    float dt = t_servo ? (agora - t_servo) / 1000.0f : 0.02f;
    t_servo = agora;
    servos_passo(dt > 0.1f ? 0.1f : dt);
  }

  // 5) bateria a 10 Hz
  static uint32_t t_ina = 0;
  if (agora - t_ina >= 100) {
    t_ina = agora;
    ina.ler(P.shunt);
    bool baixa = ina.ok && P.bat_min > 0 && ina.tensao_v > 1.0f && ina.tensao_v < P.bat_min;
    falhas = baixa ? (falhas | proto::FALHA_BATERIA) : (falhas & (uint8_t)~proto::FALHA_BATERIA);
    if (teste.ativo) { teste.soma_ma += ina.corrente_ma; teste.n_ma++; }
  }

  // 6) procura sensor I2C ausente a cada 2 s, so com tudo parado (o ToF demora ~50 ms para iniciar)
  static uint32_t t_proc = 0;
  if (agora - t_proc >= 2000) {
    t_proc = agora;
    if (modo == proto::MODO_ESPERA && !teste.ativo && i2c_bits() != 0x0F) i2c_procurar(true);
    falhas = i2c_bits() == 0x0F ? (falhas & (uint8_t)~proto::FALHA_I2C) : (falhas | proto::FALHA_I2C);
  }

  // 7) telemetria a 50 Hz e status a 5 Hz (so quando o Pi esta falando binario: nao suja o Monitor Serial)
  static uint32_t t_tel = 0, t_st = 0;
  if (ja_teve_quadro && agora - t_tel >= 20) { t_tel = agora; enviar_telemetria(); }
  if (ja_teve_quadro && agora - t_st >= 200) { t_st = agora; enviar_status(); }
}
