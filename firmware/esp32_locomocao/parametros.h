// ============================================================================
// parametros.h — TUDO o que se calibra, com o valor padrao, o minimo, o maximo e a explicacao.
//
// Mudar com o robo ligado: pagina do Pi (controle/painel_robo.py) ou comando de texto "p nome valor".
// A mudanca vale na hora (so na RAM). "salvar" grava na flash (NVS) e vale nos proximos boots.
// "padrao" volta tudo ao valor daqui (na RAM; "salvar" depois, se quiser manter).
// Depois de calibrar, copie os valores bons para a coluna "padrao" aqui embaixo e faca commit:
// assim um ESP32 novo ja nasce calibrado.
//
// C++ puro (sem Arduino): testado no computador por firmware/teste_host/teste_parametros.cpp.
// ============================================================================
#pragma once
#include <math.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>

struct Parametros {
  // ------------------------------------------------------------ rodas
  float malha, motor_esq, inv_a, inv_b, inv_enc_a, inv_enc_b, troca_enc, ganho_a, ganho_b;
  float zona_morta, duty_max, k_planta, kp, ki, ff, tau, cpr, raio, bitola, acel, wmax, watchdog;
  // ------------------------------------------------------------ servos 1..4 (canal do PCA9685 em s<N>_canal)
  float s_canal[4], s_min[4], s_max[4], s_rep[4], s_us0[4], s_us180[4], s_vel[4];
  float garra_servo, garra_aberta, garra_fechada, servo_saida, pca_end, servo_boot;
  // ------------------------------------------------------------ sensores
  float shunt, bat_min, imu_inv;
  // ------------------------------------------------------------ manter o rumo pelo giroscopio
  float rumo_malha, rumo_kp, rumo_ki, rumo_corr, rumo_erro;
};

struct DefParam {
  const char* nome;      // nome no comando "p" e chave na flash (NVS: no maximo 15 letras)
  size_t off;            // posicao do float dentro de Parametros
  float padrao, minimo, maximo;
  const char* ajuda;
};

#define PR_(campo) offsetof(Parametros, campo)
#define PV_(campo, i) (offsetof(Parametros, campo) + (i) * sizeof(float))

