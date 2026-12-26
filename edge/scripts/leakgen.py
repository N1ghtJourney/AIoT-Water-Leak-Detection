"""
leakgen.py  -  shared generator of the SEMI-SYNTHETIC dataset of the water-leak project (Person 1).

WHY SEMI-SYNTHETIC?  No public dataset contains our three sensors measured together on the same pipe
(pressure + vibration from an MPU6050 + flow). So the dataset is assembled from two kinds of sources:

  * VIBRATION  : REAL recordings of an MPU6050 on a pipe, healthy and leaking (Ariyo & Matthew, 2026, Mendeley Data),
                 when you have downloaded them (scripts/00_get_real_vibration.py).
                 If they are not there, a SYNTHETIC vibration model is used instead (and the data says so).
  * PRESSURE and FLOW : SIMULATED with two textbook hydraulic laws
        - friction loss in a pipe (Hazen-Williams type):  pressure drop = R * Q^1.852
        - leak through a hole (orifice law):               Q_leak = C * sqrt(pressure)
    A leak therefore adds flow AND lowers the pressure, in a physically consistent way. A big water demand does the same
    (that is the hard false alarm of the project).

One "scenario" = 60 seconds of one pipe, one row per second:
    p   = pressure (bar)            vib = vibration (g, standard deviation of the acceleration over 10 readings)
    f   = flow (L/min)              label = 1 while a leak is active
All parameters below are ASSUMPTIONS (label [E] in the report). Same seed -> same file (reproducible).
"""
import numpy as np

T_DEFAULT = 60
EVENT_TYPES = ["pump_start", "valve_close", "demand_peak"]
HW_EXP = 1.852            # Hazen-Williams exponent for the friction loss
LEAK_CMAX = 3.5           # orifice coefficient for the biggest leak: Q_leak = k * LEAK_CMAX * sqrt(p)  (4 bar -> 7 L/min)


def hydraulics(p_source, R, q_demand, c_leak):
    """Pressure at the sensor (bar) and flow through the meter (L/min), for one or many seconds."""
    q_demand = np.maximum(q_demand, 0.0)
    p = p_source - R * q_demand ** HW_EXP
    for _ in range(5):                                    # the leak depends on the pressure, and the pressure on the leak
        q_leak = c_leak * np.sqrt(np.maximum(p, 0.0))
        q_tot = q_demand + q_leak
        p = p_source - R * q_tot ** HW_EXP
    return np.maximum(p, 0.0), q_tot


def _shape(n):
    s = np.ones(n)
    s[0] = 0.5
    if n > 2:
        s[-1] = 0.5
    return s


