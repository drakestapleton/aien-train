#!/usr/bin/env python3
"""Referee for `ollm serve` (DRA-119, native/omegallm/serve.om).

Usage: serve-check.py PORT OLLM CK MERGES [PARITYDIR]
Talks to an `ollm serve` already listening on 127.0.0.1:PORT and prints one line per check,
`PASS name detail` or `FAIL name detail`, then `SUMMARY pass=N fail=M`; exit 1 on any FAIL.
The content oracle is the same binary's `sample` command (the CLI's sampler, cmdsamp) on the
interim template, decoded with Python's UTF-8 decoder (errors="replace", the maximal-subpart
U+FFFD practice that serve.om follows); each parity_ check also compares the sha256 of the served
text (UTF-8) with the sha256 of `sample`'s raw stdout and keeps both in PARITYDIR. The model id
oracle reads the checkpoint header here (model_id), independently of serve.om.
"""
import hashlib
import http.client
import json
import os
import socket
import struct
import subprocess
import sys
import time

PORT, OLLM, CK, MERGES = int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
# optional 5th argument: a directory for the parity files (served and sampled bytes per case)
PDIR = sys.argv[5] if len(sys.argv) > 5 else None
HOST = "127.0.0.1"
results = []


def model_id(path):
    """The id serve.om must report, read here from the checkpoint header (ckpt.om layout):
    magic u64 at 0 (OLLMCK01 -> 1, OLLMCK02 -> 2), V T D H F L B u64 at 8..64, step at 72,
    payload FNV-1a 64 at header length - 8 (112 for CK01, 120 for CK02)."""
    with open(path, "rb") as f:
        h = f.read(120)
    mg = struct.unpack_from("<Q", h, 0)[0]
    ver = {int.from_bytes(b"OLLMCK01", "little"): 1, int.from_bytes(b"OLLMCK02", "little"): 2}[mg]
    v, t, d, hh, _f, l, _b = struct.unpack_from("<7Q", h, 8)
    step = struct.unpack_from("<Q", h, 72)[0]
    fnv = struct.unpack_from("<Q", h, (120 if ver == 2 else 112) - 8)[0]
    return f"ollm-ck0{ver}-v{v}-t{t}-d{d}-h{hh}-l{l}-step{step}-fnv{fnv:016x}"


MID = model_id(CK)
print("MODEL_ID", MID, flush=True)


def check(name, ok, detail=""):
    results.append(ok)
    print(("PASS" if ok else "FAIL"), name, detail, flush=True)


def call(method, path, body=None, raw=None, timeout=600):
    c = http.client.HTTPConnection(HOST, PORT, timeout=timeout)
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    hdr = {"Content-Type": "application/json", "Authorization": "Bearer "} if data is not None else {}
    t0 = time.monotonic()
    c.request(method, path, body=data, headers=hdr)
    r = c.getresponse()
    out = r.read()
    dt = time.monotonic() - t0
    ctype = r.getheader("Content-Type", "")
    c.close()
    return r.status, ctype, out, dt


def template(msgs):
    return "".join(f"{m['role']}: {m.get('content') or ''}\n" for m in msgs) + "assistant: "


def oracle_raw(msgs, seed, n, tm):
    p = subprocess.run([OLLM, "sample", CK, str(seed), str(n), str(tm), template(msgs), MERGES],
                       capture_output=True, check=True)
    return p.stdout


def parity(name, served, sampled):
    """served text (UTF-8) against `ollm sample`'s raw stdout bytes: equal sha256, files kept"""
    a = served.encode("utf-8") if served is not None else b""
    ha, hb = hashlib.sha256(a).hexdigest(), hashlib.sha256(sampled).hexdigest()
    if PDIR:
        os.makedirs(PDIR, exist_ok=True)
        with open(os.path.join(PDIR, f"{name}.serve"), "wb") as f:
            f.write(a)
        with open(os.path.join(PDIR, f"{name}.sample"), "wb") as f:
            f.write(sampled)
    check(f"parity_{name}", served is not None and ha == hb, f"serve_sha256={ha} sample_sha256={hb} bytes={len(a)}/{len(sampled)}")


def err_code(out):
    try:
        e = json.loads(out)["error"]
        return e["code"], e["message"], e["type"]
    except Exception as x:  # noqa: BLE001 - any shape error is a FAIL
        return None, repr(x), None


