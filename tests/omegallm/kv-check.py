#!/usr/bin/env python3
"""KV-cached decode check for e993f179 (native/omegallm/model.om okvlcp and okvkv), host CPU only.

e993f179 removed okvlcp's guard (any bank-B activation layer, l >= LAA, made ofwdi recompute every
row) and made okvlay restore and save each bank-B layer's K/V slices (okvkv) instead of flipping the
windows with oaflip. This check builds three ollm binaries with tests/omegallm/build.sh, all at the bx
capacities (the only shapes with bank-B layers that init accepts; LAA = 1 for 258 8 16 2 32 4):
  bx   the product, at the bx capacities
  kvg  bx plus the removed guard: the guarded path
  kvo  bx plus e993f179 without its bank-B slices (old oaflip, no restore): the control
and runs `ollm kvcmp CK N PROMPT MERGES` (ofwdi then olast against ofwd 0 then olast, f64 bits of every
logit) on each case. Required per case:
  bx   exit 0, ndiff 0, and the cache was used (some step starts past row 0)
  kvg  exit 0, ndiff 0, every step starts at row 0 (so bank-B layers are present), and the same greedy
       tokens as bx in both passes; ofwd is the same code in both binaries, so bx's incremental
       logits are bit-identical to the guarded path's
  kvo  exit 43 with ndiff > 0 (the control must be caught)
Last line: KV_CHECK PASS cases=C controls=C caught=C, exit 0; else KV_CHECK FAIL ... and exit 1.
Env: OMC and CORE are passed to build.sh (its compiler pin is checked there).
"""
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
build = root / "tests/omegallm/build.sh"
SHAPE = ["258", "8", "16", "2", "32", "4", "1"]
SEEDS = ["7", "11"]
PROMPTS = ["a", "ab"]
STEPS = ["6", "12"]


def fail(msg):
    print(f"KV_CHECK FAIL {msg}")
    sys.exit(1)


def merges(path):
    # a valid OLLM BPE merges file, V = 258 (two merges), as tests/omegallm/ollm_metrics_bench.py writes it
    payload = struct.pack("<HHHH", ord("t"), ord("h"), ord("i"), ord("n"))
    h = 14695981039346656037
    for b in payload:
        h = ((h ^ b) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    path.write_bytes(struct.pack("<QQQ", 3550332126946413647, 258, h) + payload)


def kvcmp(binary, ck, n, prompt, m):
    p = subprocess.run([str(binary), "kvcmp", str(ck), n, prompt, str(m)],
                       capture_output=True, text=True, timeout=600)
    ki = [l.split() for l in p.stdout.splitlines() if l.startswith("KI ")]
    kf = [l.split() for l in p.stdout.splitlines() if l.startswith("KF ")]
    last = re.findall(r"^KVCMP (\d+) (\d+) (\d+) (\d+)$", p.stdout, re.M)
    if len(ki) != int(n) or len(kf) != int(n) or len(last) != 1:
        fail(f"{binary.name} kvcmp {n} {prompt!r}: rc={p.returncode} malformed output {p.stdout[-200:]!r} {p.stderr[-200:]!r}")
    return {"rc": p.returncode, "ndiff": int(last[0][1]),
            "t0": [int(r[3]) for r in ki], "ki": [r[4] for r in ki], "kf": [r[3] for r in kf]}


with tempfile.TemporaryDirectory(prefix="kv-check-") as tmp:
    tmp = Path(tmp)
    env = dict(os.environ, OUT=str(tmp))
    bins = {}
    for name, args, out in [("bx", ["--variant", "bx"], "ollm-var-bx"),
                            ("kvg", ["--variant", "kvg"], "ollm-var-kvg"),
                            ("kvo", ["--mutant", "kvo"], "ollm-mut-kvo")]:
        p = subprocess.run(["sh", str(build)] + args, env=env, capture_output=True, text=True, timeout=1800)
        if p.returncode != 0:
            fail(f"build.sh {' '.join(args)} rc={p.returncode}: {(p.stderr or p.stdout).strip()[-300:]}")
        bins[name] = tmp / out
    m = tmp / "m258"
    merges(m)
    cases = caught = 0
    for seed in SEEDS:
        ck = tmp / f"ck{seed}"
        p = subprocess.run([str(bins["bx"]), "init", str(ck)] + SHAPE + [seed, "10", "1000"],
                           capture_output=True, text=True, timeout=600)
        if p.returncode != 0:
            fail(f"init seed {seed} rc={p.returncode}")
        for prompt in PROMPTS:
            for n in STEPS:
                case = f"seed={seed} prompt={prompt!r} steps={n}"
                a = kvcmp(bins["bx"], ck, n, prompt, m)
                g = kvcmp(bins["kvg"], ck, n, prompt, m)
                o = kvcmp(bins["kvo"], ck, n, prompt, m)
                if a["rc"] != 0 or a["ndiff"] != 0:
                    fail(f"{case}: KV-cached decode differs from the full forward: rc={a['rc']} ndiff={a['ndiff']}")
                if max(a["t0"]) == 0:
                    fail(f"{case}: the cache was never used (every step started at row 0)")
                if g["rc"] != 0 or g["ndiff"] != 0:
                    fail(f"{case}: guarded path rc={g['rc']} ndiff={g['ndiff']}")
                if max(g["t0"]) != 0:
                    fail(f"{case}: guarded path reused rows (no bank-B layer at this shape): t0={g['t0']}")
                if a["ki"] != g["ki"] or a["kf"] != g["kf"]:
                    fail(f"{case}: tokens differ from the guarded path: {a['ki']} {g['ki']}")
                print(f"ok case {case} ndiff=0 t0={','.join(map(str, a['t0']))} guarded=identical")
                cases += 1
                if o["rc"] == 43 and o["ndiff"] > 0:
                    print(f"ok control kvo {case} caught ndiff={o['ndiff']}")
                    caught += 1
                else:
                    print(f"FAIL control kvo {case} ESCAPED rc={o['rc']} ndiff={o['ndiff']}")
    if caught != cases:
        fail(f"cases={cases} controls={cases} caught={caught}")
    print(f"KV_CHECK PASS cases={cases} controls={cases} caught={caught}")
