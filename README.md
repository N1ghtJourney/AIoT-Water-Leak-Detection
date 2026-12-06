# Détection précoce de fuites d'eau : AIoT Edge – Fog – Cloud

Projet – Systèmes Embarqués et IoT – Master 2 I2A – UMBB 2026-2027
Équipe ONE : BAGHDALI Rihem, BENALLAL Amira, KHALDI Isra (cheffe de projet), SI HADJ MOHAND Nasrine
Enseignant : Dr. Djerbi

## Principe
Un nœud ESP32 placé sur une conduite lit la pression, la vibration et le débit, décide localement
« normal » ou « fuite », et n'émet qu'une alerte JSON. Un Fog (Docker) fusionne les alertes de
plusieurs nœuds ; un Cloud conserve l'historique et ré-entraîne le modèle.

## État d'avancement (Jalon 2)
| Couche | État |
|---|---|
| Edge (ESP32, Wokwi) | Prototype fonctionnel : 3 capteurs, 3 tâches FreeRTOS, 2 files, 1 timer, 1 interruption |
| Décision | Seuil provisoire (pression < 2,5 bar et vibration > 0,5 g), à remplacer par le modèle TinyML |
| Fog | Conçu, pas encore implémenté |
| Cloud | Conçu, pas encore implémenté |

## Structure du dépôt
```
edge/    firmware ESP32 (sketch.ino) et circuit Wokwi (diagram.json)
fog/     (Jalon 3) Mosquitto, Node-RED, service d'inférence
cloud/   (Jalon 3) API FastAPI, base de données
ia/      (Jalon 3) jeu de données, notebooks, modèles
```

## Exécuter la simulation
1. Ouvrir le projet public : https://wokwi.com/projects/482641989159026689
   (ou créer un projet ESP32 sur wokwi.com et copier `edge/sketch.ino` et `edge/diagram.json`).
2. Cliquer sur ▶ et ouvrir le moniteur série.
3. Normal : aucune alerte JSON. Avec `#define DEBUG 1`, une ligne `# p= vib= f=` par seconde.
4. Fuite : baisser le potentiomètre (pression < 2,5 bar) et maintenir le bouton rouge
   (Ctrl + clic) : une alerte JSON toutes les 100 ms.
5. Surcharge : retirer `//` devant `vTaskDelay(pdMS_TO_TICKS(300));` dans `taskInfer` :
   des messages `WARN: qRaw full, sample dropped` apparaissent, sans plantage.

## Câblage
| Capteur | Broche ESP32 |
|---|---|
| Pression (potentiomètre) | GPIO 34 |
| Vibration (MPU6050, I2C) | SDA 21, SCL 22 |
| Débit (impulsions, interruption) | GPIO 27, relié à GPIO 26 (générateur `tone`) |
| Bouton de vibration simulée | GPIO 14 |

## Limites
Capteurs simulés ; temps du simulateur indicatifs ; le signal de vibration est simulé par un bouton.

## Usage d'outils d'IA générative
Déclaré dans le dossier 00_Equipe du rendu final.
