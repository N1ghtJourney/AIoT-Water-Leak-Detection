// test_replay_host.cpp - plays the scripted demo (wokwi/replay_data.h) through the C model and the C alert state machine
// EXACTLY like the chip does (10 readings per row, first 30 readings ignored, FSM 30/50) and compares with
// results/replay_expected.csv written by Python.  OPTIONAL extra check (needs g++).
//   g++ -std=c++11 -Wall -Wextra -I wokwi tests/test_replay_host.cpp -o tests/test_replay_host && ./tests/test_replay_host
#include <stdio.h>
#include <string.h>
#include "model.h"
#include "leak_logic.h"
#include "replay_data.h"

int main() {
  FILE* fh = fopen("results/replay_expected.csv", "r");
  if (!fh) { printf("results/replay_expected.csv not found - run from the kit root folder\n"); return 2; }
  char line[256];
  if (!fgets(line, sizeof line, fh)) return 2;                       // header
  AlertFSM fsm(30, 50);
  int bad = 0, alerts = 0, cleared = 0, n = 0;
  for (int i = 0; i < REPLAY_N; i++) {
    if (!fgets(line, sizeof line, fh)) { printf("expected file too short\n"); return 2; }
    float p, v, f; int label, part, pred, score; char ev[16] = "";
    if (sscanf(line, "%f,%f,%f,%d,%d,%d,%d,%15[^\r\n]", &p, &v, &f, &label, &part, &pred, &score, ev) < 7) { printf("bad line %d\n", i); return 2; }
    uint16_t sc = 0;
    int c = model_predict(REPLAY_P[i], REPLAY_VIB[i], REPLAY_F[i], &sc);
    const char* rowEvent = "";
    for (int k = 0; k < 10; k++) {                                   // 10 readings per second, like the chip
      n++;
      if (n <= 30) continue;                                         // WARMUP_SAMPLES
      AlertEvent e = fsm.update(c);
      if (e == EV_ALERT) { rowEvent = "ALERT"; alerts++; }
      if (e == EV_CLEARED) { rowEvent = "CLEARED"; cleared++; }
    }
    if (c != pred || (int)sc != score || strcmp(rowEvent, ev) != 0 || REPLAY_TRUTH[i] != label) {
      bad++; printf("row %d differs: C(pred=%d score=%d ev='%s')  Python(pred=%d score=%d ev='%s')\n", i, c, sc, rowEvent, pred, score, ev);
    }
  }
  fclose(fh);
  printf("replay rows: %d   alerts raised: %d   alerts cleared: %d   rows that differ from Python: %d\n", REPLAY_N, alerts, cleared, bad);
  printf(bad == 0 ? "RESULT: PASS\n" : "RESULT: FAIL\n");
  return bad == 0 ? 0 : 1;
}
