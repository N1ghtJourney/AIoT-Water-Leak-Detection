# Demo recipes for the CURRENT model
The button simulates a vibration of 0.076 g (written in wokwi/demo_config.h).
Pot attribute 'value' in diagram.json goes from 0 to 1023 (knob position).

| Situation | Pressure knob | Flow knob | Vibration button | Model answer |
|---|---|---|---|---|
| A  Normal | 42 % (4.2 bar) | 40 % (12 L/min) | released (vib 0.0 g) | normal (score 208) |
| B  Leak (low pressure + more flow + vibration) | 37 % (3.7 bar) | 50 % (15 L/min) | PRESSED (vib 0.076 g) | LEAK (score 567) |
| C  Big leak | 30 % (3.0 bar) | 63 % (19 L/min) | PRESSED (vib 0.076 g) | LEAK (score 937) |
| D  Low pressure only | 28 % (2.8 bar) | 40 % (12 L/min) | released (vib 0.0 g) | normal (score 470) |
| E  Vibration only | 42 % (4.2 bar) | 40 % (12 L/min) | PRESSED (vib 0.076 g) | normal (score 251) |
| F  Demand peak (false alarm) | 34 % (3.4 bar) | 60 % (18 L/min) | released (vib 0.0 g) | LEAK (score 635) |
| G  Pump start (false alarm) | 42 % (4.2 bar) | 47 % (14 L/min) | PRESSED (vib 0.076 g) | normal (score 437) |
