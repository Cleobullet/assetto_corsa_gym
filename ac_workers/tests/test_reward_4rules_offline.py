"""Test hors-ligne de la récompense à 4 règles."""
import sys
import os
import numpy as np
from types import SimpleNamespace

REPO = r"C:\Leo projet\Assetto Corsa ai"
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "assetto_corsa_gym"))

from AssettoCorsaEnv.progress_reward import progress_reward, CleanLapTracker

TRACK = 10000.0  # m
cfg = SimpleNamespace(
    reward_progress_per_m=0.10, reward_time_per_sec=0.02, reward_collision_penalty=10.0
)


def st(frac, t, x, y, speed, done=False, reason=""):
    return {
        "timestamp_ac": t, "NormalizedSplinePosition": frac,
        "world_position_x": x, "world_position_y": y, "speed": speed,
        "done": done, "done_reason": reason, "teleported": False,
        "out_of_track": False, "going_backwards": 0.0,
    }


z = np.zeros(3)

# 1. Avancer 10 m en 1 s : +0.10*10 - 0.02*1 = +0.98
prev = st(0.0, 0.0, 0.0, 0.0, 10.0)
cur = st(0.001, 1.0, 10.0, 0.0, 10.0)
r = progress_reward(prev, cur, TRACK, cfg, z)
print("1. avancer 10m/1s : reward=%.4f (attendu ~+0.98)" % r["reward"])
assert abs(r["reward"] - 0.98) < 0.05, r["reward"]

# 2. Marche arrière (frac diminue) : progression à 0 (anti-exploitation).
prev = st(0.001, 0.0, 10.0, 0.0, 5.0)
cur = st(0.0, 1.0, 0.0, 0.0, 5.0)
r = progress_reward(prev, cur, TRACK, cfg, z)
print("2. marche arrière  : reward=%.4f (progression=%+.2f, attendu progression 0)" % (r["reward"], r["signed_progress_m"]))
assert r["reward_progress"] == 0.0, r["reward_progress"]

# 3. Collision / sortie de piste terminale : -10.
prev = st(0.001, 0.0, 10.0, 0.0, 8.0)
cur = st(0.0015, 1.0, 15.0, 0.0, 0.0, done=True, reason="out_of_track")
cur["out_of_track"] = True
r = progress_reward(prev, cur, TRACK, cfg, z)
print("3. collision       : reward=%.4f (collision=%s, attendu -10)" % (r["reward"], r["reward_collision_penalty"]))
assert r["reward_collision_penalty"] == -10.0, r

# 4. Tour complet valide : +20 (test direct du tracker de tour).
tracker = CleanLapTracker(lap_bonus=20.0)
frac = 0.0
for i in range(95):
    old = frac
    frac = (i + 1) * 0.01  # 0.01 ... 0.95
    delta = (frac - old) * TRACK  # 100 m par pas
    s = {"out_of_track": False, "going_backwards": 0.0, "NormalizedSplinePosition": frac}
    tracker.update(s, delta, True, TRACK)
# Franchissement de la ligne : frac 0.95 -> 0.01.
res = tracker.update(
    {"out_of_track": False, "going_backwards": 0.0, "NormalizedSplinePosition": 0.01},
    600.0, True, TRACK,
)
print("4. tour complet    : reward_clean_lap=%s completed=%s (attendu +20 / True)" % (res["reward_clean_lap"], res["completed_clean_lap"]))
assert res["completed_clean_lap"] is True and res["reward_clean_lap"] == 20.0, res

# 5. Tour fauté (hors-piste) : pas de bonus.
tracker = CleanLapTracker(lap_bonus=20.0)
frac = 0.0
for i in range(95):
    old = frac
    frac = (i + 1) * 0.01
    delta = (frac - old) * TRACK
    s = {"out_of_track": False, "going_backwards": 0.0, "NormalizedSplinePosition": frac}
    tracker.update(s, delta, True, TRACK)
res = tracker.update(
    {"out_of_track": True, "going_backwards": 0.0, "NormalizedSplinePosition": 0.01},
    600.0, True, TRACK,
)
print("5. tour fauté      : completed=%s (attendu False)" % res["completed_clean_lap"])
assert res["completed_clean_lap"] is False, res

# 6. Écart à la ligne de course (anti longe-mur) : pénalité = coef * |gap| (plafonnée).
cfg_gap = SimpleNamespace(
    reward_progress_per_m=0.10, reward_time_per_sec=0.02, reward_collision_penalty=10.0,
    reward_gap_penalty_coef=0.05, reward_gap_penalty_cap=0.5,
)
prev = st(0.0, 0.0, 0.0, 0.0, 10.0)
cur_on_line = st(0.001, 1.0, 10.0, 0.0, 10.0)
cur_on_line["gap"] = 0.0
cur_wall = st(0.001, 1.0, 10.0, 0.0, 10.0)
cur_wall["gap"] = 6.0
r_line = progress_reward(prev, cur_on_line, TRACK, cfg_gap, z)
r_wall = progress_reward(prev, cur_wall, TRACK, cfg_gap, z)
print("6. sur la ligne    : reward=%.4f gap_penalty=%.4f" % (r_line["reward"], r_line["reward_gap_penalty"]))
print("6. longe-mur 6 m   : reward=%.4f gap_penalty=%.4f (attendu -0.30)" % (r_wall["reward"], r_wall["reward_gap_penalty"]))
assert r_line["reward_gap_penalty"] == 0.0, r_line
assert abs(r_wall["reward_gap_penalty"] - (-0.30)) < 1e-9, r_wall
assert r_wall["reward"] < r_line["reward"], (r_wall, r_line)

# 7. Pénalité accélérateur : plein gaz → pénalité ; neutre → 0.
cfg_thr = SimpleNamespace(
    reward_progress_per_m=0.10, reward_time_per_sec=0.02, reward_collision_penalty=10.0,
    reward_gap_penalty_coef=0.05, reward_gap_penalty_cap=0.5, reward_throttle_penalty=0.02,
)
prev = st(0.0, 0.0, 0.0, 0.0, 10.0)
cur_full = st(0.001, 1.0, 10.0, 0.0, 10.0)
cur_full["gap"] = 0.0
cur_full["actions_1"] = 1.0  # plein gaz
cur_neutral = st(0.001, 1.0, 10.0, 0.0, 10.0)
cur_neutral["gap"] = 0.0
cur_neutral["actions_1"] = 0.0  # pédale neutre
r_full = progress_reward(prev, cur_full, TRACK, cfg_thr, z)
r_neutral = progress_reward(prev, cur_neutral, TRACK, cfg_thr, z)
print("7. plein gaz : throttle_penalty=%.4f reward=%.4f" % (r_full["reward_throttle_penalty"], r_full["reward"]))
print("7. neutre    : throttle_penalty=%.4f reward=%.4f" % (r_neutral["reward_throttle_penalty"], r_neutral["reward"]))
assert abs(r_full["reward_throttle_penalty"] - (-0.02)) < 1e-9, r_full
assert r_neutral["reward_throttle_penalty"] == 0.0, r_neutral

print("\nOK: 4 règles vérifiées (progression, temps, collision, tour) + anti-exploitation + écart ligne + accélérateur.")
