#!/usr/bin/env python3
"""Referee for `ollm serve` (DRA-119, native/omegallm/serve.om).

Usage: serve-check.py PORT OLLM CK MERGES [TPORT [ALLEN_PROMPT]]
Talks to an `ollm serve` already listening on 127.0.0.1:PORT (default options) and, when TPORT is
given, to a second one started with `tplmax=4000 test=1` on TPORT. Prints one line per check,
`PASS name detail` or `FAIL name detail` (or `NOT_RUN name reason`, not counted), then
`SUMMARY pass=N fail=M`; exit 1 on any FAIL. Every check is protocol only (no quality claim).
The content oracle is the same binary's `sample` command (the CLI's sampler, cmdsamp) on the
interim template, decoded with Python's UTF-8 decoder (errors="replace", the maximal-subpart
U+FFFD practice that serve.om follows); each parity_ check also compares the sha256 of the served
text (UTF-8) with the sha256 of `sample`'s raw stdout and, when the environment names
SERVE_PARITY_DIR, keeps both there. The model id oracle reads the checkpoint header here
(model_id), independently of serve.om. Tool-call checks script the model's output with the
test-only member ollm_test_output, so they test the protocol, not the model.
"""
import hashlib
import http.client
import json
import os
import socket
import struct
import subprocess
import sys
import threading
import time

PORT, OLLM, CK, MERGES = int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
TPORT = int(sys.argv[5]) if len(sys.argv) > 5 else 0
ALLEN = sys.argv[6] if len(sys.argv) > 6 else "/opt/allen-chat/system-prompt.txt"
TLOG = os.environ.get("SERVE_TLOG", "")
SAMPLE_VERB = os.environ.get("SAMPLE_VERB", "sample")
if SAMPLE_VERB not in ("sample", "gsample", "gsampb"):
    raise SystemExit("unsupported SAMPLE_VERB")
# optional: a directory for the parity files (served and sampled bytes per case)
PDIR = os.environ.get("SERVE_PARITY_DIR") or None
HOST = "127.0.0.1"
results = []
LAST = {}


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


def call(method, path, body=None, raw=None, timeout=600, port=None):
    c = http.client.HTTPConnection(HOST, port or PORT, timeout=timeout)
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    hdr = {"Content-Type": "application/json", "Authorization": "Bearer "} if data is not None else {}
    t0 = time.monotonic()
    c.request(method, path, body=data, headers=hdr)
    r = c.getresponse()
    out = r.read()
    dt = time.monotonic() - t0
    ctype = r.getheader("Content-Type", "")
    LAST[threading.get_ident()] = {k.lower(): v for k, v in r.getheaders()}
    c.close()
    return r.status, ctype, out, dt


def template(msgs):
    return "".join(f"{m['role']}: {m.get('content') or ''}\n" for m in msgs) + "assistant: "


def oracle_raw(msgs, seed, n, tm):
    p = subprocess.run([OLLM, SAMPLE_VERB, CK, str(seed), str(n), str(tm), template(msgs), MERGES],
                       capture_output=True, check=True)
    return p.stdout


def oracle_tpl(tpl, seed, n, tm):
    p = subprocess.run([OLLM, SAMPLE_VERB, CK, str(seed), str(n), str(tm), tpl, MERGES],
                       capture_output=True, check=True)
    return p.stdout.decode("utf-8", errors="replace")


def oracle(msgs, seed, n, tm):
    return oracle_tpl(template(msgs), seed, n, tm)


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


# --- parity with the retired 35B (serve layer) -------------------------------------------------
def post(body, port=None, raw=None):
    st, ct, out, _ = call("POST", "/v1/chat/completions", body, raw=raw, port=port)
    j = json.loads(out) if st == 200 else {}
    return st, (j.get("choices") or [{}])[0], out


