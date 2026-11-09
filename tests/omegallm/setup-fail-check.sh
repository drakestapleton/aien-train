#!/bin/sh
# L1014: a failed GPU setup must print its stage and error on stderr and exit 75, never trap BOUNDS (103).
# Builds the gb10 source, then scratch copies whose nvstart fails at its first step, before it opens
# /dev/nvidiactl, with a chosen nvstage and error: 35:81 (RM NV_ERR_NO_MEMORY at the step that waits
# while another job holds the chip: the busy text), 21:81 (the same status at a memory allocation with
# no wait: the no-wait text) and 35:22 (any other error: the general text). Each case expects
# exit 75, empty stdout, its own text and neither of the other two. No /dev/nvidia* file is opened, so
# the GPU and its driver are never touched.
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
busy='seen while another job holds the GPU'
nofit='at a step with no wait and no retry'
other='positive is driver status, negative is errno'
for c in 35:81 21:81 35:22; do
  st=${c%:*}; e=${c#*:}
  OLD="$old" STG=$st ERR=$e python3 -I - "$src" "$out/shim$st-$e.om" <<'PY'
import os, sys
s = open(sys.argv[1]).read()
o = os.environ['OLD']
assert s.count(o) == 1
a, b = o.split('\n', 1)
open(sys.argv[2], 'w').write(s.replace(o, a + '\nif ne get nvstate 0 0\nput nvstage 0 %s\nput nverr 0 %s\nret false\nend\n' % (os.environ['STG'], os.environ['ERR']) + b))
PY
  "${OMC:?set OMC}" < "$out/shim$st-$e.om" > "$out/shim$st-$e"
  chmod +x "$out/shim$st-$e"
  case $c in
    35:81) want=$busy; no1=$nofit; no2=$other ;;
    21:81) want=$nofit; no1=$busy; no2=$other ;;
    *) want=$other; no1=$busy; no2=$nofit ;;
  esac
  rc=0
  "$out/shim$st-$e" gdiag "${CK:?set CK}" "$out/tokens.bin" 0 > "$out/shim$st-$e.out" 2> "$out/shim$st-$e.err" < /dev/null || rc=$?
  er=$out/shim$st-$e.err
  if [ "$rc" != 75 ] || [ -s "$out/shim$st-$e.out" ] || ! grep -q "GPU setup failed at stage $st, error $e (" "$er" \
     || ! grep -qF "$want" "$er" || grep -qF "$no1" "$er" || grep -qF "$no2" "$er"; then
    echo "FAIL stage=$st error=$e rc=$rc"; cat "$er"; fail=1
  else
    echo "PASS stage=$st error=$e rc=75: $(cat "$er")"
  fi
done
exit $fail
