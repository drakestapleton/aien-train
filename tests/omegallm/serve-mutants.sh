#!/bin/sh
# serve-mutants.sh: negative controls of the serve gate (DRA-119). Each serve mutant of build.sh
# (one serve.om constant set to 0) is built and run through serve-check.sh, which must exit nonzero
# with the check written for that mutant failing:
#   smeth OMUTMETH  a known path answers other methods        -> FAIL refuse_405
#   spath OMUTPATH  other paths answered as /health           -> FAIL refuse_404
#   sbig  OMUTBIG   an over-bound body gets 400, not 413      -> FAIL refuse_413
#   sjson OMUTJSON  malformed JSON is served, not refused     -> FAIL refuse_bad_json
#   sloop OMUTLOOP  listens on 0.0.0.0, not 127.0.0.1         -> bind_loopback_only 0
#   sseed OMUTSEED  request seed shifted by one               -> FAIL parity_json_t800_seed7_n12
#   smid  OMUTMID   reports the fixed id `ollm`               -> FAIL models
# Every run is inside a private network namespace (bwrap --unshare-net, loopback only), so the
# sloop mutant's 0.0.0.0 listener reaches no outside interface.
# Env: OMC (the aarch64 pin of build.sh), CK, MERGES, OUT (receipt directory), BUILD (scratch for
# the mutant binaries), CORES (default 8-9), PORT (default 18292; the gate's second server takes
# PORT + 1). Prints one line per mutant,
# `MUTANT name CAUGHT|MISSED|BUILD_FAIL ...`, then `MUTANTS caught=N of M`; exit 0 only when every
# mutant is caught.
set -u
: "${OMC:?}" "${CK:?}" "${MERGES:?}" "${OUT:?}" "${BUILD:?}"
CORES=${CORES:-8-9}
PORT=${PORT:-18292}
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$OUT" "$BUILD"
caught=0
total=0
for m in smeth:refuse_405 spath:refuse_404 sbig:refuse_413 sjson:refuse_bad_json \
	sloop:bind_loopback_only sseed:parity_json_t800_seed7_n12 smid:models; do
	name=${m%%:*}
	want=${m#*:}
	total=$((total + 1))
	if ! OMC=$OMC OUT=$BUILD CORE=${CORES%%[-,]*} sh "$here/build.sh" --mutant "$name" >"$OUT/build-$name.log" 2>&1; then
		echo "MUTANT $name BUILD_FAIL $(tail -1 "$OUT/build-$name.log")"
		continue
	fi
	bwrap --dev-bind / / --unshare-net --proc /proc -- env OLLM="$BUILD/ollm-mut-$name" CK="$CK" \
		MERGES="$MERGES" OUT="$OUT/$name" PORT="$PORT" TPORT="$((PORT + 1))" CORES="$CORES" sh "$here/serve-check.sh" >"$OUT/$name.log" 2>&1
	rc=$?
	if [ $rc -ne 0 ] && grep -Eq "^(FAIL $want |$want 0 )" "$OUT/$name/referee.txt" 2>/dev/null; then
		caught=$((caught + 1))
		echo "MUTANT $name CAUGHT exit=$rc by $want; failing: $(grep -E '^FAIL |^[a-z_]+ 0 ' "$OUT/$name/referee.txt" | cut -d' ' -f1-2 | tr '\n' ' ')"
	else
		echo "MUTANT $name MISSED exit=$rc want $want"
	fi
done
echo "MUTANTS caught=$caught of $total"
[ $caught -eq $total ]
