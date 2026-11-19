#!/usr/bin/env python3
"""Pre-review checks supplementing the Omega LLM behavior gates."""
import ast
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

root = Path(sys.argv[1]).resolve() if len(sys.argv) == 2 else Path(__file__).resolve().parents[2]
referee = root / "tests/omegallm/serve-check.py"
wrapper = root / "tests/omegallm/serve-check.sh"


def kv_check():
    """e993f179's KV-cached decode (model.om okvlcp, okvkv) against the guarded path: tests/omegallm/kv-check.py."""
    p = subprocess.run([sys.executable, str(root / "tests/omegallm/kv-check.py")], capture_output=True, text=True)
    sys.stdout.write(p.stdout)
    sys.stderr.write(p.stderr)
    if p.returncode != 0:
        print(f"PRE_REVIEW FAIL: tests/omegallm/kv-check.py exit {p.returncode}")
        sys.exit(1)


tree = ast.parse(referee.read_text())
samplers = []
for node in ast.walk(tree):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        if isinstance(node.func.value, ast.Name) and node.func.value.id == "subprocess" and node.func.attr == "run":
            if node.args and isinstance(node.args[0], ast.List):
                args = node.args[0].elts
                if len(args) > 1 and isinstance(args[0], ast.Name) and args[0].id == "OLLM":
                    samplers.append(args[1])
assert samplers, "No sampler call found; update this check for the new referee structure"
configurable = any(isinstance(x, ast.Name) and x.id == "SAMPLE_VERB" for x in samplers)
if not configurable:
    assert all(isinstance(x, ast.Constant) and x.value == "sample" for x in samplers)
    print("PRE_REVIEW PASS: referee sampler is hardcoded to sample; environment cannot select it")
    kv_check()
    sys.exit(0)
assert all(isinstance(x, ast.Name) and x.id == "SAMPLE_VERB" for x in samplers)
assert any(isinstance(x, ast.Call) and len(x.args) == 2
           and isinstance(x.args[0], ast.Constant) and x.args[0].value == "SAMPLE_VERB"
           and isinstance(x.args[1], ast.Constant) and x.args[1].value == "sample"
           for x in ast.walk(tree)), "Inspect changed sampler default"
text = wrapper.read_text()
assert text.count("\npids=") == 1, "Wrapper setup boundary changed; inspect before updating check"
prefix = text.split("\npids=", 1)[0]
with tempfile.TemporaryDirectory(prefix="omega-review-") as tmp:
    fixture = Path(tmp) / "fixture"
    fixture.write_bytes(b"pre-review fixture\n")
    def selected(setup, verb, inherited):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"),
               "OLLM": str(fixture), "CK": str(fixture), "MERGES": str(fixture),
               "OUT": tmp, "ALLEN": str(Path(tmp) / "absent"), "VERB": verb}
        if inherited is not None:
            env["SAMPLE_VERB"] = inherited
        script = setup + '\nprintf "SELECTED=%s\\n" "${SAMPLE_VERB-UNSET}"\n'
        p = subprocess.run(["sh", "-c", script, str(wrapper)], env=env,
                           capture_output=True, text=True, timeout=10)
        assert p.returncode == 0, p.stderr
        lines = [s for s in p.stdout.splitlines() if s.startswith("SELECTED=")]
        assert len(lines) == 1, p.stdout
        value = lines[0].split("=", 1)[1]
        return "sample" if value == "UNSET" else value
    count = 0
    for verb in ["serve", "gserve", "gserveb"]:
        expected = "gsampb" if verb == "gserveb" else "sample"
        for inherited in [None, "sample", "gsample", "gsampb", "invalid"]:
            got = selected(prefix, verb, inherited)
            assert got == expected, (verb, inherited, got, expected)
            count += 1
    mutant, changed = re.subn(r"SAMPLE_VERB=(?:gsampb|sample)", ":", prefix)
    assert changed, "No sampler assignments found"
    assert selected(mutant, "serve", "gsampb") != "sample", "Control did not expose inherited sampler"
    print(f"PRE_REVIEW PASS: sampler environments={count}, unprotected control caught")
kv_check()