def post_sse(body, port=None, raw=None):
    st, ct, out, _ = call("POST", "/v1/chat/completions", dict(body, stream=True) if body is not None else None, raw=raw, port=port)
    ev, done = sse(out) if st == 200 else ([], False)
    deltas = [e["choices"][0]["delta"] for e in ev if e.get("choices")]
    text = "".join(d.get("content") or "" for d in deltas)
    fins = [e["choices"][0].get("finish_reason") for e in ev if e.get("choices")]
    calls = [tc for d in deltas for tc in (d.get("tool_calls") or [])]
    ok = st == 200 and done and all(f is None for f in fins[:-1])
    return ok, text, (fins[-1] if fins else None), calls


def raw_with(body, extra):
    """body as JSON with the literal member text extra appended (numbers json.dumps would write with an exponent)."""
    return (json.dumps(body)[:-1] + ", " + extra + "}").encode()


def refused(body, word, port=None, raw=None, code_want="invalid_request"):
    st, ct, out, _ = call("POST", "/v1/chat/completions", body, raw=raw, port=port)
    code, msg, typ = err_code(out)
    return st == 400 and code == code_want and word in msg, f"{st} {code} {msg!r}"


check("health_idle", h.get("busy") is False and h.get("in_flight") == 0, f"{h}")

base = {"messages": msgs, "max_tokens": 12, "temperature": 0, "seed": 7}
greedy = oracle(msgs, 7, 12, 0)
sample8 = oracle(msgs, 7, 12, 800)
st, ch0, out = post(base)
fin0 = ch0.get("finish_reason")

# content as an array of text parts, joined with no separator
parts = [{"role": "user", "content": [{"type": "text", "text": "What is "}, {"type": "text", "text": "Omega?"}]}]
st, ch, out = post(dict(base, messages=parts))
check("content_parts", st == 200 and ch.get("message", {}).get("content") == greedy, f"{st} {out[:160]!r} oracle={greedy!r}")
img = [{"role": "user", "content": [{"type": "text", "text": "a"}, {"type": "image_url", "image_url": {"url": "http://127.0.0.1/x.png"}}]}]
check("refuse_image_part", *refused(dict(base, messages=img), "image_url"))
check("refuse_part_no_text", *refused(dict(base, messages=[{"role": "user", "content": [{"type": "text"}]}]), "parts"))

# stop: a substring that occurs once in the greedy output cuts it there (JSON and SSE)
stop = next((greedy[i:i + L] for L in (3, 2, 4) for i in range(2, len(greedy) - L + 1)
             if greedy[i:i + L].isascii() and greedy[i:i + L].isprintable() and greedy.count(greedy[i:i + L]) == 1), None)
if stop is None:
    check("stop_found", False, f"no unique printable ASCII substring in {greedy!r}")
else:
    want = greedy[:greedy.index(stop)]
    for name, sv in (("stop_str", stop), ("stop_array", ["@@absent@@", stop])):
        st, ch, out = post(dict(base, stop=sv))
        check(f"{name}_json", st == 200 and ch["message"]["content"] == want and ch["finish_reason"] == "stop",
              f"stop={stop!r} {out[:200]!r} want={want!r}")
        ok, text, fin, _ = post_sse(dict(base, stop=sv))
        check(f"{name}_sse", ok and text == want and fin == "stop", f"stop={stop!r} text={text!r} fin={fin} want={want!r}")
st, ch, out = post(dict(base, stop="@@absent@@"))
check("stop_absent_control", st == 200 and ch["message"]["content"] == greedy and ch["finish_reason"] == fin0,
      f"{out[:200]!r} fin0={fin0}")
for name, sv in (("refuse_stop_empty", ""), ("refuse_stop_nine", ["a"] * 9), ("refuse_stop_number", 5),
                 ("refuse_stop_long", "x" * 129)):
    check(name, *refused(dict(base, stop=sv), "stop"))