def sse(out):
    events, done = [], False
    for line in out.decode().split("\n"):
        if not line.startswith("data: "):
            continue
        d = line[6:]
        if d == "[DONE]":
            done = True
            continue
        events.append(json.loads(d))
    return events, done


# --- positive -------------------------------------------------------------------------------
st, ct, out, _ = call("GET", "/health")
h = json.loads(out) if st == 200 else {}
check("health", st == 200 and h.get("status") == "ok" and h.get("in_flight") == 0, f"{st} {out!r}")

st, ct, out, _ = call("GET", "/v1/models")
ids = [m["id"] for m in json.loads(out).get("data", [])] if st == 200 else []
check("models", st == 200 and ids == [MID] and ct.startswith("application/json"), f"{st} {ids} want {MID}")

msgs = [{"role": "user", "content": "What is Omega?"}]
for tm, seed, n in ((0, 7, 12), (800, 7, 12)):
    req = {"model": "ollm", "messages": msgs, "max_tokens": n, "temperature": tm / 1000, "seed": seed}
    st, ct, out, dt = call("POST", "/v1/chat/completions", req)
    j = json.loads(out) if st == 200 else {}
    ch = (j.get("choices") or [{}])[0]
    u = j.get("usage", {})
    content = ch.get("message", {}).get("content")
    raw = oracle_raw(msgs, seed, n, tm)
    want = raw.decode("utf-8", errors="replace")
    ct_n = u.get("completion_tokens", 0)
    ok = (st == 200 and j.get("object") == "chat.completion" and j.get("model") == MID
          and ch.get("finish_reason") in ("stop", "length")
          and ch["message"]["role"] == "assistant" and u.get("total_tokens") == u.get("prompt_tokens", 0) + ct_n
          and 1 <= ct_n <= n and (ch.get("finish_reason") != "length" or ct_n == n) and content == want)
    tps = ct_n / dt if dt > 0 else 0
    check(f"chat_json_t{tm}", ok, f"{st} model={j.get('model')} usage={u} finish={ch.get('finish_reason')} s={dt:.2f} tok/s={tps:.3f} content={content!r} oracle={want!r}")
    parity(f"json_t{tm}_seed{seed}_n{n}", content, raw)

    req.update(stream=True, stream_options={"include_usage": True})
    st, ct, out, dt = call("POST", "/v1/chat/completions", req)
    ev, done = sse(out) if st == 200 else ([], False)
    deltas = [e["choices"][0]["delta"] for e in ev if e.get("choices")]
    text = "".join(d.get("content", "") for d in deltas)
    fins = [e["choices"][0].get("finish_reason") for e in ev if e.get("choices")]
    usage = [e["usage"] for e in ev if e.get("usage")]
    ok = (st == 200 and ct.startswith("text/event-stream") and done and deltas and deltas[0].get("role") == "assistant"
          and all(e.get("object") == "chat.completion.chunk" and e.get("model") == MID for e in ev)
          and fins[-1] == ch.get("finish_reason")
          and all(f is None for f in fins[:-1]) and text == content and usage == [u] and ev[-1].get("choices") == [])
    check(f"chat_sse_t{tm}", ok, f"{st} events={len(ev)} done={done} usage={usage} s={dt:.2f} text={text!r}")
    parity(f"sse_t{tm}_seed{seed}_n{n}", text if st == 200 else None, raw)

# allen-chat's body shapes (/opt/allen-chat/allen_chat.py): system + user, tools, tool_choice none
ac = {"model": "omega", "messages": [{"role": "system", "content": "Be brief."}, {"role": "user", "content": "hi"}],
      "max_tokens": 4, "temperature": 0.3, "stream": False,
      "tools": [{"type": "function", "function": {"name": "x", "parameters": {"type": "object"}}}], "tool_choice": "none"}
st, ct, out, _ = call("POST", "/v1/chat/completions", ac)
j = json.loads(out) if st == 200 else {}
check("allen_chat_shape", st == 200 and j["choices"][0]["finish_reason"] in ("stop", "length") and "tool_calls" not in j["choices"][0]["message"], f"{st} {out[:200]!r}")

