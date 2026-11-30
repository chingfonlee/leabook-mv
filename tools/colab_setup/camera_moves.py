"""2.5D camera vocabulary for DepthFlow: easing curves + 15 narrative camera moves (stdlib only).

A move is a pure function of the shot progress -> DepthState fields, so the same spec renders identically on Colab and locally,
and the planner can reason about a move (energy, on-screen direction) without DepthFlow installed.

    spec = {"move": "push_in", "intensity": 0.5, "parallax": 0.2, "dir": [1, 0], "anchor": [0.1, -0.2],
            "easing": "smootherstep", "bpm": 92, "fx": {"vignette": 0.2, "saturation": 95}}
    state = sample(spec, t=1.3, dur=6.0)   # -> {"height":..,"offset":(x,y),"zoom":..,.., "fx": {...}}

Conventions (DepthFlow 1.0.x): zoom < 1 = closer; offset = camera parallax displacement (~0.6 is a clear sweep at height 0.18);
steady = depth plane that stays put under offset; focus = depth plane that stays put under isometric/dolly changes;
isometric 0 = strong perspective, 1 = flat. anchor = subject position in the frame, -1..1 (x right, y up).
"""
import math

# ---------------------------------------------------------------- easing


def clamp01(t):
    return 0.0 if t < 0 else 1.0 if t > 1 else t


def linear(t):
    return clamp01(t)


def smoothstep(t):
    t = clamp01(t)
    return t * t * (3 - 2 * t)


def smootherstep(t):
    t = clamp01(t)
    return t ** 3 * (t * (6 * t - 15) + 10)


def ease_in(t):
    return clamp01(t) ** 3


def ease_out(t):
    return 1 - (1 - clamp01(t)) ** 3


def ease_in_out_sine(t):
    return 0.5 - 0.5 * math.cos(math.pi * clamp01(t))


def hermite(t, v0=0.0, v1=0.0):
    """0->1 with chosen start/end speed (1.0 = linear speed). Lets a move enter at the speed the previous shot left with."""
    t = clamp01(t)
    t2, t3 = t * t, t * t * t
    return (-2 * t3 + 3 * t2) + v0 * (t3 - 2 * t2 + t) + v1 * (t3 - t2)


EASINGS = {"linear": linear, "smoothstep": smoothstep, "smootherstep": smootherstep, "ease_in": ease_in,
           "ease_out": ease_out, "sine": ease_in_out_sine}


def ease(name, t, spec=None):
    if name == "hermite":
        return hermite(t, *(spec or {}).get("velocity", (0.0, 0.0)))
    return EASINGS.get(name, smootherstep)(t)


def lerp(a, b, s):
    return a + (b - a) * s


def _noise(t, seed=0.0):
    """Cheap smooth 1D noise (sum of incommensurate sines), roughly -1..1."""
    return (math.sin(t * 1.7 + seed) * 0.5 + math.sin(t * 2.9 + seed * 1.3) * 0.3 + math.sin(t * 4.3 + seed * 2.1) * 0.2)


# ---------------------------------------------------------------- moves
# Each returns DepthState overrides. p = spec, s = eased progress 0..1, u = raw progress, t = seconds, dur = seconds.
BASE = {"height": 0.18, "steady": 0.30, "focus": 0.30, "isometric": 0.55, "zoom": 1.0, "offset": (0.0, 0.0),
        "center": (0.0, 0.0), "dolly": 0.0}


def _dir(p):
    dx, dy = p.get("dir", (1.0, 0.0))
    n = math.hypot(dx, dy) or 1.0
    return dx / n, dy / n


def _anchor(p):
    ax, ay = p.get("anchor", (0.0, 0.0))
    return float(ax), float(ay)


def m_push_in(p, s, u, t, dur):
    k = p["intensity"]
    ax, ay = _anchor(p)
    return {"zoom": 1.0 - 0.10 * k * s, "height": p["parallax"] * (0.8 + 0.4 * s),
            "offset": (0.25 * k * ax * s, 0.25 * k * ay * s), "steady": 0.35}


def m_pull_out(p, s, u, t, dur):
    k = p["intensity"]
    ax, ay = _anchor(p)
    return {"zoom": 1.0 - 0.10 * k * (1 - s), "height": p["parallax"] * (1.2 - 0.4 * s),
            "offset": (0.25 * k * ax * (1 - s), 0.25 * k * ay * (1 - s)), "steady": 0.35}


def m_drift(p, s, u, t, dur):
    k = p["intensity"]
    dx, dy = _dir(p)
    q = -1 + 2 * s
    return {"offset": (0.7 * k * q * dx, 0.7 * k * q * dy), "zoom": 0.97, "height": p["parallax"]}


def m_rise(p, s, u, t, dur):
    k = p["intensity"]
    q = -1 + 2 * s
    return {"offset": (0.0, 0.7 * k * q), "zoom": 1.0 - 0.05 * k * s, "height": p["parallax"], "steady": 0.25}