# top_k / top_p at temperature 0.8 (fixed seed 7)
s8 = dict(base, temperature=0.8)
check("sample_differs_from_greedy", sample8 != greedy, f"sample={sample8!r} greedy={greedy!r}")
for name, extra, want in (("top_k1_is_greedy", '"top_k": 1', greedy), ("top_p_min_is_greedy", '"top_p": 0.000001', greedy),
                          ("top_p0_is_greedy", '"top_p": 0', greedy),
                          ("top_k0_is_sample", '"top_k": 0', sample8), ("top_k_neg1_is_sample", '"top_k": -1', sample8),
                          ("top_p1_is_sample", '"top_p": 1', sample8), ("top_k_V_is_sample", '"top_k": 4096', sample8)):
    st, ch, out = post(None, raw=raw_with(s8, extra))
    check(name, st == 200 and ch["message"]["content"] == want, f"{extra} {out[:200]!r} want={want!r}")
mid = raw_with(s8, '"top_k": 40, "top_p": 0.9')
st, ch1, out1 = post(None, raw=mid)
st2, ch2, out2 = post(None, raw=mid)
ok, text, fin, _ = post_sse(None, raw=raw_with(dict(s8, stream=True), '"top_k": 40, "top_p": 0.9'))
c1 = ch1.get("message", {}).get("content")
check("top_kp_repeat_and_sse", st == 200 and st2 == 200 and c1 == ch2.get("message", {}).get("content") and ok and text == c1,
      f"json={c1!r} sse={text!r}")
check("top_kp_filters_control", c1 is not None and c1 != sample8, f"filtered={c1!r} unfiltered={sample8!r}")
for name, extra, word in (("refuse_top_p_neg", '"top_p": -0.1', "top_p"), ("refuse_top_p_big", '"top_p": 1.5', "top_p"),
                          ("refuse_top_p_exp", '"top_p": 1e-3', "top_p"), ("refuse_top_k_str", '"top_k": "x"', "top_k"),
                          ("refuse_top_k_frac", '"top_k": 1.5', "top_k"), ("refuse_top_k_neg2", '"top_k": -2', "top_k")):
    check(name, *refused(None, word, raw=raw_with(s8, extra)))

# tools and a tool-call history render into the documented template (oracle on the same text)
tools = [{"type": "function", "function": {"name": "get_weather", "parameters": {"type": "object", "properties": {"city": {"type": "string"}}}}}]
hist = [{"role": "user", "content": "Weather in Paris?"},
        {"role": "assistant", "content": None, "tool_calls": [
            {"id": "c1", "type": "function", "function": {"name": "get_weather", "arguments": "{\"city\":\"Paris\"}"}},
            {"id": "c2", "type": "function", "function": {"name": "get_weather", "arguments": {"city": "Rome"}}}]},
        {"role": "tool", "tool_call_id": "c1", "content": "sunny"}]
tpl = ("tools: " + json.dumps(tools) + "\nuser: Weather in Paris?\nassistant: "
       + "<tool_call>{\"name\":\"get_weather\",\"arguments\":{\"city\":\"Paris\"}}</tool_call>"
       + "<tool_call>{\"name\":\"get_weather\",\"arguments\":" + json.dumps({"city": "Rome"}) + "}</tool_call>"
       + "\ntool: sunny\nassistant: ")
want = oracle_tpl(tpl, 7, 4, 0)  # 4 tokens: this prompt is over 200 tokens and every token reruns the forward
st, ch, out = post(dict(base, messages=hist, tools=tools, tool_choice="none", max_tokens=4))
check("tools_history_template", st == 200 and ch["message"]["content"] == want and "tool_calls" not in ch["message"],
      f"{st} {out[:200]!r} oracle={want!r}")
st, ch, out = post(dict(base, messages=hist, tool_choice="none", max_tokens=4))
check("tools_absent_control", st == 200 and ch["message"]["content"] != want, f"{out[:160]!r}")
check("refuse_tool_calls_shape", *refused(dict(base, messages=[{"role": "assistant", "tool_calls": [{"id": "c"}]}]), "tool_calls"))
check("refuse_tools_no_name", *refused(dict(base, tools=[{"type": "function", "function": {}}]), "tools"))
check("refuse_tool_choice", *refused(dict(base, tools=tools, tool_choice="sometimes"), "tool_choice"))
check("refuse_content_absent", *refused(dict(base, messages=[{"role": "user"}]), "content"))
check("refuse_test_member", *refused(dict(base, ollm_test_output="hi"), "test=1"))

