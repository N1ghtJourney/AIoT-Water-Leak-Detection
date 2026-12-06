#include <Wire.h>
#include <math.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <freertos/queue.h>
#include <freertos/semphr.h>
#include <freertos/timers.h>

#define PRESS_PIN 34
#define FLOW_PIN  27
#define PULSE_PIN 26       // generateur d'impulsions, relie a FLOW_PIN
#define VIB_BTN   14       // bouton : vibration de fuite simulee
#define MPU_ADDR  0x68
#define P_MAX_BAR 10.0f    // pleine echelle du transducteur (hypothese)
#define WIN       10       // 10 echantillons = 1 s
#define DEBUG     0

struct Sample { uint32_t ts; float p; float v; float f; };            // bar, g, L/min
struct Result { uint32_t ts; uint8_t y; float p; float v; float f; }; // y : 1 = fuite

QueueHandle_t     qRaw;       // ACQ -> INFER
QueueHandle_t     qAlert;     // INFER -> COM
SemaphoreHandle_t semSample;  // TIMER -> ACQ
TimerHandle_t     sampleTimer;

volatile uint32_t pulseCount = 0;
void IRAM_ATTR onPulse() { pulseCount++; }

uint16_t pBuf[WIN];  uint8_t pIdx = 0;  uint32_t pSum = 0;
float    vBuf[WIN];  uint8_t vIdx = 0;
float    dc = 1.0f;                      // gravite estimee (passe-bas)
float    flowLmin = 0;  uint8_t flowCnt = 0;

void mpuInit() {
  Wire.begin(21, 22);
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x6B); Wire.write(0);       // sortie du mode veille
  Wire.endTransmission(true);
}

int16_t rd16() {
  uint8_t h = Wire.read(); uint8_t l = Wire.read();
  return (int16_t)((h << 8) | l);
}

float readAccelNorm() {                  // norme de l'acceleration, en g
  Wire.beginTransmission(MPU_ADDR); Wire.write(0x3B);
  Wire.endTransmission(false);
  Wire.requestFrom(MPU_ADDR, 6);
  float gx = rd16() / 16384.0f;
  float gy = rd16() / 16384.0f;
  float gz = rd16() / 16384.0f;
  return sqrtf(gx * gx + gy * gy + gz * gz);
}

void initFilters() {                     // evite une pression faussement basse au demarrage
  uint16_t first = analogRead(PRESS_PIN);
  for (int i = 0; i < WIN; i++) { pBuf[i] = first; vBuf[i] = 0; }
  pSum = (uint32_t)first * WIN;
}

Sample readSensors() {
  Sample s; s.ts = millis();

  // Pression : moyenne glissante puis conversion en bar
  uint16_t raw = analogRead(PRESS_PIN);
  pSum = pSum - pBuf[pIdx] + raw;
  pBuf[pIdx] = raw;  pIdx = (pIdx + 1) % WIN;
  s.p = ((float)pSum / WIN) / 4095.0f * P_MAX_BAR;

  // Vibration : norme, retrait de la gravite, valeur efficace
  float nrm = readAccelNorm();
  if (digitalRead(VIB_BTN) == LOW)       // vibration simulee : +/- 0,8 g alterne
    nrm += (vIdx % 2) ? 0.8f : -0.8f;
  dc = 0.98f * dc + 0.02f * nrm;
  float ac = nrm - dc;
  vBuf[vIdx] = ac * ac;  vIdx = (vIdx + 1) % WIN;
  float sq = 0;
  for (int i = 0; i < WIN; i++) sq += vBuf[i];
  s.v = sqrtf(sq / WIN);

  // Debit : impulsions comptees pendant 1 s, Q (L/min) = f / 7,5
  if (++flowCnt >= WIN) {
    noInterrupts(); uint32_t c = pulseCount; pulseCount = 0; interrupts();
    flowLmin = c / 7.5f;  flowCnt = 0;
  }
  s.f = flowLmin;
  return s;
}

void onTimer(TimerHandle_t t) { xSemaphoreGive(semSample); }

void taskAcq(void *pv) {                 // priorite 3
  uint32_t k = 0;
  for (;;) {
    xSemaphoreTake(semSample, portMAX_DELAY);
    Sample s = readSensors();
    if (xQueueSend(qRaw, &s, 0) != pdPASS)
      Serial.println("WARN: qRaw full, sample dropped");
    if (DEBUG && ++k % WIN == 0)
      Serial.printf("# p=%.2f vib=%.2f f=%.1f\n", s.p, s.v, s.f);
  }
}

void taskInfer(void *pv) {               // priorite 2 - regle provisoire
  Sample s;
  for (;;) {
    xQueueReceive(qRaw, &s, portMAX_DELAY);
    //vTaskDelay(pdMS_TO_TICKS(300));   // essai : inference lente
    uint8_t y = (s.p < 2.5f && s.v > 0.5f) ? 1 : 0;
    if (y) {
      Result r = { s.ts, y, s.p, s.v, s.f };
      xQueueSend(qAlert, &r, 0);
    }
  }
}

void taskCom(void *pv) {                 // priorite 1 - MQTT au jalon 3
  Result r; char buf[128];
  for (;;) {
    xQueueReceive(qAlert, &r, portMAX_DELAY);
    snprintf(buf, sizeof(buf),
             "{\"ts\":%lu,\"y\":%d,\"p\":%.2f,\"vib\":%.2f,\"f\":%.1f}",
             (unsigned long)r.ts, r.y, r.p, r.v, r.f);
    Serial.println(buf);
  }
}

void setup() {
  Serial.begin(115200);
  analogReadResolution(12);
  pinMode(VIB_BTN, INPUT_PULLUP);
  pinMode(FLOW_PIN, INPUT);
  attachInterrupt(digitalPinToInterrupt(FLOW_PIN), onPulse, RISING);
  tone(PULSE_PIN, 75);                   // 75 Hz, soit environ 10 L/min
  mpuInit();
  initFilters();

  qRaw      = xQueueCreate(10, sizeof(Sample));
  qAlert    = xQueueCreate(5, sizeof(Result));
  semSample = xSemaphoreCreateBinary();

  // Les trois taches sur le coeur 1
  xTaskCreatePinnedToCore(taskAcq,   "ACQ",   4096, NULL, 3, NULL, 1);
  xTaskCreatePinnedToCore(taskInfer, "INFER", 4096, NULL, 2, NULL, 1);
  xTaskCreatePinnedToCore(taskCom,   "COM",   4096, NULL, 1, NULL, 1);

  sampleTimer = xTimerCreate("sample", pdMS_TO_TICKS(100), pdTRUE, NULL, onTimer);
  xTimerStart(sampleTimer, 0);
}

void loop() { vTaskDelay(portMAX_DELAY); }
