// test_model_host.cpp - checks that the C code in wokwi/model.h gives the same answers as the Python twin.
// Needs a C++ compiler (g++). From the kit root folder:
//   g++ -O2 -std=c++11 -I wokwi tests/test_model_host.cpp -o tests/test_model_host && ./tests/test_model_host
// (Windows: use WSL or MinGW; it is an OPTIONAL extra check.)
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "model.h"

int main() {
  FILE* fh = fopen("tests/host_vectors.csv", "r");
  if (!fh) { printf("tests/host_vectors.csv not found - run from the kit root folder\n"); return 2; }
  char line[256];
  if (!fgets(line, sizeof line, fh)) return 2;         // header line
  int n = 0, bad_class = 0, bad_score = 0, float_diff = 0;
  while (fgets(line, sizeof line, fh)) {
    float p, vib, f; int ec, es, fc;
    if (sscanf(line, "%f,%f,%f,%d,%d,%d", &p, &vib, &f, &ec, &es, &fc) != 6) continue;
    uint16_t score = 0;
    int c = model_predict(p, vib, f, &score);
    if (c != ec) bad_class++;
    if ((int)score != es) bad_score++;
    if (c != fc) float_diff++;
    n++;
  }
  fclose(fh);
  printf("rows tested                         : %d\n", n);
  printf("class differs from Python int model : %d\n", bad_class);
  printf("score differs from Python int model : %d\n", bad_score);
  printf("class differs from float forest     : %d\n", float_diff);
  printf("model size in memory                : %u bytes (constants)\n",
         (unsigned)(sizeof(MODEL_ROOT) + sizeof(MODEL_FEATURE) + sizeof(MODEL_THRESH) + sizeof(MODEL_LEFT) + sizeof(MODEL_RIGHT) + sizeof(MODEL_LEAF)));
  printf(bad_class == 0 && bad_score == 0 && n > 0 ? "RESULT: PASS\n" : "RESULT: FAIL\n");
  return (bad_class == 0 && bad_score == 0 && n > 0) ? 0 : 1;
}
