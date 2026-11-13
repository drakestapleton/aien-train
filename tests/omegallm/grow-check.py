#!/usr/bin/env python3
"""External host oracle for ollm grow; Python is never a product dependency.

Usage: python3 tests/omegallm/grow-check.py BUILD_DIR OMC
Runs product and reduced-bank cases, then requires each compiled mutation to fail.
"""
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

import oracle as ref


def run(binary, *args, expected=0):
    p = subprocess.run([str(binary), *map(str, args)], capture_output=True, timeout=120)
    if p.returncode != expected:
        raise AssertionError((args[0], p.returncode, expected, p.stderr.decode(errors='replace')))
    return p.stdout


def check(binary, root):
    root.mkdir()
    train = root / 'train.txt'
    held = root / 'held.txt'
    train.write_bytes(b'abc abcd abcde\n' * 64)
    held.write_bytes(b'bcde abc cab\n' * 32)
    for fmt in (1, 2):
        old, new = root / f'old{fmt}.ck', root / f'new{fmt}.ck'
        # Small enough for a per-weight independent oracle, but crosses the bx banks at L=4.
        run(binary, 'init', old, 256, 8, 16, 2, 32, 2, 2, 17, 12, 3000,
            *([] if fmt == 1 else [2]))
        run(binary, 'train', old, train, 3, 1)
        src = ref.read_ck1(old)
        src['params'][0] = -0.0  # exercise bit preservation, not merely float equality
        old.write_bytes(ref.ck1_bytes(src))
        before = old.read_bytes()
        assert any(src['m']) and any(src['v']), 'fixture must have optimizer history'
        out = run(binary, 'grow', old, new, 4, 12, 3000)
        dst = ref.read_ck1(new)
        assert out == f"G 2 4 {dst['P']}\n".encode()
        assert old.read_bytes() == before, 'separate input modified'
        assert dst['magic'] == src['magic'] and dst['G'] == src['G']
        assert dst['c'] == dict(src['c'], L=4)
        assert dst['seed'] == src['seed'] and dst['step'] == 0
        assert dst['total'] == 12 and dst['lr'] == 0.003
        assert not any(dst['m']) and not any(dst['v']), 'optimizer not reset'
        source_tensors = dict((n, src['params'][o:o+r*c]) for n,o,r,c in ref.tensor_specs(src['c']))
        initialized = ref.init_params(dst['c'], dst['seed'])
        for name, off, rows, cols in ref.tensor_specs(dst['c']):
            actual = dst['params'][off:off+rows*cols]
            if name in source_tensors:
                assert struct.pack('<%dd' % len(actual), *actual) == struct.pack('<%dd' % len(actual), *source_tensors[name]), ('learned tensor changed', name)
            elif name.split('.')[0] in ('wo', 'w2'):
                assert actual == [0.0] * (rows*cols), ('residual not silent', name)
            else:
                assert actual == initialized[off:off+rows*cols], ('initializer mismatch', name)
        # Check the real binary's predictions, plus the separately implemented forward/gradient.
        assert run(binary, 'eval', old, held, 4).split()[2:] == run(binary, 'eval', new, held, 4).split()[2:]
        for seed, temp, prompt in [(1, 0, 'abc'), (7, 800, 'cab'), (11, 400, 'abc cab abc cab')]:
            assert run(binary, 'sample', old, seed, 16, temp, prompt) == run(binary, 'sample', new, seed, 16, temp, prompt)
        seqs = [(list(b'abc abcd'), list(b'bc abcde'))]
        old_loss, _ = ref.loss_and_grad(src['c'], src['params'], seqs)
        new_loss, grad = ref.loss_and_grad(dst['c'], dst['params'], seqs)
        assert old_loss == new_loss, 'oracle forward changed'
        for name, off, rows, cols in ref.tensor_specs(dst['c']):
            if name in ('wo.2', 'w2.2', 'wo.3', 'w2.3'):
                assert any(grad[off:off+rows*cols]), ('dead new branch', name)
        repeat = root / f'repeat{fmt}.ck'
        run(binary, 'grow', old, repeat, 4, 12, 3000)
        assert repeat.read_bytes() == new.read_bytes(), 'growth not reproducible'
        whole, split = root / f'whole{fmt}.ck', root / f'split{fmt}.ck'
        shutil.copyfile(new, whole)
        shutil.copyfile(new, split)
        run(binary, 'train', whole, train, 4, 1)
        run(binary, 'train', split, train, 2, 1)
        run(binary, 'train', split, train, 4, 1)
        assert whole.read_bytes() == split.read_bytes(), 'resume differs'
        learned = ref.read_ck1(whole)
        for name, off, rows, cols in ref.tensor_specs(dst['c']):
            if name in ('wo.2', 'w2.2', 'wo.3', 'w2.3', 'wq.2', 'w1.2'):
                assert learned['params'][off:off+rows*cols] != dst['params'][off:off+rows*cols], ('no learning', name)
        # Repeated growth and the current supported depth boundary retain all learned tensors.
        deep = root / f'deep{fmt}.ck'
        run(binary, 'grow', whole, deep, 16, 12, 3000)
        assert run(binary, 'eval', whole, held, 2).split()[2:] == run(binary, 'eval', deep, held, 2).split()[2:]
        deeper = ref.read_ck1(deep)
        assert deeper['c']['L'] == 16
        old_tensors = {n: learned['params'][o:o+r*c] for n,o,r,c in ref.tensor_specs(learned['c'])}
        for name, off, rows, cols in ref.tensor_specs(deeper['c']):
            if name in old_tensors:
                assert struct.pack('<%dd' % (rows*cols), *deeper['params'][off:off+rows*cols]) == struct.pack('<%dd' % (rows*cols), *old_tensors[name]), ('repeat growth lost tensor', name)
        for index, args in enumerate([(2,12,3000), (1,12,3000), (17,12,3000), (4,0,3000),
                                      (4,1000000,3000), (4,12,0)]):
            bad = root / f'bad{fmt}-{index}.ck'
            run(binary, 'grow', old, bad, *args, expected=12)
            assert not bad.exists()
        missing = root / f'args{fmt}.ck'
        run(binary, 'grow', old, missing, 18446744073709551615, 12, 3000, expected=2)
        assert not missing.exists()
        run(binary, 'grow', old, missing, 4, 12, expected=2)
        assert not missing.exists()
        broken = root / f'broken{fmt}.ck'
        raw = bytearray(before)
        raw[-1] ^= 1
        broken.write_bytes(raw)
        run(binary, 'grow', broken, missing, 4, 12, 3000, expected=14)
        assert not missing.exists()
        for nonfinite in (float('inf'), float('-inf'), float('nan')):
            badsrc = dict(src, params=src['params'].copy())
            badsrc['params'][0] = nonfinite
            broken.write_bytes(ref.ck1_bytes(badsrc))
            run(binary, 'grow', broken, missing, 4, 12, 3000, expected=54)
            assert not missing.exists()
    return 'PASS'