def m_sink(p, s, u, t, dur):
    k = p["intensity"]
    q = 1 - 2 * s
    return {"offset": (0.0, 0.7 * k * q), "zoom": 1.0 - 0.05 * k * (1 - s), "height": p["parallax"], "steady": 0.25}


def m_diagonal_push(p, s, u, t, dur):
    k = p["intensity"]
    dx, dy = _dir(p)
    q = -1 + 2 * s
    return {"offset": (0.55 * k * q * dx, 0.55 * k * q * dy), "zoom": 1.0 - 0.09 * k * s,
            "height": p["parallax"] * (0.9 + 0.3 * s)}


def m_micro_orbit(p, s, u, t, dur):
    k = p["intensity"]
    a0 = math.radians(p.get("arc_start", 200.0))
    a = a0 + math.radians(p.get("arc", 120.0)) * s * (1 if p.get("dir", (1, 0))[0] >= 0 else -1)
    return {"offset": (0.5 * k * math.cos(a), 0.35 * k * math.sin(a)), "focus": 0.35, "steady": 0.35,
            "isometric": 0.55 + 0.15 * math.sin(math.pi * s), "zoom": 0.96, "height": p["parallax"]}


def m_dolly_zoom(p, s, u, t, dur):
    k = p["intensity"]
    return {"isometric": lerp(0.9, 0.9 - 0.75 * k, s), "focus": p.get("subject_depth", 0.40),
            "steady": p.get("subject_depth", 0.40), "zoom": 0.95, "height": max(p["parallax"], 0.25)}


def m_breathing(p, s, u, t, dur):
    k = p["intensity"]
    period = p.get("period", 5.0)
    b = 0.5 - 0.5 * math.cos(2 * math.pi * t / period)
    return {"zoom": 0.985 - 0.015 * k * b, "height": p["parallax"] * (0.9 + 0.2 * b), "offset": (0.04 * k * b, 0.0)}


def m_hold(p, s, u, t, dur):
    k = p["intensity"]
    return {"zoom": 0.985 - 0.01 * s, "offset": (0.05 * k * (s - 0.5), 0.0), "height": p["parallax"] * 0.8}


def m_depth_reveal(p, s, u, t, dur):
    k = p["intensity"]
    dx, dy = _dir(p)
    return {"height": lerp(0.02, p["parallax"] * (1.3 + 0.7 * k), s), "zoom": 1.0 - 0.05 * k * s,
            "offset": (0.25 * k * dx * (s - 0.5), 0.25 * k * dy * (s - 0.5))}


def m_focus_shift(p, s, u, t, dur):
    k = p["intensity"]
    near, far = p.get("near", 0.75), p.get("far", 0.15)      # depth: 1 = near
    plane = lerp(near, far, s)
    dx, dy = _dir(p)
    return {"steady": plane, "focus": plane, "offset": (0.35 * k * dx * (2 * s - 1), 0.35 * k * dy * (2 * s - 1)),
            "zoom": 0.97, "height": p["parallax"], "_blur_plane": plane}


def m_float(p, s, u, t, dur):
    k = p["intensity"]
    w = 2 * math.pi * t / p.get("period", 9.0)
    return {"offset": (0.35 * k * math.sin(w), 0.22 * k * math.sin(2 * w)), "zoom": 0.97 - 0.02 * s,
            "height": p["parallax"], "isometric": 0.6}


def m_tremble(p, s, u, t, dur):
    k = p["intensity"]
    sd = p.get("seed", 3.0)
    return {"offset": (0.12 * k * _noise(t * 2.2, sd), 0.09 * k * _noise(t * 2.6, sd + 9)),
            "zoom": 0.96 - 0.03 * s, "height": p["parallax"]}


def m_heartbeat(p, s, u, t, dur):
    k = p["intensity"]
    beat = 60.0 / p.get("bpm", 90.0)
    ph = (t % (2 * beat)) / (2 * beat)       # one "lub-dub" every 2 beats
    pulse = math.exp(-((ph - 0.05) / 0.05) ** 2) + 0.6 * math.exp(-((ph - 0.22) / 0.05) ** 2)
    return {"zoom": 0.97 - 0.05 * k * s - 0.012 * k * pulse, "height": p["parallax"] * (1 + 0.25 * pulse),
            "offset": (0.2 * k * (2 * s - 1), 0.0)}


MOVES = {"push_in": m_push_in, "pull_out": m_pull_out, "drift": m_drift, "rise": m_rise, "sink": m_sink,
         "diagonal_push": m_diagonal_push, "micro_orbit": m_micro_orbit, "dolly_zoom": m_dolly_zoom,
         "breathing": m_breathing, "hold": m_hold, "depth_reveal": m_depth_reveal, "focus_shift": m_focus_shift,
         "float": m_float, "tremble": m_tremble, "heartbeat": m_heartbeat}