# --- negative controls ------------------------------------------------------------------------
long_text = " ".join(f"word{i} omega{i * 7}" for i in range(300))[:3800]
st, ct, out, _ = call("POST", "/v1/chat/completions", {"messages": [{"role": "user", "content": long_text}], "max_tokens": 4})
code, msg, typ = err_code(out)
check("refuse_context", st == 400 and code == "context_length_exceeded" and "context window is 256" in msg, f"{st} {code} {msg!r}")

st, ct, out, _ = call("POST", "/v1/chat/completions", {"messages": [{"role": "user", "content": "x" * 4100}]})
code, msg, typ = err_code(out)
check("refuse_template_bytes", st == 400 and code == "invalid_request" and "4000" in msg, f"{st} {code} {msg!r}")

for name, raw in (("refuse_bad_json", b"{\"messages\": [}"), ("refuse_not_object", b"[1]"),
                  ("refuse_trailing", b"{\"messages\":[{\"role\":\"user\",\"content\":\"a\"}]} x")):
    st, ct, out, _ = call("POST", "/v1/chat/completions", raw=raw)
    code, msg, typ = err_code(out)
    check(name, st == 400 and typ == "invalid_request_error", f"{st} {code} {msg!r}")

bad = [("refuse_empty_messages", {"messages": []}),
       ("refuse_array_content", {"messages": [{"role": "user", "content": [{"type": "text", "text": "a"}]}]}),
       ("refuse_no_role", {"messages": [{"content": "a"}]}),
       ("refuse_neg_temp", {"messages": msgs, "temperature": -1}),
       ("refuse_hot_temp", {"messages": msgs, "temperature": 2.5}),
       ("refuse_zero_max", {"messages": msgs, "max_tokens": 0}),
       ("refuse_n2", {"messages": msgs, "n": 2}),
       ("refuse_stream_str", {"messages": msgs, "stream": "yes"})]
for name, body in bad:
    st, ct, out, _ = call("POST", "/v1/chat/completions", body)
    code, msg, typ = err_code(out)
    check(name, st == 400 and code == "invalid_request", f"{st} {code} {msg!r}")

st, ct, out, _ = call("POST", "/v1/chat/completions", raw=b"{\"messages\":[{\"role\":\"user\",\"content\":\"a\"}],\"temperature\":1e-3}")
code, msg, typ = err_code(out)
check("refuse_exp_temp", st == 400 and code == "invalid_request" and "temperature" in msg, f"{st} {code} {msg!r}")

st, ct, out, _ = call("GET", "/v1/nope")
check("refuse_404", st == 404 and err_code(out)[0] == "not_found", f"{st} {out!r}")
st, ct, out, _ = call("GET", "/v1/chat/completions")
check("refuse_405", st == 405 and err_code(out)[0] == "method_not_allowed", f"{st} {out!r}")

s = socket.create_connection((HOST, PORT), timeout=30)
s.sendall(b"POST /v1/chat/completions HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\nContent-Length: 1000000\r\n\r\n")
resp = b""
while True:
    b = s.recv(65536)
    if not b:
        break
    resp += b
s.close()
check("refuse_413", resp.startswith(b"HTTP/1.1 413") and b"request_too_large" in resp, f"{resp[:120]!r}")

# One request per connection: a client that keeps its connection open (allen-chat pools one)
# must not hold the serial listener; the next client is answered at once.
held = http.client.HTTPConnection(HOST, PORT, timeout=30)
held.request("GET", "/health")
r = held.getresponse()
r.read()
conn_hdr = (r.getheader("Connection") or "").lower()
t0 = time.monotonic()
st, ct, out, _ = call("GET", "/health", timeout=5)
dt = time.monotonic() - t0
held.close()
check("held_conn_not_blocking", conn_hdr == "close" and st == 200 and dt < 2,
      f"Connection={conn_hdr!r} next={st} in {dt:.3f}s")

# A connection that never sends a head is dropped after the 10 s head deadline.
silent = socket.create_connection((HOST, PORT), timeout=30)
t0 = time.monotonic()
st, ct, out, _ = call("GET", "/health", timeout=30)
dt = time.monotonic() - t0
silent.close()
check("silent_conn_dropped", st == 200 and 8 < dt < 15, f"next={st} after {dt:.3f}s")

st, ct, out, _ = call("GET", "/health")
check("alive_after_negatives", st == 200, f"{st}")

fails = results.count(False)
print(f"SUMMARY pass={results.count(True)} fail={fails}", flush=True)
sys.exit(1 if fails else 0)
