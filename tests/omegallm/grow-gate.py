#!/usr/bin/env python3
"""Compile every build.sh target, then check growth on the native host binary.

External verification only. Usage: grow-gate.py COMPILERS.json OUTPUT --core N
The JSON object maps each build.sh target name to its pinned compiler's path.
The a64efi compiler keeps its existing ../a64efi/efirt.om companion.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def targets(script):
    start = 'case "$TARGET" in\n'
    if script.count(start) != 1:
        raise ValueError('build.sh must have exactly one target case')
    case = script.split(start, 1)[1].split('\nesac', 1)[0]
    labels = re.findall(r'^\s+([^\n)]+)\)', case, flags=re.M)
    names = []
    for label in labels:
        if label == '*':
            continue
        if not re.fullmatch(r'[a-z0-9]+(?:\|[a-z0-9]+)*', label):
            raise ValueError('unrecognized target label: ' + label)
        names.extend(label.split('|'))
    if not names or len(names) != len(set(names)):
        raise ValueError('empty or duplicate build target inventory')
    return names


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('compilers', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--core', required=True, type=int)
    args = p.parse_args()
    build = Path(__file__).resolve().with_name('build.sh')
    names = targets(build.read_text())
    compilers = json.loads(args.compilers.read_text())
    if not isinstance(compilers, dict) or set(compilers) != set(names):
        raise ValueError('compiler map must cover exactly these targets: ' + ', '.join(names))
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    failed = False
    for name in names:
        compiler = Path(compilers[name]).expanduser().resolve()
        env = dict(os.environ, TARGET=name, OMC=str(compiler),
                   OUT=str(output / name), CORE=str(args.core))
        print('compiler', name, hashlib.sha256(compiler.read_bytes()).hexdigest(), flush=True)
        result = subprocess.run(['sh', str(build)], env=env, capture_output=True, timeout=120)
        (output / (name + '.log')).write_bytes(result.stdout + result.stderr)
        print(result.stdout.decode(errors='replace'), end='')
        print(result.stderr.decode(errors='replace'), end='')
        print('BUILD_TARGET', name, 'rc=' + str(result.returncode), flush=True)
        failed |= result.returncode != 0
    if failed:
        raise SystemExit(1)
    print('ALL_TARGET_BUILDS_PASS', len(names), flush=True)
    command = ['taskset', '-c', str(args.core), 'nice', '-n', '19', sys.executable, '-B',
               str(build.with_name('grow-check.py')), str(output / 'aarch64'),
               str(Path(compilers['aarch64']).expanduser().resolve())]
    result = subprocess.run(command, capture_output=True, timeout=120)
    (output / 'host-growth.log').write_bytes(result.stdout + result.stderr)
    print(result.stdout.decode(errors='replace'), end='')
    print(result.stderr.decode(errors='replace'), end='')
    print('HOST_GROWTH rc=' + str(result.returncode), flush=True)
    if result.returncode != 0:
        raise SystemExit(1)
    print('GROW_GATE_PASS')


if __name__ == '__main__':
    main()
