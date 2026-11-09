#!/bin/sh
# L1014: a failed GPU setup must print its stage and error on stderr and exit 75, never trap BOUNDS (103).
# Builds the gb10 source, then a scratch copy whose nvalc fails class 52928 (nvstage 35, the step that
# retries while the chip is busy) with error 81 (busy) or 22 (other); expects exit 75, empty stdout and a
# message naming stage 35 and the error.
# Usage: OMC=<omc> CK=<checkpoint, V 4096> sh tests/omegallm/setup-fail-check.sh
# gdiag loads CK and a small generated token file (u16 little-endian, 8192 tokens below 4096), then ggopen
# fails in the shim before any chip work; the GPU is never touched.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
out=${OUT:-$(mktemp -d)}
TARGET=gb10 OUT=$out sh "$here/build.sh" >/dev/null
src=$out/ollm.om
old='nhput 12 cls
r = devcall get nvfd 0 uint 3223340587'
fail=0
python3 -I -c "import sys; open(sys.argv[1],'wb').write(b''.join(((i*7919)%4096).to_bytes(2,'little') for i in range(8192)))" "$out/tokens.bin"
for e in 81 22; do
  OLD="$old" ERR=$e python3 -I - "$src" "$out/shim$e.om" <<'PY'
import os, sys
s = open(sys.argv[1]).read()
o = os.environ['OLD']
assert s.count(o) == 1
open(sys.argv[2], 'w').write(s.replace(o, 'nhput 12 cls\nif eq cls 52928\nput nverr 0 %s\nret 0\nend\n' % os.environ['ERR'] + o.split('\n', 1)[1]))
PY
  "${OMC:?set OMC}" < "$out/shim$e.om" > "$out/shim$e"
  chmod +x "$out/shim$e"
  rc=0
  "$out/shim$e" gdiag "${CK:?set CK}" "$out/tokens.bin" 0 > "$out/shim$e.out" 2> "$out/shim$e.err" < /dev/null || rc=$?
  if [ "$rc" != 75 ] || [ -s "$out/shim$e.out" ] || ! grep -q "GPU setup failed at stage 35, error $e" "$out/shim$e.err"; then
    echo "FAIL error=$e rc=$rc"; cat "$out/shim$e.err"; fail=1
  else
    echo "PASS error=$e rc=75: $(cat "$out/shim$e.err")"
  fi
done
exit $fail
