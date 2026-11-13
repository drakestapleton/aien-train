#!/usr/bin/env python3
"""External BF16 decode oracle. Requires an already authorized GPU window."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--candidate', type=Path, required=True)
p.add_argument('--baseline', type=Path, required=True)
p.add_argument('--compiler', type=Path, required=True)
p.add_argument('--source', type=Path, required=True, help='candidate concatenated build source')
p.add_argument('--checkpoint', type=Path, action='append', required=True)
p.add_argument('--merges', type=Path, required=True)
p.add_argument('--output', type=Path, required=True)
a = p.parse_args()
a.output.mkdir(parents=True, exist_ok=False)
assert os.environ.get('SPARK_WINDOW'), 'authorized SPARK_WINDOW required'
sha = lambda x: hashlib.sha256(x.read_bytes()).hexdigest()
inputs = [a.candidate, a.baseline, a.compiler, a.source, a.merges] + a.checkpoint
report = {'window': os.environ['SPARK_WINDOW'], 'verdict': 'RUNNING',
          'inputs': {str(x.resolve()): sha(x) for x in inputs}, 'checks': []}
def save():
    (a.output/'result.json').write_text(json.dumps(report, indent=2)+'\n')
save()
def run(tag, binary, args, expected=0, data=None):
    cmd = [str(binary.resolve()), *map(str,args)]
    r = subprocess.run(cmd, input=data, capture_output=True, timeout=300)
    (a.output/(tag+'.stdout')).write_bytes(r.stdout)
    (a.output/(tag+'.stderr')).write_bytes(r.stderr)
    report['checks'].append({'tag': tag, 'argv': cmd, 'exit': r.returncode,
                            'stdout_sha256': hashlib.sha256(r.stdout).hexdigest(),
                            'stderr_sha256': hashlib.sha256(r.stderr).hexdigest()})
    save()
    assert r.returncode in (expected if isinstance(expected, tuple) else (expected,)), (tag, r.returncode, expected)
    return r.stdout
def compare(tag, ck, prompt, mode, binary=None, expected=0):
    out = run(tag, binary or a.candidate, ['gdbench',ck,250,prompt,a.merges,mode],expected)
    lines = out.decode().splitlines()
    points = [list(map(int,x.split()[1:])) for x in lines if x.startswith('GQ ')]
    total = [list(map(int,x.split()[1:])) for x in lines if x.startswith('GDQ ')]
    assert len(points) == 250 and len(total) == 1, ('incomplete-comparison',tag)
    assert [x[0] for x in points] == list(range(250)), ('step-sequence',tag)
    assert total[0][0] == 250
    assert total[0][1] == sum(x[4] for x in points), ('difference-count',tag)
    assert total[0][2] == max(x[5] for x in points), ('maximum-error',tag)
    assert total[0][3] == sum(x[2]!=x[3] and x[6]>500000000 for x in points), ('divergence-count',tag)
    if mode == 8:
        assert total[0][2] <= 250000000 and total[0][3] == 0, ('BF16-accuracy',tag)
    if mode == 2:
        assert total[0][1:] == [0,0,0], ('f32-regression',tag)
    return out
def profile(tag, binary, ck):
    out = run(tag,binary,['gdbench',ck,1,'Once upon a time',a.merges,7])
    ids = [int(x.split()[1]) for x in out.decode().splitlines() if x.startswith('GP ')]
    assert ids, ('missing-profile',tag)
    return sum(27 <= i <= 36 for i in ids)
try:
    prompts = ['The Omega compiler reads a program and',
               'Once upon a time, a small fox found a red ball.',
               '1 2 3 4 5. The answer is',
               'fn main to int ret 0 end. '+('The moon and stars were bright. '*45)]
    for i,ck in enumerate(a.checkpoint):
        for j,prompt in enumerate(prompts):
            compare(f'bf16-{i}-{j}',ck,prompt,8)
        compare(f'f32-{i}',ck,prompts[0],2)
        layers = struct.unpack_from('<Q',ck.read_bytes()[:64],48)[0]
        assert profile(f'profile-{i}',a.candidate,ck) == 3*layers, 'BF16-dispatch-coverage'
        # Preserve pre-existing full-BF16 comparison and its failed tolerance outcome.
        old = compare(f'old-baseline-{i}',ck,prompts[0],4,a.baseline,(0,42))
        old_rc = report['checks'][-1]['exit']
        now = compare(f'old-candidate-{i}',ck,prompts[0],4,a.candidate,old_rc)
        assert old == now, 'legacy-mode-regression'
        for binary,label in [(a.baseline,'base'),(a.candidate,'candidate')]:
            run(f'empty-{i}-{label}',binary,['gdbench',ck,250,'',a.merges,2],2)
        args = ['gsampb',ck,0,64,0,prompts[1],a.merges]
        sample = run(f'sample-{i}-1',a.candidate,args)
        assert sample and sample == run(f'sample-{i}-2',a.candidate,args), 'sample-repeatability'
    # Disable every new BF16 selector in the actual compiled source. The profile
    # oracle must detect the no-op implementation even though f32 meets tolerance.
    source = a.source.read_bytes()
    needle = b'put bfdec 0 1\n'
    assert source.count(needle) == 3, 'mutant-selector-count'
    mutant = source.replace(needle,b'put bfdec 0 0\n')
    image = run('mutant-build',a.compiler,[],data=mutant)
    path = a.output/'no-bf16'
    path.write_bytes(image); path.chmod(0o700)
    assert profile('mutant-profile',path,a.checkpoint[0]) == 0, 'no-op-control-not-exercised'
    for x in inputs:
        assert sha(x) == report['inputs'][str(x.resolve())], ('input-changed',str(x))
    report['verdict']='PASS'
    print('BF16_INFERENCE PASS',len(report['checks']),'checks',flush=True)
except BaseException as e:
    report['verdict']='FAIL'
    report['error']=repr(e)
    raise
finally:
    save()