# token-based sizing: the template cap is 65536 bytes here; beyond 4000 bytes the context decides
check("big_template_is_context", *refused({"messages": [{"role": "user", "content": "x" * 5000}]}, "context window is 256",
                                           code_want="context_length_exceeded"))
check("refuse_template_bytes", *refused({"messages": [{"role": "user", "content": "x" * 66000}]}, "over 65536 bytes"))
if os.path.exists(ALLEN):
    with open(ALLEN, encoding="utf-8") as f:
        sp = f.read()
    st, ct, out, _ = call("POST", "/v1/chat/completions", {"messages": [{"role": "system", "content": sp}, {"role": "user", "content": "hi"}], "max_tokens": 8})
    code, msg, typ = err_code(out)
    nt = int(msg.split()[2]) if code == "context_length_exceeded" else 0
    check("allen_prompt_context", st == 400 and code == "context_length_exceeded" and "context window is 256" in msg and nt > 256,
          f"bytes={len(sp.encode())} {st} {code} {msg!r}")
else:
    print("NOT_RUN allen_prompt_context", ALLEN, "absent", flush=True)

# --- negative controls ------------------------------------------------------------------------
long_text = " ".join(f"word{i} omega{i * 7}" for i in range(300))[:3800]
st, ct, out, _ = call("POST", "/v1/chat/completions", {"messages": [{"role": "user", "content": long_text}], "max_tokens": 4})
code, msg, typ = err_code(out)
check("refuse_context", st == 400 and code == "context_length_exceeded" and "context window is 256" in msg, f"{st} {code} {msg!r}")

for name, raw in (("refuse_bad_json", b"{\"messages\": [}"), ("refuse_not_object", b"[1]"),
                  ("refuse_trailing", b"{\"messages\":[{\"role\":\"user\",\"content\":\"a\"}]} x")):
    st, ct, out, _ = call("POST", "/v1/chat/completions", raw=raw)
    code, msg, typ = err_code(out)
    check(name, st == 400 and typ == "invalid_request_error", f"{st} {code} {msg!r}")

