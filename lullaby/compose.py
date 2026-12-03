"""Generative lullaby composer.

compose() returns a list of timed events plus a small info dict. The events are
plain dicts, so synth.py can turn them into audio without knowing any music
theory. Everything is seeded: the same seed always gives the same music.

Musical idea: a slow 6/8 rocking feel, one chord per two bars, an 8-bar
section that loops through a gentle chord progression, and a melody that walks
mostly by step and lands on chord tones. Every few sections the progression or
the key changes a little, so a long video keeps evolving.
"""
import math
import random

MAJOR = [0, 2, 4, 5, 7, 9, 11]
KEYS = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
STYLES = ("musicbox", "bells", "harp", "piano")
PROGS = [[0, 5, 3, 4], [0, 3, 0, 4], [0, 4, 5, 3], [0, 5, 1, 4], [0, 2, 3, 4]]
PATS = (
    [[0, 2, 4]] * 3 + [[0, 3]] * 2 + [[0, 2]] * 2
    + [[0, 2, 3, 4], [0, 1, 2, 4], [0, 4], [0, 3, 4]]
)
LOW, HIGH = 6, 13  # melody range in scale degrees above the root


def deg_to_midi(root, deg):
    return root + MAJOR[deg % 7] + 12 * (deg // 7)


def mtof(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def chord_set(c):
    return {c % 7, (c + 2) % 7, (c + 4) % 7}


def snap(target, cset):
    """Nearest scale degree in range that belongs to the chord."""
    best, best_dist = LOW, 99
    for d in range(LOW, HIGH + 1):
        if d % 7 in cset:
            dist = abs(d - target)
            if dist < best_dist:
                best, best_dist = d, dist
    return best


def new_shape(rng):
    pat = rng.choice(PATS)
    moves = [rng.choice([-1, -1, 1, 1, 0, 2, -2, -1, 1]) for _ in pat]
    return pat, moves


def shift_key(rng, root):
    r = root + rng.choice([7, 5, -5, -7, 2, -2])
    while r >= 66:
        r -= 12
    while r < 55:
        r += 12
    return r


def plan_section(rng, prog, prev):
    """Return 8 bars x 6 steps of (degree, velocity) or None, plus last degree."""
    plan, shapes = [], {}
    for b in range(8):
        cset = chord_set(prog[b >> 1])
        row = [None] * 6
        if b == 7:  # cadence: one long note
            prev = snap(prev, cset)
            row[0] = (prev, 0.85)
        else:
            if b >= 4 and rng.random() < 0.7:
                shape = shapes[b - 4]  # repeat an earlier bar's shape
            elif b > 0 and rng.random() < 0.12:
                shape = ([], [])  # a bar of rest, so the music breathes
            else:
                shape = new_shape(rng)
            shapes[b] = shape
            pat, moves = shape
            for i, st in enumerate(pat):
                target = prev + moves[i]
                strong = st in (0, 3)
                d = snap(target, cset) if strong else max(LOW, min(HIGH, target))
                row[st] = (d, 1.0 if strong else 0.72)
                prev = d
        plan.append(row)
    return plan, prev


def compose(seed, minutes, bpm, style):
    rng = random.Random(seed)
    step = 60.0 / bpm / 2  # one eighth note
    section_len = step * 6 * 8
    n_sections = max(1, math.ceil(minutes * 60 / section_len))
    root = rng.randint(55, 65)
    prog = [0, 5, 3, 4]
    last_deg = 9
    events, keys = [], []

    def deg_freq(d):
        return mtof(deg_to_midi(root, d))

    for sec in range(n_sections):
        if sec > 0:
            if rng.random() < 0.55:
                prog = rng.choice(PROGS)
            if rng.random() < 0.4:
                root = shift_key(rng, root)
        play_prog = list(prog)
        if sec == n_sections - 1:
            play_prog[3] = 0  # finish on the home chord
        plan, last_deg = plan_section(rng, play_prog, last_deg)
        keys.append(KEYS[root % 12])
        base = sec * section_len

        for b in range(8):
            chord = play_prog[b >> 1]
            for s in range(6):
                t = base + (b * 6 + s) * step
                if s == 0 and b % 2 == 0:
                    tones = [(chord - 7, 0.05), (chord, 0.035), (chord + 2, 0.03), (chord + 4, 0.03)]
                    events.append({
                        "kind": "pad", "t": t, "dur": step * 12,
                        "tones": [(deg_freq(d), a) for d, a in tones],
                    })
                note = plan[b][s]
                if note:
                    deg, vel = note
                    events.append({
                        "kind": "note", "t": t + rng.random() * 0.01,
                        "freq": deg_freq(deg), "vel": vel * (0.9 + rng.random() * 0.2),
                        "style": style,
                    })
                if style == "harp" and s in (0, 2, 4):
                    d = [chord - 7, chord - 5, chord - 3][s // 2]
                    events.append({"kind": "pluck", "t": t, "freq": deg_freq(d),
                                   "vel": 0.07, "dur": 2.4, "cut": 4})
                elif style == "piano":
                    if s == 0:
                        events.append({"kind": "pluck", "t": t, "freq": deg_freq(chord - 7),
                                       "vel": 0.1, "dur": 2.2, "cut": 2})
                    elif s == 3:
                        events.append({"kind": "pluck", "t": t, "freq": deg_freq(chord - 3),
                                       "vel": 0.07, "dur": 2.0, "cut": 2})

    info = {
        "seed": seed, "style": style, "bpm": bpm, "sections": n_sections,
        "total_seconds": n_sections * section_len,
        "first_key": keys[0], "keys": sorted(set(keys)),
    }
    return events, info