// Os "padrao" de servo sao conservadores (meio do curso) ate alguem medir os limites de verdade.
static const DefParam DEF_PARAMS[] = {
  // nome          campo                padrao    min      max      ajuda
  {"malha",        PR_(malha),           0,        0,       1,       "0 = malha aberta (PWM direto, sem encoder); 1 = PI com encoder"},
  {"motor_esq",    PR_(motor_esq),       1,        0,       1,       "qual motor e a roda ESQUERDA: 0 = A (IN1/IN2), 1 = B (IN3/IN4). Medido 09/12: B"},
  {"inv_a",        PR_(inv_a),           0,        0,       1,       "1 = inverte o motor A (roda ia para tras com comando +). Inverte o encoder junto"},
  {"inv_b",        PR_(inv_b),           1,        0,       1,       "1 = inverte o motor B. Inverte o encoder junto"},
  {"inv_enc_a",    PR_(inv_enc_a),       1,        0,       1,       "1 = inverte a contagem do encoder A (o comando calib_enc acerta sozinho)"},
  {"inv_enc_b",    PR_(inv_enc_b),       1,        0,       1,       "1 = inverte a contagem do encoder B (o comando calib_enc acerta sozinho)"},
  {"troca_enc",    PR_(troca_enc),       0,        0,       1,       "1 = encoders cruzados: o do motor A esta nos GPIO 36/39 e o do B nos 34/35 (09/12: sim; 10/12: nao)"},
  {"ganho_a",      PR_(ganho_a),         1,        0,       2,       "malha aberta: multiplica o PWM do motor A (acerta o robo para andar reto)"},
  {"ganho_b",      PR_(ganho_b),         1,        0,       2,       "malha aberta: multiplica o PWM do motor B"},
  {"zona_morta",   PR_(zona_morta),      0,        0,       0.8f,    "PWM minimo (0..1) que ja faz a roda girar; abaixo disso ela so chia"},
  {"duty_max",     PR_(duty_max),        0.8f,     0.05f,   1,       "limite do PWM (0..1). Comece baixo nos testes"},
  {"k_planta",     PR_(k_planta),        17.8f,    1,       200,     "rad/s da roda com PWM 1 (malha aberta e feedforward do PI)"},
  {"kp",           PR_(kp),              0.0375f,  0,       2,       "PI: ganho proporcional [s/rad]"},
  {"ki",           PR_(ki),              0.375f,   0,       20,      "PI: ganho integral [1/rad]"},
  {"ff",           PR_(ff),              0.8f,     0,       1.5f,    "PI: fracao do feedforward"},
  {"tau",          PR_(tau),             0.10f,    0.01f,   2,       "PI: constante de tempo do motor [s]"},
  {"cpr",          PR_(cpr),             720,      1,       20000,   "contagens do encoder por volta da RODA (x4). Gire 1 volta a mao e leia"},
  {"raio",         PR_(raio),            0.03104f, 0.005f,  0.3f,    "raio da roda [m]. Medido 25/11: 19,5 cm por volta"},
  {"bitola",       PR_(bitola),          0.120f,   0.03f,   1,       "distancia entre os centros das rodas [m] (estimativa; medir)"},
  {"acel",         PR_(acel),            40,       1,       1000,    "rampa: aceleracao maxima de cada roda [rad/s^2]"},
  {"wmax",         PR_(wmax),            16,       1,       100,     "velocidade maxima de cada roda [rad/s]"},
  {"watchdog",     PR_(watchdog),        250,      100,     3000,    "ms sem quadro do Pi -> para tudo (ESPERA)"},

  {"s1_canal",     PV_(s_canal, 0),      1,        0,       15,      "servo 1: canal do PCA9685 (0..15). 10/12: o teste da eletronica usa 1, 2, 14 e 15"},
  {"s1_min",      PV_(s_min, 0),   45,       0,      180,    "servo 1: menor angulo permitido [graus]"},
  {"s1_max",      PV_(s_max, 0),   135,      0,      180,    "servo 1: maior angulo permitido [graus]"},
  {"s1_rep",      PV_(s_rep, 0),   90,       0,      180,    "servo 1: posicao de repouso [graus]"},
  {"s1_us0",      PV_(s_us0, 0),   500,      300,    1500,   "servo 1: pulso em 0 graus [us]"},
  {"s1_us180",    PV_(s_us180, 0), 2500,     1500,   2800,   "servo 1: pulso em 180 graus [us]"},
  {"s1_vel",      PV_(s_vel, 0),   60,       0,      600,    "servo 1: velocidade maxima [graus/s]; 0 = vai direto"},
  {"s2_canal",     PV_(s_canal, 1),      0,        0,       15,      "servo 2: canal do PCA9685 (0..15). Canais fisicos em uso: 1, 0, 14 e 15"},
  {"s2_min",      PV_(s_min, 1),   45,       0,      180,    "servo 2: menor angulo permitido [graus]"},
  {"s2_max",      PV_(s_max, 1),   135,      0,      180,    "servo 2: maior angulo permitido [graus]"},
  {"s2_rep",      PV_(s_rep, 1),   90,       0,      180,    "servo 2: posicao de repouso [graus]"},
  {"s2_us0",      PV_(s_us0, 1),   500,      300,    1500,   "servo 2: pulso em 0 graus [us]"},
  {"s2_us180",    PV_(s_us180, 1), 2500,     1500,   2800,   "servo 2: pulso em 180 graus [us]"},
  {"s2_vel",      PV_(s_vel, 1),   60,       0,      600,    "servo 2: velocidade maxima [graus/s]; 0 = vai direto"},
  {"s3_canal",     PV_(s_canal, 2),      14,       0,       15,      "servo 3: canal do PCA9685 (0..15). 10/12: o teste da eletronica usa 1, 2, 14 e 15"},
  {"s3_min",      PV_(s_min, 2),   45,       0,      180,    "servo 3: menor angulo permitido [graus]"},
  {"s3_max",      PV_(s_max, 2),   135,      0,      180,    "servo 3: maior angulo permitido [graus]"},
  {"s3_rep",      PV_(s_rep, 2),   90,       0,      180,    "servo 3: posicao de repouso [graus]"},
  {"s3_us0",      PV_(s_us0, 2),   500,      300,    1500,   "servo 3: pulso em 0 graus [us]"},
  {"s3_us180",    PV_(s_us180, 2), 2500,     1500,   2800,   "servo 3: pulso em 180 graus [us]"},
  {"s3_vel",      PV_(s_vel, 2),   60,       0,      600,    "servo 3: velocidade maxima [graus/s]; 0 = vai direto"},
  {"s4_canal",     PV_(s_canal, 3),      15,       0,       15,      "servo 4: canal do PCA9685 (0..15). 10/12: o teste da eletronica usa 1, 2, 14 e 15"},
  {"s4_min",      PV_(s_min, 3),   45,       0,      180,    "servo 4: menor angulo permitido [graus]"},
  {"s4_max",      PV_(s_max, 3),   135,      0,      180,    "servo 4: maior angulo permitido [graus]"},
  {"s4_rep",      PV_(s_rep, 3),   90,       0,      180,    "servo 4: posicao de repouso [graus]"},
  {"s4_us0",      PV_(s_us0, 3),   500,      300,    1500,   "servo 4: pulso em 0 graus [us]"},
  {"s4_us180",    PV_(s_us180, 3), 2500,     1500,   2800,   "servo 4: pulso em 180 graus [us]"},
  {"s4_vel",      PV_(s_vel, 3),   60,       0,      600,    "servo 4: velocidade maxima [graus/s]; 0 = vai direto"},
  {"garra_servo",  PR_(garra_servo),     3,        1,       4,       "qual servo (1..4) e a garra: os botoes abrir/fechar movem ele"},
  {"garra_aberta", PR_(garra_aberta),    70,       0,       180,     "angulo do servo da garra com ela ABERTA [graus]"},
  {"garra_fechada",PR_(garra_fechada),   110,      0,       180,     "angulo do servo da garra com ela FECHADA [graus]"},
  {"servo_saida",  PR_(servo_saida),     0,        0,       2,       "0 = PCA9685 e GPIO 25/26/27 (servos 1-3) juntos; 1 = so PCA9685; 2 = so GPIO"},
  {"pca_end",      PR_(pca_end),         96,       64,      127,     "endereco I2C do PCA9685 em decimal (96 = 0x60, 64 = 0x40)"},
  {"servo_boot",   PR_(servo_boot),      0,        0,       1,       "1 = servos vao para o repouso ao ligar; 0 = soltos ate o 1o comando"},

  {"shunt",        PR_(shunt),           0.1f,     0.001f,  1,       "INA219: resistor shunt [ohm] (R100 = 0,1)"},
  {"bat_min",      PR_(bat_min),         10.5f,    0,       13,      "bateria abaixo disso [V] -> falha bateria_baixa (0 = desliga o aviso)"},
  {"imu_inv",      PR_(imu_inv),         0,        0,       1,       "1 = inverte o sinal do rumo do MPU-6050 (rumo + = girou para a esquerda)"},

  {"rumo_malha",   PR_(rumo_malha),      1,        0,       1,       "1 = usa o giroscopio (MPU-6050) para andar reto e girar o angulo certo; 0 = so as rodas"},
  {"rumo_kp",      PR_(rumo_kp),         3,        0,       20,      "manter rumo: rad/s de correcao por rad de erro [1/s]. Robo zigue-zagueia: diminua"},
  {"rumo_ki",      PR_(rumo_ki),         2,        0,       20,      "manter rumo: integral [1/s^2]; tira o desvio que sobra quando um motor e mais fraco"},
  {"rumo_corr",    PR_(rumo_corr),       1,        0,       5,       "manter rumo: correcao maxima [rad/s]"},
  {"rumo_erro",    PR_(rumo_erro),       20,       1,       90,      "manter rumo: erro maximo [graus]; preso no limite por 1,5 s -> desiste ate parar"},
};
#undef PR_
#undef PV_
static const int N_PARAMS = sizeof(DEF_PARAMS) / sizeof(DEF_PARAMS[0]);