bad = [("refuse_empty_messages", {"messages": []}),
       ("refuse_content_number", {"messages": [{"role": "user", "content": 5}]}),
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

# the JSON parser's tape holds 65532 tokens: past it the body is 413 request_too_large, not invalid_json
for name, n, want in (("refuse_json_tokens", 70000, 413), ("json_tokens_under_cap_control", 60000, 200)):
    st, ct, out, _ = call("POST", "/v1/chat/completions", {"messages": msgs, "max_tokens": 1, "temperature": 0, "x": [0] * n})
    code, msg, typ = err_code(out) if st != 200 else (None, "", None)
    ok = st == 413 and code == "request_too_large" and "65532 JSON tokens" in msg if want == 413 else st == 200
    check(name, ok, f"zeros={n} {st} {code} {msg!r}")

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

# A connection that sends nothing waits in a pending slot: the next client is answered at once, and
# the silent one is closed unanswered 10 s after its accept. Control: a connection that started a
# head does hold the serial listener, up to its 10 s head deadline (the documented bound).
silent = socket.create_connection((HOST, PORT), timeout=30)
t_s = time.monotonic()
time.sleep(0.1)
t0 = time.monotonic()
st, ct, out, _ = call("GET", "/health", timeout=30)
dt = time.monotonic() - t0
check("silent_conn_not_blocking", st == 200 and dt < 1, f"next={st} after {dt:.3f}s")
partial = socket.create_connection((HOST, PORT), timeout=30)
partial.sendall(b"GET /health HTTP/1.1\r\n")
time.sleep(0.1)
t0 = time.monotonic()
st, ct, out, _ = call("GET", "/health", timeout=30)
dt = time.monotonic() - t0
partial.close()
check("partial_head_holds_control", st == 200 and 7 < dt < 15, f"next={st} after {dt:.3f}s")
try:
    eof = silent.recv(64)
except OSError as e:
    eof = repr(e).encode()
dts = time.monotonic() - t_s
silent.close()
check("silent_conn_closed_10s", eof == b"" and 8 < dts < 20, f"recv={eof!r} after {dts:.3f}s")

st, ct, out, _ = call("GET", "/health")
check("alive_after_negatives", st == 200, f"{st}")


# --- POST /v1/completions: prompt is the whole template (start token + prompt, no role lines) ---
def cpost(body, port=None, raw=None):
    st, ct, out, _ = call("POST", "/v1/completions", body, raw=raw, port=port)
    j = json.loads(out) if st == 200 else {}
    return st, j, out


def crefused(body, word, port=None, raw=None, code_want="invalid_request"):
    st, ct, out, _ = call("POST", "/v1/completions", body, raw=raw, port=port)
    code, msg, typ = err_code(out)
    return st == 400 and code == code_want and word in msg, f"{st} {code} {msg!r}"


cprompt = "fn main to long\n"
cwant = oracle_tpl(cprompt, 7, 8, 0)
st, j, out = cpost({"model": "ollm", "prompt": cprompt, "max_tokens": 8, "temperature": 0, "seed": 7})
ch = (j.get("choices") or [{}])[0]
u = j.get("usage", {})
check("cmpl_greedy_parity", st == 200 and j.get("object") == "text_completion" and j.get("id", "").startswith("cmpl-ollm-")
      and ch.get("index") == 0 and ch.get("finish_reason") in ("stop", "length") and ch.get("text") == cwant
      and "message" not in ch and u.get("total_tokens") == u.get("prompt_tokens", 0) + u.get("completion_tokens", 0)
      and 1 <= u.get("completion_tokens", 0) <= 8, f"{st} {out[:240]!r} oracle={cwant!r}")
chatw = oracle_tpl("user: " + cprompt + "\nassistant: ", 7, 8, 0)
check("cmpl_no_chat_template_control", chatw != cwant, f"chat_template={chatw!r} raw={cwant!r}")
st, j, out = cpost({"prompt": cprompt, "max_tokens": 8, "top_p": 0, "temperature": 0.8, "seed": 7})
check("cmpl_top_p0_is_greedy", st == 200 and (j.get("choices") or [{}])[0].get("text") == cwant, f"{out[:200]!r}")
cb = {"prompt": cprompt, "max_tokens": 4}
for name, body, word in (("cmpl_refuse_stream", dict(cb, stream=True), "stream is not supported on /v1/completions"),
                         ("cmpl_refuse_messages", dict(cb, messages=msgs), "takes prompt"),
                         ("cmpl_refuse_tools", dict(cb, tools=tools), "takes prompt"),
                         ("cmpl_refuse_tool_choice", dict(cb, tool_choice="none"), "takes prompt"),
                         ("cmpl_refuse_no_prompt", {"max_tokens": 4}, "prompt must be a non-empty string"),
                         ("cmpl_refuse_prompt_number", dict(cb, prompt=5), "prompt must be a non-empty string"),
                         ("cmpl_refuse_prompt_array", dict(cb, prompt=["a"]), "prompt must be a non-empty string"),
                         ("cmpl_refuse_prompt_empty", dict(cb, prompt=""), "prompt must be a non-empty string"),
                         ("cmpl_refuse_n2", dict(cb, n=2), "n = 1"),
                         ("cmpl_refuse_prompt_bytes", dict(cb, prompt="x" * 66000), "over 65536 bytes")):
    check(name, *crefused(body, word))
check("cmpl_refuse_context", *crefused({"prompt": long_text, "max_tokens": 4}, "context window is 256", code_want="context_length_exceeded"))
st, ct, out, _ = call("GET", "/v1/completions")
check("cmpl_refuse_405", st == 405 and err_code(out)[0] == "method_not_allowed", f"{st} {out!r}")
st, ct, out, _ = call("GET", "/v1/nope")
check("refuse_404_lists_completions", st == 404 and "POST /v1/completions" in err_code(out)[1], f"{st} {out!r}")
st, ct, out, _ = call("GET", "/health")
check("alive_after_cmpl", st == 200, f"{st}")

# --- second server: tplmax=4000 test=1 (scripted output: protocol checks, not model checks) ----
if TPORT:
    st, ct, out, _ = call("GET", "/health", port=TPORT)
    check("t_health_idle", st == 200 and json.loads(out) == {"status": "ok", "in_flight": 0, "busy": False}, f"{st} {out!r}")
    check("t_refuse_template_bytes", *refused({"messages": [{"role": "user", "content": "x" * 4100}]}, "over 4000 bytes", port=TPORT))

    tools2 = tools + [{"type": "function", "function": {"name": "get_time"}}]
    user = [{"role": "user", "content": "Weather in Paris?"}]
    tb = {"messages": user, "tools": tools2, "max_tokens": 200, "temperature": 0}

    plain = "hello world, no tools here"
    st, ch, out = post(dict(tb, ollm_test_output=plain), port=TPORT)
    check("t_forced_plain", st == 200 and ch["message"]["content"] == plain and ch["finish_reason"] == "stop"
          and "tool_calls" not in ch["message"], f"{out[:200]!r}")

    one = 'Sure.\n<tool_call>{"name": "get_weather", "arguments": {"city": "Paris"}}</tool_call>\n'
    st, ch, out = post(dict(tb, ollm_test_output=one), port=TPORT)
    m = ch.get("message", {})
    tc = m.get("tool_calls") or [{}]
    f = tc[0].get("function", {})
    check("t_tool_call_json", st == 200 and ch["finish_reason"] == "tool_calls" and m.get("content") == "Sure." and len(tc) == 1
          and tc[0].get("id", "").startswith("call_") and tc[0].get("type") == "function" and f.get("name") == "get_weather"
          and f.get("arguments") == '{"city": "Paris"}', f"{out[:300]!r}")
    ok, text, fin, calls = post_sse(dict(tb, ollm_test_output=one), port=TPORT)
    cf = calls[0].get("function", {}) if calls else {}
    check("t_tool_call_sse", ok and text == "Sure." and fin == "tool_calls" and len(calls) == 1 and calls[0].get("index") == 0
          and calls[0].get("id", "").startswith("call_") and cf.get("name") == "get_weather" and cf.get("arguments") == '{"city": "Paris"}',
          f"text={text!r} fin={fin} calls={calls}")

    two = '<tool_call>{"name":"get_weather","arguments":"{\\"city\\":\\"Rome\\"}"}</tool_call> <tool_call>{"name":"get_time"}</tool_call>'
    st, ch, out = post(dict(tb, ollm_test_output=two), port=TPORT)
    m = ch.get("message", {})
    tc = m.get("tool_calls") or []
    check("t_tool_calls_two", st == 200 and ch["finish_reason"] == "tool_calls" and m.get("content") is None and len(tc) == 2
          and [t["function"]["name"] for t in tc] == ["get_weather", "get_time"]
          and [t["function"]["arguments"] for t in tc] == ['{"city":"Rome"}', "{}"] and tc[0]["id"] != tc[1]["id"], f"{out[:400]!r}")

    # controls: each is the same text with one thing wrong, so it stays plain content (finish stop)
    for name, body in (("t_ctl_undeclared", dict(tb, ollm_test_output=one.replace("get_weather", "launch"))),
                       ("t_ctl_bad_json", dict(tb, ollm_test_output=one.replace('"Paris"}}', '"Paris"}'))),
                       ("t_ctl_trailing_text", dict(tb, ollm_test_output=one + "and more")),
                       ("t_ctl_tool_choice_none", dict(tb, ollm_test_output=one, tool_choice="none")),
                       ("t_ctl_no_tools", {"messages": user, "max_tokens": 200, "temperature": 0, "ollm_test_output": one})):
        st, ch, out = post(body, port=TPORT)
        check(name + "_json", st == 200 and ch["finish_reason"] == "stop" and ch["message"]["content"] == body["ollm_test_output"]
              and "tool_calls" not in ch["message"], f"{out[:300]!r}")
        ok, text, fin, calls = post_sse(body, port=TPORT)
        check(name + "_sse", ok and fin == "stop" and text == body["ollm_test_output"] and not calls, f"text={text!r} fin={fin}")

    # a role tool message after an assistant tool_calls turn is accepted and answered (one tool
    # declared: with two the prompt is 265 tokens, past T = 256)
    st, ch, out = post(dict(tb, messages=hist, tools=tools, ollm_test_output="It is sunny in Paris."), port=TPORT)
    check("t_tool_result_turn", st == 200 and ch["message"]["content"] == "It is sunny in Paris." and ch["finish_reason"] == "stop",
          f"{out[:200]!r}")

    # busy: while a delayed stream generates, /health reports it and a second completion gets 503
    slow = " ".join(f"w{i}" for i in range(20))
    box = {}
    th = threading.Thread(target=lambda: box.update(r=post_sse({"messages": user, "max_tokens": 200, "temperature": 0,
                                                                 "ollm_test_output": slow, "ollm_test_delay_ms": 300}, port=TPORT)))
    th.start()
    time.sleep(1.5)
    st, ct, out, _ = call("GET", "/health", port=TPORT)
    hb = json.loads(out) if st == 200 else {}
    stm, ct, outm, _ = call("GET", "/v1/models", port=TPORT)
    st5, ct, out5, _ = call("POST", "/v1/chat/completions", base, port=TPORT)
    ra = LAST[threading.get_ident()].get("retry-after")
    code, msg, typ = err_code(out5)
    th.join()
    ok, text, fin, _ = box.get("r", (False, "", None, []))
    check("t_busy_health", hb == {"status": "ok", "in_flight": 1, "busy": True} and stm == 200, f"{st} {out!r} models={stm}")
    check("t_busy_503", st5 == 503 and code == "server_busy" and ra == "1", f"{st5} {code} retry-after={ra!r} {msg!r}")
    check("t_busy_stream_whole", ok and text == slow and fin == "stop", f"text={text!r} fin={fin}")
    st, ct, out, _ = call("GET", "/health", port=TPORT)
    check("t_health_after", st == 200 and json.loads(out).get("in_flight") == 0, f"{out!r}")

    slowb = {"messages": user, "max_tokens": 200, "temperature": 0, "ollm_test_output": slow, "ollm_test_delay_ms": 300}
    # side connections during a generation: silent ones wait in pending slots and cost it nothing;
    # control: one that started a head stalls the side channel up to its 250 ms head deadline
    box = {}
    th = threading.Thread(target=lambda: box.update(r=post_sse(slowb, port=TPORT)))
    th.start()
    time.sleep(1.0)
    sil = [socket.create_connection((HOST, TPORT), timeout=30) for _ in range(3)]
    time.sleep(0.3)
    t0 = time.monotonic()
    st, ct, out, _ = call("GET", "/health", port=TPORT)
    d1 = time.monotonic() - t0
    hb1 = json.loads(out) if st == 200 else {}
    part = socket.create_connection((HOST, TPORT), timeout=30)
    part.sendall(b"GET /health HTTP/1.1\r\n")
    t0 = time.monotonic()
    st, ct, out, _ = call("GET", "/health", port=TPORT)
    d2 = time.monotonic() - t0
    hb2 = json.loads(out) if st == 200 else {}
    th.join()
    part.close()
    for s_ in sil:
        s_.close()
    ok, text, fin, _ = box.get("r", (False, "", None, []))
    check("t_side_silent_no_stall", hb1.get("busy") is True and d1 < 0.2 and ok and text == slow,
          f"health {d1:.3f}s {hb1} stream_ok={ok} text_ok={text == slow}")
    check("t_side_partial_head_control", hb2.get("busy") is True and 0.15 < d2 < 1.5, f"health {d2:.3f}s {hb2}")

    # a non-streaming client that leaves mid-generation frees the slot at the next token
    # (svgone); control: a client that stays gets its whole answer and the slot stays busy
    body = json.dumps(slowb).encode()
    gone = socket.create_connection((HOST, TPORT), timeout=30)
    gone.sendall(b"POST /v1/chat/completions HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\nContent-Length: "
                 + str(len(body)).encode() + b"\r\n\r\n" + body)
    time.sleep(1.0)
    gone.close()
    time.sleep(1.0)
    st, ct, out, _ = call("GET", "/health", port=TPORT)
    hg = json.loads(out) if st == 200 else {}
    check("t_disconnect_frees_slot", hg == {"status": "ok", "in_flight": 0, "busy": False}, f"{st} {out!r}")
    if TLOG:
        with open(TLOG) as f:
            lines = [l.split() for l in f if l.startswith("C 499 ")]
        check("t_disconnect_logged", len(lines) >= 1 and lines[0][4] == "4", f"{lines}")
    else:
        print("NOT_RUN t_disconnect_logged SERVE_TLOG unset", flush=True)
    box = {}
    th = threading.Thread(target=lambda: box.update(r=post(slowb, port=TPORT)))
    th.start()
    time.sleep(2.0)
    st, ct, out, _ = call("GET", "/health", port=TPORT)
    hk = json.loads(out) if st == 200 else {}
    th.join()
    stk, chk, outk = box.get("r", (0, {}, b""))
    check("t_connected_stays_control", hk.get("in_flight") == 1 and stk == 200 and chk.get("message", {}).get("content") == slow
          and chk.get("finish_reason") == "stop", f"health={hk} {stk} {outk[:120]!r}")
    st, ch, out = post(base, port=TPORT)
    check("t_idle_not_busy_control", st == 200 and ch["message"]["content"] == greedy, f"{out[:200]!r}")

    # /v1/completions on the test server: scripted output, busy 503, and a client that leaves
    cslow = {"prompt": "x", "max_tokens": 200, "temperature": 0, "ollm_test_output": slow, "ollm_test_delay_ms": 300}
    st, j, out = cpost(dict(cslow, ollm_test_delay_ms=0), port=TPORT)
    check("t_cmpl_forced", st == 200 and j["choices"][0]["text"] == slow and j["choices"][0]["finish_reason"] == "stop", f"{out[:200]!r}")
    box = {}
    th = threading.Thread(target=lambda: box.update(r=cpost(cslow, port=TPORT)))
    th.start()
    time.sleep(1.5)
    st, ct, out, _ = call("GET", "/health", port=TPORT)
    hb = json.loads(out) if st == 200 else {}
    st5, ct, out5, _ = call("POST", "/v1/completions", cb, port=TPORT)
    ra = LAST[threading.get_ident()].get("retry-after")
    code, msg, typ = err_code(out5)
    th.join()
    stb, jb, outb = box.get("r", (0, {}, b""))
    check("t_cmpl_busy_503", hb.get("busy") is True and st5 == 503 and code == "server_busy" and ra == "1", f"health={hb} {st5} {code} {msg!r}")
    check("t_cmpl_busy_whole", stb == 200 and (jb.get("choices") or [{}])[0].get("text") == slow, f"{outb[:200]!r}")
    body = json.dumps(cslow).encode()
    gone = socket.create_connection((HOST, TPORT), timeout=30)
    gone.sendall(b"POST /v1/completions HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\nContent-Length: "
                 + str(len(body)).encode() + b"\r\n\r\n" + body)
    time.sleep(1.0)
    gone.close()
    time.sleep(1.0)
    st, ct, out, _ = call("GET", "/health", port=TPORT)
    hg = json.loads(out) if st == 200 else {}
    check("t_cmpl_disconnect_frees_slot", hg == {"status": "ok", "in_flight": 0, "busy": False}, f"{st} {out!r}")
    if TLOG:
        with open(TLOG) as f:
            lines = [l.split() for l in f if l.startswith("C 499 ")]
        check("t_cmpl_disconnect_logged", len(lines) == 2 and lines[1][4] == "4" and int(lines[1][3]) < 200, f"{lines}")
    else:
        print("NOT_RUN t_cmpl_disconnect_logged SERVE_TLOG unset", flush=True)

fails = results.count(False)
print(f"SUMMARY pass={results.count(True)} fail={fails}", flush=True)
sys.exit(1 if fails else 0)
