// Simula o PI de controle_roda.h contra a planta do relatorio G(s) = K/(tau s + 1) com encoder quantizado.
#include <cmath>
#include <cstdio>
#include "../esp32_locomocao/controle_roda.h"
#include "../esp32_locomocao/parametros.h"

static Parametros P;   // valores padrao do firmware (os mesmos que o ESP32 usa antes de calibrar)

struct Planta { float K, tau, w = 0, ang = 0; void passo(float u, float dt) { w += dt / tau * (K * u - w); ang += w * dt; } };

static int ensaio(float ref, float K_real, float tau_real, const char* nome) {
  // igual ao aplicar_parametros() do .ino (janela 5, alfa 0.5)
  ctrl::PIRoda pi{P.kp, P.ki, P.k_planta, P.tau, P.acel, P.wmax, P.zona_morta, P.ff, 5, 0.5f};
  ctrl::MedidorVelocidade med{P.cpr, 0.5f, 5};
  Planta p{K_real, tau_real};
  const float dt = 0.01f, sub = 0.0005f;
  float pico = 0, t95 = -1, soma_err = 0; int n_err = 0;
  for (int k = 0; k < 300; k++) {                       // 3 s
    long cont = (long)floorf(p.ang / (2 * M_PI) * P.cpr);
    float w = med.passo(cont, dt);
    float u = pi.passo(ref, w, dt);
    for (long j = 0; j < lroundf(dt / sub); j++) p.passo(u, sub);   // lround: (int)(0.01/0.0005) dava 19
    float t = k * dt;
    if (fabsf(p.w) > fabsf(pico)) pico = p.w;
    if (t95 < 0 && fabsf(p.w - ref) < 0.05f * fabsf(ref)) t95 = t;
    if (t > 2.0f) { soma_err += fabsf(p.w - ref); n_err++; }
  }
  float erro = soma_err / n_err / fabsf(ref) * 100, sobre = (fabsf(pico) - fabsf(ref)) / fabsf(ref) * 100;
  bool ok = erro < 3.0f && sobre < 15.0f && t95 > 0 && t95 < 1.0f;
  printf("%-34s ref %+6.1f rad/s: 95%% em %.2f s, sobressinal %4.1f%%, erro em regime %.2f%%  %s\n",
         nome, ref, t95, sobre, erro, ok ? "ok" : "FALHOU");
  return ok ? 0 : 1;
}

// Robo inteiro em malha aberta: roda esquerda "fraca" (fator), 1a ordem nas rodas, giroscopio perfeito.
// Devolve o rumo final [graus]. sinal_imu = -1 simula o imu_inv errado.
static float robo(float v, float w_de, float t_w, float seg, float fraca, bool manter, float sinal_imu,
                  bool* desistiu = nullptr) {
  ctrl::ManterRumo r;
  r.kp = P.rumo_kp; r.ki = P.rumo_ki; r.corr_max = P.rumo_corr; r.erro_max = P.rumo_erro * (float)M_PI / 180.0f;
  const float dt = 0.01f, tau = 0.1f;
  float ve = 0, vd = 0, th = 0;
  for (int k = 0; k * dt < seg; k++) {
    float w = k * dt < t_w ? w_de : 0.0f;               // gira w_de por t_w s, depois w = 0
    float w_ef = manter ? r.passo(v, w, sinal_imu * th, dt) : w;
    float we, wd;
    ctrl::cinematica_inversa(v, w_ef, P.raio, P.bitola, &we, &wd);
    ve += dt / tau * (fraca * we * P.raio - ve);
    vd += dt / tau * (wd * P.raio - vd);
    th += (vd - ve) / P.bitola * dt;
  }
  if (desistiu) *desistiu = r.desistiu;
  return th * 180.0f / (float)M_PI;
}

static int ensaios_rumo() {
  int f = 0;
  float sem = robo(0.15f, 0, 0, 5, 0.8f, false, 1), com = robo(0.15f, 0, 0, 5, 0.8f, true, 1);
  bool ok = fabsf(sem) > 30.0f && fabsf(com) < 2.0f;
  printf("andar reto 5 s, roda esq 20%% fraca: sem giroscopio %+.1f graus, com %+.1f graus  %s\n", sem, com,
         ok ? "ok" : "FALHOU");
  f += !ok;
  float g = robo(0.0f, 1.0f, (float)M_PI / 2, 4, 0.8f, true, 1);
  ok = fabsf(g - 90.0f) < 3.0f;
  printf("girar 90 graus (w = 1 rad/s por pi/2 s), roda fraca: parou em %.1f graus  %s\n", g, ok ? "ok" : "FALHOU");
  f += !ok;
  g = robo(0.15f, 0.5f, 1.0f, 6, 0.8f, true, 1);
  ok = fabsf(g - 28.6f) < 3.0f;
  printf("andar e curvar 0,5 rad/s por 1 s (28,6 graus), roda fraca: %.1f graus  %s\n", g, ok ? "ok" : "FALHOU");
  f += !ok;
  bool desistiu = false;
  robo(0.15f, 0, 0, 5, 0.8f, true, -1, &desistiu);
  printf("giroscopio com sinal errado: desiste da correcao  %s\n", desistiu ? "ok" : "FALHOU");
  f += !desistiu;
  return f;
}

int main() {
  param_padrao(P);
  int f = 0;
  f += ensaio(8.0f, 17.8f, 0.10f, "planta do relatorio");
  f += ensaio(-8.0f, 17.8f, 0.10f, "planta do relatorio, re");
  f += ensaio(3.0f, 17.8f, 0.10f, "baixa velocidade");
  f += ensaio(8.0f, 12.0f, 0.15f, "motor real 33% mais fraco/lento");
  f += ensaio(8.0f, 24.0f, 0.07f, "motor real 35% mais forte/rapido");
  float we, wd;
  ctrl::cinematica_inversa(0.10f, 0.5f, P.raio, P.bitola, &we, &wd);
  bool ck = fabsf(we - (0.10f - 0.5f * P.bitola / 2) / P.raio) < 1e-4f && wd > we;
  printf("cinematica v=0.10 w=+0.5 (esquerda): roda esq %.2f, dir %.2f rad/s  %s\n", we, wd, ck ? "ok" : "FALHOU");
  f += ensaios_rumo();
  return f + !ck;
}