# Static properties the planner reasons with. energy: 0..1 at intensity 1. axis: dominant on-screen axis of camera motion.
# risk: how much the move stretches steep depth edges (0..1). family: moves in one family feel alike (variety check).
META = {
    "push_in":       {"energy": 0.40, "axis": "z",  "risk": 0.2, "family": "in"},
    "pull_out":      {"energy": 0.35, "axis": "z",  "risk": 0.2, "family": "out"},
    "drift":         {"energy": 0.45, "axis": "xy", "risk": 0.4, "family": "lateral"},
    "rise":          {"energy": 0.50, "axis": "y",  "risk": 0.4, "family": "vertical"},
    "sink":          {"energy": 0.40, "axis": "y",  "risk": 0.4, "family": "vertical"},
    "diagonal_push": {"energy": 0.65, "axis": "xy", "risk": 0.5, "family": "in"},
    "micro_orbit":   {"energy": 0.55, "axis": "xy", "risk": 0.7, "family": "orbit"},
    "dolly_zoom":    {"energy": 0.85, "axis": "z",  "risk": 0.8, "family": "warp"},
    "breathing":     {"energy": 0.08, "axis": "z",  "risk": 0.0, "family": "still"},
    "hold":          {"energy": 0.02, "axis": "z",  "risk": 0.0, "family": "still"},
    "depth_reveal":  {"energy": 0.45, "axis": "z",  "risk": 0.5, "family": "warp"},
    "focus_shift":   {"energy": 0.40, "axis": "xy", "risk": 0.4, "family": "focus"},
    "float":         {"energy": 0.30, "axis": "xy", "risk": 0.3, "family": "orbit"},
    "tremble":       {"energy": 0.60, "axis": "xy", "risk": 0.2, "family": "shake"},
    "heartbeat":     {"energy": 0.80, "axis": "z",  "risk": 0.3, "family": "pulse"},
}

DEFAULTS = {"intensity": 0.5, "parallax": 0.18, "dir": (1.0, 0.0), "anchor": (0.0, 0.0), "easing": "smootherstep"}


def energy(spec):
    return META[spec["move"]]["energy"] * (0.4 + 0.6 * spec.get("intensity", 0.5)) * (0.7 + 1.5 * spec.get("parallax", 0.18))


def screen_vec(spec):
    """Rough on-screen camera travel direction (unit-ish vector) for continuity checks; (0,0) = no lateral travel."""
    m = spec["move"]
    if m in ("drift", "diagonal_push", "focus_shift"):
        dx, dy = _dir(spec)
        return (dx, dy)
    if m == "rise":
        return (0.0, 1.0)
    if m == "sink":
        return (0.0, -1.0)
    if m == "micro_orbit":
        sgn = 1 if spec.get("dir", (1, 0))[0] >= 0 else -1
        return (0.7 * sgn, 0.0)
    return (0.0, 0.0)


def sample(spec, t, dur):
    """DepthState values at time t (seconds) of a shot lasting dur seconds."""
    p = dict(DEFAULTS)
    p.update(spec)
    u = clamp01(t / dur) if dur > 0 else 1.0
    s = ease(p["easing"], u, p)
    st = dict(BASE)
    st.update(MOVES[p["move"]](p, s, u, t, dur))
    fx = dict(p.get("fx") or {})
    if "_blur_plane" in st:                       # focus_shift: everything farther than the moving focal plane goes soft
        dist = 1.0 - st.pop("_blur_plane")        # shader blurs by distance = 1 - depth, smoothstep(start, end)
        fx.setdefault("blur", 0.006)              # intensity is a UV displacement: 0.006 ~ 3 px at 480p
        fx["blur_start"] = min(0.95, dist + 0.08)
        fx["blur_end"] = min(1.0, fx["blur_start"] + 0.35)
    if fx.get("depth_fade_in"):                   # fx ramp-in (e.g. memory tint growing over the shot)
        for key in ("vignette", "sepia"):
            if key in fx:
                fx[key] = fx[key] * s
    st["fx"] = fx
    return st


def apply(state, spec, t, dur):
    """Write sample() into a DepthFlow DepthState in place (used inside DepthScene.update)."""
    v = sample(spec, t, dur)
    fx = v.pop("fx")
    for k, val in v.items():
        setattr(state, k, val)
    if "vignette" in fx:                          # DepthFlow 1.0.x: intensity 0 = effect off (no enable flags)
        state.vignette.intensity = fx["vignette"]
    if "blur" in fx:
        state.blur.intensity = fx["blur"]
        state.blur.start = fx.get("blur_start", 0.6)
        state.blur.end = fx.get("blur_end", 1.0)
    for k in ("saturation", "sepia", "brightness", "contrast"):
        if k in fx:
            setattr(state.color, k, fx[k])
    if fx.get("inpaint"):                         # QA only: DepthFlow paints pixels whose ray hits a steep depth wall
        state.inpaint.limit = fx["inpaint"]       # pure green (0,255,0) = where the background is being stretched
