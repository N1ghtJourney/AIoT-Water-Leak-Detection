// test_logic_host.cpp - tests wokwi/leak_logic.h on a PC (OPTIONAL extra check, needs g++).
//   g++ -std=c++11 -Wall -Wextra -I wokwi tests/test_logic_host.cpp -o tests/test_logic_host && ./tests/test_logic_host
#include <stdio.h>
#include <string.h>
#include "leak_logic.h"

static int failures = 0;
#define CHECK(cond, msg) do { if (!(cond)) { printf("FAIL: %s\n", msg); failures++; } else { printf("ok  : %s\n", msg); } } while (0)

int main() {
  // --- alert state machine, counted in readings (the chip takes 10 per second) ---
  AlertFSM fsm(30, 50);
  int ev = 0;
  for (int i = 0; i < 29; i++) ev |= fsm.update(1);
  CHECK(ev == EV_NONE && !fsm.active, "29 leak readings: no alert yet");
  CHECK(fsm.update(1) == EV_ALERT && fsm.active, "30th leak reading (3 s) raises the alert");
  CHECK(fsm.update(1) == EV_NONE, "the alert is raised only once");
  for (int i = 0; i < 49; i++) ev |= fsm.update(0);
  CHECK(fsm.active, "49 normal readings: still active");
  CHECK(fsm.update(0) == EV_CLEARED && !fsm.active, "50th normal reading (5 s) clears the alert");
  AlertFSM f2(3, 5);
  f2.update(1); f2.update(1); f2.update(0); f2.update(1); f2.update(1);
  CHECK(!f2.active, "an interrupted run of leaks does not raise the alert");

  // --- conversions and vibration feature ---
  CHECK(fabsf(adcToPressureBar(4095.0f) - 10.0f) < 1e-4f && adcToPressureBar(0.0f) == 0.0f, "ADC -> pressure 0..10 bar");
  CHECK(fabsf(adcToFlowSetpoint(4095.0f) - 30.0f) < 1e-4f, "ADC -> flow setpoint 0..30 L/min");
  CHECK(fabsf(pulsesToLmin(90, 1.0f) - 12.0f) < 1e-4f, "90 pulses in 1 s = 12 L/min");
  CHECK(pulsesToLmin(10, 0.0f) == 0.0f, "dt = 0 does not divide by zero");
  float v[10];
  for (int i = 0; i < 10; i++) v[i] = 1.0f + ((i % 2) ? 0.03f : -0.03f);
  CHECK(fabsf(stdDev(v, 10) - 0.03f) < 1e-5f, "button alternating +/-0.03 g gives a vibration of 0.03 g");
  for (int i = 0; i < 10; i++) v[i] = 1.0f;
  CHECK(stdDev(v, 10) == 0.0f, "constant acceleration gives a vibration of 0");

  // --- JSON ---
  char buf[512], topic[64];
  int n = buildTelemetryJson(buf, sizeof buf, "23", "esp32-edge-01", "rf-int16-v1", 12345, 1790000000, 0, 4.123f, 0.0052f, 12.34f, 153, "NORMAL", 12);
  CHECK(n > 0 && n < (int)sizeof buf, "telemetry JSON fits in 512 bytes");
  printf("      %s  (%d bytes)\n", buf, n);
  n = buildAlertJson(buf, sizeof buf, "23", "esp32-edge-01", "rf-int16-v1", "LEAK_ALERT", 54321, 0, 1, 2.81f, 0.0301f, 18.2f, 912);
  CHECK(n > 0 && n < (int)sizeof buf, "alert JSON fits in 512 bytes");
  printf("      %s  (%d bytes)\n", buf, n);
  buildTopic(topic, sizeof topic, "23", "commande/modele");
  CHECK(strcmp(topic, "m2i2a/equipe23/edge/commande/modele") == 0, "topic name");
  printf(failures == 0 ? "RESULT: PASS\n" : "RESULT: FAIL\n");
  return failures == 0 ? 0 : 1;
}
