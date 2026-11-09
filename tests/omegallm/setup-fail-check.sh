#!/bin/sh
# L1014: a failed GPU setup must print its stage and error on stderr and exit 75, never trap BOUNDS (103).
# Builds the gb10 source, then a scratch copy whose nvstart fails at its first step, before it opens
# /dev/nvidiactl, with nvstage 35 (the step that retries while another job holds the chip) and error
# 81 (RM NV_ERR_NO_MEMORY, the busy case) or 22 (other); expects exit 75, empty stdout and the message
# for that error. No /dev/nvidia* file is opened, so the GPU and its driver are never touched.
# Usage: OMC=<omc> CK=<checkpoint, V 4096> sh tests/omegallm/setup-fail-check.sh   (CORE as in build.sh)
# gdiag loads CK and a small generated token file (u16 little-endian, 8192 tokens below 4096), then
# ggopen fails in the shim; gpu buffers 2 and 3 are never allocated, the case that trapped before.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
out=${OUT:-$(mktemp -d)}
TARGET=gb10 OUT=$out sh "$here/build.sh" >/dev/null
src=$out/ollm.om
old='put nvstage 0 1
r = fopen nvctl 0 len nvctl 524290 0'
fail=0
python3 -I -c "import sys; open(sys.argv[1],'wb').write(b''.join(((i*7919)%4096).to_bytes(2,'little') for i in range(8192)))" "$out/tokens.bin"
for e in 81 22; do
  OLD="$old" ERR=$e python3 -I - "$src" "$out/shim$e.om" <<'PY'
import os, sys
s = open(sys.argv[1]).read()
o = os.environ['OLD']
assert s.count(o) == 1
a, b = o.split('\n', 1)
open(sys.argv[2], 'w').write(s.replace(o, a + '\nif ne get nvstate 0 0\nput nvstage 0 35\nput nverr 0 %s\nret false\nend\n' % os.environ['ERR'] + b))
PY
  "${OMC:?set OMC}" < "$out/shim$e.om" > "$out/shim$e"
  chmod +x "$out/shim$e"
  if [ "$e" = 81 ]; then want='out of memory: seen while another job holds the GPU'; else want='not the out-of-memory status 81'; fi
  rc=0
  "$out/shim$e" gdiag "${CK:?set CK}" "$out/tokens.bin" 0 > "$out/shim$e.out" 2> "$out/shim$e.err" < /dev/null || rc=$?
  if [ "$rc" != 75 ] || [ -s "$out/shim$e.out" ] || ! grep -q "GPU setup failed at stage 35, error $e (" "$out/shim$e.err" \
     || ! grep -qF "$want" "$out/shim$e.err"; then
    echo "FAIL error=$e rc=$rc"; cat "$out/shim$e.err"; fail=1
  else
    echo "PASS error=$e rc=75: $(cat "$out/shim$e.err")"
  fi
done
exit $fail
