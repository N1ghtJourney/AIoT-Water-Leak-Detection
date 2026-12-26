// leak_logic.h  -  the "brain" helpers of the edge node. NO Arduino code in here, so it is also tested on a PC
// (tests/test_logic_host.cpp). Copy this file next to sketch.ino in Wokwi.
#ifndef LEAK_LOGIC_H
#define LEAK_LOGIC_H

#include <stdint.h>
#include <stdio.h>
#include <math.h>

// ---------------------------------------------------------------------------------------------
// 1) Alert state machine ("debounce"): one wrong reading must not raise an alarm.
//    - ALERT   after  onCount  consecutive readings predicted "leak"
//    - CLEARED after  offCount consecutive readings predicted "normal"
//    (the chip takes 10 readings per second, so 30 readings = 3 seconds)
// ---------------------------------------------------------------------------------------------
enum AlertEvent : uint8_t { EV_NONE = 0, EV_ALERT = 1, EV_CLEARED = 2 };

struct AlertFSM {
  uint8_t onCount;
  uint8_t offCount;
  uint8_t leakRun;
  uint8_t normalRun;
  bool active;
  AlertFSM(uint8_t on = 30, uint8_t off = 50) : onCount(on), offCount(off), leakRun(0), normalRun(0), active(false) {}

  AlertEvent update(int pred) {
    if (pred) { if (leakRun < 255) leakRun++; normalRun = 0; }
    else      { if (normalRun < 255) normalRun++; leakRun = 0; }
    if (!active && leakRun >= onCount)   { active = true;  return EV_ALERT; }
    if (active && normalRun >= offCount) { active = false; return EV_CLEARED; }
    return EV_NONE;
  }
};

// ---------------------------------------------------------------------------------------------
// 2) Unit conversions and the vibration feature
// ---------------------------------------------------------------------------------------------
#define PULSES_PER_HZ_PER_LMIN 7.5f         // YF-S201 style flow meter: frequency (Hz) = 7.5 x flow (L/min)

static inline float adcToPressureBar(float adc)   { return adc * (10.0f / 4095.0f); }   // 0..4095 -> 0..10 bar
static inline float adcToFlowSetpoint(float adc)  { return adc * (30.0f / 4095.0f); }   // 0..4095 -> 0..30 L/min
static inline float pulsesToLmin(uint32_t pulses, float dt_s) {
  return (dt_s > 0.0f) ? ((float)pulses / dt_s) / PULSES_PER_HZ_PER_LMIN : 0.0f;
}

// Vibration feature = standard deviation of n acceleration magnitudes (g). Same definition as in the Python scripts.
static inline float stdDev(const float *x, int n) {
  float mean = 0.0f;
  for (int i = 0; i < n; i++) mean += x[i];
  mean /= (float)n;
  float sq = 0.0f;
  for (int i = 0; i < n; i++) sq += (x[i] - mean) * (x[i] - mean);
  return sqrtf(sq / (float)n);
}

// ---------------------------------------------------------------------------------------------
// 3) Topic and JSON builders (all the text formats of the project are HERE: change them in one place)
//    The fields ts, y, p, vib, f are the ones of the Jalon 2 report (y: 0 = normal, 1 = leak).
// ---------------------------------------------------------------------------------------------
static inline int buildTopic(char *buf, size_t n, const char *team, const char *suffix) {
  return snprintf(buf, n, "m2i2a/equipe%s/edge/%s", team, suffix);
}

static inline int buildTelemetryJson(char *buf, size_t n, const char *team, const char *node, const char *model,
                                     uint32_t ts, uint32_t epoch, int y, float p, float vib, float f,
                                     int score, const char *state, uint32_t uptime_s) {
  return snprintf(buf, n,
    "{\"node\":\"%s\",\"team\":\"%s\",\"ts\":%lu,\"epoch\":%lu,\"y\":%d,\"p\":%.2f,\"vib\":%.4f,\"f\":%.1f,"
    "\"score\":%d,\"state\":\"%s\",\"model\":\"%s\",\"uptime_s\":%lu}",
    node, team, (unsigned long)ts, (unsigned long)epoch, y, (double)p, (double)vib, (double)f,
    score, state, model, (unsigned long)uptime_s);
}

static inline int buildAlertJson(char *buf, size_t n, const char *team, const char *node, const char *model,
                                 const char *event, uint32_t ts, uint32_t epoch, int y, float p, float vib, float f, int score) {
  return snprintf(buf, n,
    "{\"node\":\"%s\",\"team\":\"%s\",\"event\":\"%s\",\"ts\":%lu,\"epoch\":%lu,\"y\":%d,\"p\":%.2f,\"vib\":%.4f,\"f\":%.1f,"
    "\"score\":%d,\"model\":\"%s\"}",
    node, team, event, (unsigned long)ts, (unsigned long)epoch, y, (double)p, (double)vib, (double)f, score, model);
}

#endif  // LEAK_LOGIC_H