def compile_source(omc, source, out):
    with out.open('wb') as stream:
        p = subprocess.run([str(omc)], input=source.encode(), stdout=stream, stderr=subprocess.PIPE, timeout=120)
    assert p.returncode == 0, p.stderr.decode()
    out.chmod(0o700)


def main():
    build, omc = map(lambda s: Path(s).resolve(), sys.argv[1:])
    binary = build / 'ollm'
    source = (build / 'ollm.om').read_text()
    results = {'binary_sha256': hashlib.sha256(binary.read_bytes()).hexdigest()}
    with tempfile.TemporaryDirectory(prefix='grow-check-') as tmp:
        root = Path(tmp)
        results['product'] = check(binary, root / 'product')
        # Use exactly the existing bx variant capacities; compile an independent copy.
        bank = source
        for old, new in [('const OWC ulong 15833472', 'const OWC ulong 8400'),
                         ('const OGC ulong 15833472', 'const OGC ulong 5000'),
                         ('const OAC ulong 15016192', 'const OAC ulong 12344')]:
            assert bank.count(old) == 1
            bank = bank.replace(old, new)
        bank_binary = root / 'bank'
        compile_source(omc, bank, bank_binary)
        results['cross_bank'] = check(bank_binary, root / 'cross-bank')
        mutations = {
            'attention_not_silent': ('oiset opwo l mul get og 2 get og 2 0.0', 'oiset opwo l mul get og 2 get og 2 0.1'),
            'ffn_not_silent': ('oiset opw2 l mul get og 2 get og 4 0.0', 'oiset opw2 l mul get og 2 get og 4 0.1'),
            'signed_zero_lost': ('ogrowcopy oldg', 'ogrowcopy oldg\nowp 0 fabs owg 0'),
            'lost_old_weights': ('ogrowcopy oldg', 'note mutation: omit learned weights'),
            'lost_final_gain': ('owp add get og 33 j ocsg add oldg j', 'owp add get og 33 j 1.0'),
            'stale_optimizer': ('ozerom mul 2 p', 'note mutation: omit optimizer reset'),
            'dead_new_inputs': ('ogrowcopy oldg', 'ogrowcopy oldg\nfor k ulong sub ll oldl\noiset opw1 add oldl k mul get og 2 get og 4 0.0\nend'),
        }
        for name, (old, new) in mutations.items():
            assert source.count(old) == 1, (name, 'mutation count')
            mutant = root / name
            compile_source(omc, source.replace(old, new), mutant)
            try:
                check(mutant, root / (name + '-work'))
            except AssertionError as exc:
                results[name] = 'CAUGHT: ' + str(exc)
            else:
                raise AssertionError('surviving mutant: ' + name)
    print(json.dumps(results, indent=2))
    print('GROW_PASS')


if __name__ == '__main__':
    main()