def make_scenario(rng, sid, T=T_DEFAULT, forced=None, bank=None):
    """bank = dict(healthy=array, leak=array) of REAL vibration std values (g), or None for the synthetic fallback."""
    forced = forced or {}
    t = np.arange(T)
    use_real = bank is not None and len(bank["healthy"]) > 0 and len(bank["leak"]) > 0

    # ---- this pipe's own normal behaviour ----
    p_source = rng.uniform(4.6, 5.6)                      # bar, pressure at the source
    q0 = rng.uniform(8.0, 16.0)                           # L/min, usual demand
    drop0 = rng.uniform(0.5, 1.2)                         # bar lost in the pipe at the usual demand
    R = drop0 / q0 ** HW_EXP
    phase, period = rng.uniform(0, 2 * np.pi), rng.uniform(40, 90)
    q_dem = q0 * (1 + 0.15 * np.sin(2 * np.pi * t / period + phase)) + rng.normal(0, 0.3, T)
    p_src = np.full(T, p_source)
    surge = np.zeros(T)
    vib_extra = np.zeros(T)
    label = np.zeros(T, dtype=int)
    tag = np.array(["normal"] * T, dtype=object)

    # vibration scale used to size the false-alarm vibration: leak level of the real data, or of the synthetic model
    if use_real:
        vs = max(float(np.median(bank["leak"]) - np.median(bank["healthy"])), 0.003)
    else:
        vs = 0.03

    # ---- false-alarm events (they never change the label) ----
    if "events" in forced:
        events = forced["events"]
    else:
        n_ev = int(rng.choice([0, 1, 2], p=[0.4, 0.4, 0.2]))
        events = []
        for _ in range(n_ev):
            kind = str(rng.choice(EVENT_TYPES, p=[0.35, 0.25, 0.40]))
            dur = {"pump_start": int(rng.integers(3, 9)), "valve_close": int(rng.integers(2, 5)),
                   "demand_peak": int(rng.integers(8, 26))}[kind]
            events.append((kind, int(rng.integers(2, T - dur - 2)), dur))
    for kind, start, dur in events:
        idx = np.arange(start, min(T, start + dur))
        sh = _shape(len(idx))
        if kind == "pump_start":            # source pressure UP, a bit more flow, strong vibration
            p_src[idx] += rng.uniform(0.2, 0.7) * sh
            q_dem[idx] += rng.uniform(0.5, 2.0) * sh
            vib_extra[idx] += rng.uniform(0.6, 2.5) * vs * sh
        elif kind == "valve_close":         # demand drops, pressure surge, some vibration
            q_dem[idx] -= rng.uniform(3.0, 8.0) * sh
            surge[idx] += rng.uniform(0.2, 0.8) * sh
            vib_extra[idx] += rng.uniform(0.3, 1.2) * vs * sh
        else:                               # demand_peak: much more flow, pressure falls, almost no vibration
            q_dem[idx] += rng.uniform(3.0, 9.0) * sh
            vib_extra[idx] += rng.uniform(0.0, 0.15) * vs * sh
        for i in idx:
            tag[i] = kind if tag[i] == "normal" else tag[i] + "+" + kind

    # ---- the leak ----
    is_leak = forced.get("is_leak", bool(rng.random() < 0.5))
    k, onset = 0.0, T
    ramp = np.zeros(T)
    if is_leak:
        onset = forced.get("onset", int(rng.integers(10, 36)))
        k = forced.get("k", float(rng.uniform(0.2, 1.0)))
        ramp = np.clip((t - onset + 1) / 5.0, 0, 1) * (t >= onset)
        label[t >= onset] = 1
        for i in range(onset, T):
            tag[i] = "leak" if tag[i] == "normal" else "leak+" + tag[i]
    c_leak = k * LEAK_CMAX * ramp                        # the hole grows during 5 seconds

    q_dem = np.clip(q_dem, 0.5, 24.0)                    # physical limits of the pipe
    p, f = hydraulics(p_src, R, q_dem, c_leak)
    p = p + surge + rng.normal(0, 0.03, T)               # sensor noise
    f = f + rng.normal(0, 0.25, T)

    # ---- vibration ----
    if use_real:
        vib = np.empty(T)
        for i in range(T):
            from_leak = (label[i] == 1) and (rng.random() < max(ramp[i], 0.0) or ramp[i] >= 1)
            pool = bank["leak"] if from_leak else bank["healthy"]
            vib[i] = pool[int(rng.integers(0, len(pool)))]
        src = "real"
    else:
        base = np.abs(rng.normal(0.004, 0.0015, T))
        dv = (0.008 + 0.035 * k) * rng.uniform(0.7, 1.3) * ramp * np.abs(1 + 0.3 * rng.standard_normal(T))
        vib = base + dv
        src = "synthetic"
    vib = vib + vib_extra

    # ---- sensor glitches: rare one-second outliers ----
    for i in range(T):
        if rng.random() < 0.01:
            which = int(rng.integers(0, 3))
            if which == 0:
                p[i] += rng.choice([-1, 1]) * rng.uniform(1.0, 3.0)
            elif which == 1:
                vib[i] += rng.uniform(5, 15) * vs
            else:
                f[i] += rng.choice([-1, 1]) * rng.uniform(5.0, 10.0)
            tag[i] = "glitch" if tag[i] == "normal" else tag[i] + "+glitch"

    p = np.round(np.clip(p, 0.0, 10.0), 3)
    vib = np.round(np.clip(vib, 0.0, 3.2), 4)
    f = np.round(np.clip(f, 0.0, 30.0), 3)
    return dict(scenario=np.full(T, sid), t=t, p=p, vib=vib, f=f, label=label, event=tag, is_leak=is_leak, k=k, vib_source=src)
