// ============================================================================
// config.h — o que e FIXO no firmware: pinos e enderecos. Mudou a fiacao? Mude aqui e grave de novo.
//
// O que se CALIBRA (sentido dos motores, limites dos servos, ganhos, roda, bateria...) NAO fica aqui:
// fica em parametros.h, com valor padrao, e muda com o robo ligado (pagina do Pi ou comando de texto
// "p nome valor"). "salvar" grava na flash do ESP32 e vale nos proximos boots, sem recompilar.
//
// Pinos: padrao da eletronica (eletronica/Programacao/DRV8833.ino, PCA9685.ino e
// eletronica/ESP32 DevKit/pinout.md).
// ============================================================================
#pragma once
#include <stdint.h>

// ---------------------------------------------------------------- comunicacao com o Pi
// USB do ESP32 (no Pi: /dev/ttyUSB0). Precisa bater com controle/config_seguir.json ("baud").
// O Monitor Serial da Arduino IDE tambem serve (460800, fim de linha "Nova linha"): digite "ajuda".
#define BAUD_PI            460800
#ifndef USAR_UART2                // 1 = UART2 nos GPIO 16 (RX2) / 17 (TX2) em vez da USB
#define USAR_UART2         0
#endif
#define PINO_UART2_RX      16
#define PINO_UART2_TX      17

// ---------------------------------------------------------------- ponte H DRV8833
#define MOTOR_A_IN1        12   // atencao: GPIO 12 e pino de boot do ESP32; nao pode estar em HIGH ao ligar
#define MOTOR_A_IN2        13
#define MOTOR_B_IN1        18
#define MOTOR_B_IN2        19
#define PINO_NSLEEP        14   // EEP do modulo. HIGH = ponte H ligada; LOW = desligada
#define PWM_FREQ_HZ        20000
#define PWM_BITS           10

// ---------------------------------------------------------------- encoders NXT
#define ENC_A_CH1          34   // GPIO 34-39: so entrada, sem pull-up interno
#define ENC_A_CH2          35
#define ENC_B_CH1          36
#define ENC_B_CH2          39
#define PINO_ENC_VCC       32   // alimentacao dos encoders por GPIO (HIGH)
#define PINO_ENC_GND       33   //            referencia (LOW)

// ---------------------------------------------------------------- servos MG996R (braco e garra)
// O canal do PCA9685 de cada servo e PARAMETRO (s<N>_canal; padrao 1, 2, 14, 15, os do teste da eletronica de
// 10/12), e qual deles e a garra tambem (garra_servo). Os servos 1-3 tambem saem nos GPIO 25/26/27 (pinout.md),
// ao mesmo tempo (parametro servo_saida = 0): funciona com qualquer uma das duas ligacoes.
#define NUM_SERVOS         4
#define SEM_GPIO           255
static const uint8_t SERVO_GPIO[NUM_SERVOS] = {25, 26, 27, SEM_GPIO};
#define SERVO_FREQ_HZ      50
#define SERVO_PWM_BITS     16     // so para a saida por GPIO (LEDC): 20 ms / 65536 = 0,3 us de resolucao

// ---------------------------------------------------------------- I2C (todos no mesmo barramento)
#define I2C_SDA            21
#define I2C_SCL            22
#define I2C_HZ             400000
#define END_INA219         0x40
#define END_MPU6050        0x68
#define END_TOF            0x29   // VL53L0X (CJVL53L0XV2)
// PCA9685: 0x60 (jumper A5 fechado, para nao bater com o INA219 em 0x40). Parametro pca_end.
