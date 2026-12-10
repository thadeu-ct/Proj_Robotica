// Testa firmware/esp32_locomocao/parametros.h: tabela, faixa, nomes para a flash e inversao motor/encoder.
// Rodar: firmware/teste_host/rodar_testes.sh
#include <cstdio>
#include <cstring>
#include "../esp32_locomocao/parametros.h"

int main() {
  int falhas = 0;
#define CONFERE(cond, ...) do { if (!(cond)) { printf("FALHA: " __VA_ARGS__); printf("\n"); falhas++; } } while (0)
  Parametros p;
  param_padrao(p);
  // cada parametro: nome unico, cabe na chave da NVS (15), padrao dentro da faixa, offset dentro do struct
  for (int i = 0; i < N_PARAMS; i++) {
    const DefParam& d = DEF_PARAMS[i];
    CONFERE(strlen(d.nome) <= 15, "nome '%s' maior que 15 letras (NVS)", d.nome);
    CONFERE(d.padrao >= d.minimo && d.padrao <= d.maximo, "padrao de %s fora da faixa", d.nome);
    CONFERE(d.off + sizeof(float) <= sizeof(Parametros), "offset de %s fora do struct", d.nome);
    for (int j = 0; j < i; j++) CONFERE(strcmp(d.nome, DEF_PARAMS[j].nome) != 0, "nome repetido %s", d.nome);
    for (int j = 0; j < i; j++) CONFERE(d.off != DEF_PARAMS[j].off, "%s e %s no mesmo campo", d.nome, DEF_PARAMS[j].nome);
  }
  // todo float do struct tem um parametro (nenhum campo esquecido na tabela)
  CONFERE(N_PARAMS * sizeof(float) == sizeof(Parametros), "%d parametros para %zu floats", N_PARAMS,
          sizeof(Parametros) / sizeof(float));
  CONFERE(p.raio == 0.03104f && p.s_max[3] == 135 && p.s_canal[2] == 14 && p.garra_fechada == 110, "padroes errados");
  // mudar, faixa, nome desconhecido, NaN
  CONFERE(param_mudar(p, "duty_max", 0.5f) == 0 && p.duty_max == 0.5f, "duty_max 0.5");
  CONFERE(param_mudar(p, "duty_max", 1.5f) == 2 && p.duty_max == 0.5f, "duty_max 1.5 devia ser recusado");
  CONFERE(param_mudar(p, "nao_existe", 1) == 1, "nome desconhecido");
  CONFERE(param_mudar(p, "kp", NAN) == 2, "NaN devia ser recusado");
  CONFERE(param_mudar(p, "s2_min", 30) == 0 && p.s_min[1] == 30, "s2_min");
  // chave liga/desliga arredonda
  CONFERE(param_mudar(p, "malha", 0.7f) == 0 && p.malha == 1.0f, "malha 0.7 -> 1");
  // inverter o motor inverte o encoder junto (so quando muda de verdade)
  float enc0 = p.inv_enc_a;
  param_mudar(p, "inv_a", 1);
  CONFERE(p.inv_a == 1 && p.inv_enc_a == 1 - enc0, "inv_a deveria inverter inv_enc_a");
  param_mudar(p, "inv_a", 1);
  CONFERE(p.inv_enc_a == 1 - enc0, "inv_a repetido nao deveria mexer no encoder");
  param_mudar(p, "inv_a", 0);
  CONFERE(p.inv_enc_a == enc0, "inv_a de volta deveria voltar o encoder");
  printf("parametros (%d): %s\n", N_PARAMS, falhas ? "FALHOU" : "ok");
  return falhas;
}