inline float* param_ptr(Parametros& p, const DefParam& d) { return (float*)((char*)&p + d.off); }

inline int param_indice(const char* nome) {
  for (int i = 0; i < N_PARAMS; i++)
    if (strcmp(DEF_PARAMS[i].nome, nome) == 0) return i;
  return -1;
}

inline void param_padrao(Parametros& p) {
  memset(&p, 0, sizeof p);
  for (int i = 0; i < N_PARAMS; i++) *param_ptr(p, DEF_PARAMS[i]) = DEF_PARAMS[i].padrao;
}

// Muda um parametro. Devolve: 0 ok, 1 nome desconhecido, 2 valor fora da faixa (nao muda).
// Inverter o motor tambem inverte o encoder dele: a relacao fisica motor x encoder nao muda, so o
// que chamamos de "frente". Assim o PI continua com realimentacao negativa.
inline int param_mudar(Parametros& p, const char* nome, float valor) {
  int i = param_indice(nome);
  if (i < 0) return 1;
  const DefParam& d = DEF_PARAMS[i];
  if (!(valor >= d.minimo && valor <= d.maximo)) return 2;   // tambem recusa NaN
  float* ptr = param_ptr(p, d);
  bool chave = strncmp(nome, "inv_", 4) == 0 || strcmp(nome, "malha") == 0 || strcmp(nome, "motor_esq") == 0 || strcmp(nome, "troca_enc") == 0 || strcmp(nome, "garra_servo") == 0 ||
               strstr(nome, "_canal") != nullptr ||
               strcmp(nome, "servo_saida") == 0 || strcmp(nome, "servo_boot") == 0 || strcmp(nome, "imu_inv") == 0 ||
               strcmp(nome, "rumo_malha") == 0;
  if (chave) valor = roundf(valor);                          // 0/1/2: nada de 0,5
  float antes = *ptr;
  *ptr = valor;
  if (strcmp(nome, "inv_a") == 0 && antes != valor) p.inv_enc_a = 1.0f - p.inv_enc_a;
  if (strcmp(nome, "inv_b") == 0 && antes != valor) p.inv_enc_b = 1.0f - p.inv_enc_b;
  return 0;
}
