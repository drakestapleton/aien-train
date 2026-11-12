#!/bin/sh
# AArch64 UEFI receipts for ollm: build the a64efi image (ollm-aa64.efi), boot it as
# \EFI\BOOT\BOOTAA64.EFI on a FAT disk under QEMU virt + EDK2 and compare its \OLLM\OUT.TXT and the
# files it wrote with a Linux build's run of the same job (tests/omegallm/efi-job.txt). Mutant b
# (OMUTB, a wrong gradient factor) must give a different body. A third boot runs the typed conversation
# (`ask`, eio.om) with two lines typed on the console and requires each answer to equal what the Linux
# build's `sample` prints for the same line and seed. On an AArch64 host with /dev/kvm the
# CPU is the host's (KVM); elsewhere QEMU emulates one. Virtualized evidence, not hardware.
# Usage: sh tests/omegallm/a64efi-receipts.sh   (from the directory that holds the aien-train clone
#        as ./aien-train, with data/TinyStoriesV2-GPT4-valid.txt and run/v0/ck-20000.bin beside it)
# Env: EV (output directory, default ev-a64efi), AOMC / EOMC (the aarch64 and a64efi compilers;
#      build.sh's defaults when unset), CORE (default 6), A64EFI_CODE (firmware, default
#      /usr/share/qemu-efi-aarch64/QEMU_EFI.fd), WAIT (seconds per boot, default 900).
# Exit 0 only when every row of EV/summary.tsv has status ok.
set -u
here=$(pwd); t=$here/aien-train/tests/omegallm
EV=${EV:-ev-a64efi}; CORE=${CORE:-6}; WAIT=${WAIT:-900}
CODE=${A64EFI_CODE:-/usr/share/qemu-efi-aarch64/QEMU_EFI.fd}
DATA=$here/data/TinyStoriesV2-GPT4-valid.txt; CK=$here/run/v0/ck-20000.bin
for f in "$DATA" "$CK" "$CODE"; do [ -f "$f" ] || { echo "missing $f" >&2; exit 2; }; done
for c in qemu-system-aarch64 mformat mcopy mmd timeout; do command -v $c > /dev/null 2>&1 || { echo "missing tool $c" >&2; exit 2; }; done
E=$here/$EV; W=$here/scratch-a64efi; rm -rf "$E" "$W"; mkdir -p "$E" "$W/ref"
accel="-cpu max"; [ "$(uname -m)" = aarch64 ] && [ -w /dev/kvm ] && accel="-cpu host -enable-kvm"
{
	echo "date $(date -u +%FT%TZ) machine $(uname -m) accel $accel"
	echo "qemu: $(qemu-system-aarch64 --version | head -n 1)"
	echo "firmware: $(sha256sum "$CODE" | cut -d' ' -f1) $(basename "$CODE")"
	echo "aien-train: $(git -C "$here/aien-train" rev-parse HEAD) status $(git -C "$here/aien-train" status --porcelain | wc -l)"
} > "$E/tools.txt"
{
	OMC=${AOMC:-} TARGET=aarch64 OUT=$W/ba CORE=$CORE sh "$t/build.sh"
	OMC=${EOMC:-} TARGET=a64efi OUT=$W/be CORE=$CORE sh "$t/build.sh"
	OMC=${EOMC:-} TARGET=a64efi OUT=$W/be CORE=$CORE sh "$t/build.sh" --mutant b
} > "$W/build.log" 2>&1 || { cat "$W/build.log" >&2; exit 1; }
sed "s|$here/||g" "$W/build.log" > "$E/build.txt"
sha256sum "$DATA" "$CK" "$t/mathref.txt" "$t/efi-job.txt" | sed "s|$here/||" > "$E/inputs.txt"
cp "$CK" "$W/ref/CK.BIN"; cp "$DATA" "$W/ref/STORIES.TXT"; cp "$t/mathref.txt" "$W/ref/MATHREF.TXT"
CORE=$CORE sh "$t/efi-ref.sh" "$W/ba/ollm" "$t/efi-job.txt" "$W/ref" > "$E/ref.out"
(cd "$W/ref" && sha256sum TR.BIN HE.BIN S.CK) > "$E/ref-files.txt"
jobs=$(tr -d '\r' < "$t/efi-job.txt" | grep -cvE '^(#|[[:blank:]]*$)')
bytes=$(wc -c < "$t/efi-job.txt" | tr -d ' ')

# boot NAME EFI: a fresh 160 MiB FAT disk with the image, the job and its inputs; REBOOT.TXT makes
# the image restart the machine when it is done, which ends QEMU (-no-reboot).
boot() {
	d=$W/$1; mkdir -p "$d" "$E/$1"
	dd if=/dev/zero of="$d/disk.img" bs=1048576 count=160 2> /dev/null
	mformat -i "$d/disk.img" -F -v ALLEN :: && mmd -i "$d/disk.img" ::/EFI ::/EFI/BOOT ::/OLLM
	mcopy -i "$d/disk.img" "$2" ::/EFI/BOOT/BOOTAA64.EFI
	mcopy -i "$d/disk.img" "$t/efi-job.txt" ::/OLLM/JOB.TXT
	mcopy -i "$d/disk.img" "$CK" ::/OLLM/CK.BIN
	mcopy -i "$d/disk.img" "$DATA" ::/OLLM/STORIES.TXT
	mcopy -i "$d/disk.img" "$t/mathref.txt" ::/OLLM/MATHREF.TXT
	printf 'restart when done\n' > "$d/REBOOT.TXT"; mcopy -i "$d/disk.img" "$d/REBOOT.TXT" ::/OLLM/REBOOT.TXT
	t0=$(date +%s)
	# a key on the console after 20 s ends the image's 300 s wait; the job itself is done by then or the
	# key is read when it finishes
	# shellcheck disable=SC2086
	(sleep 20; printf 'k') | timeout -k 5 "$WAIT" taskset -c "$CORE" nice -n 19 qemu-system-aarch64 -M virt $accel -m 3072 -smp 1 \
		-display none -no-reboot -bios "$CODE" -drive if=none,id=d0,format=raw,file="$d/disk.img" \
		-device virtio-blk-device,drive=d0 -net none -serial stdio -monitor none > "$E/$1/serial.log" 2>&1
	echo "qemu exit $? after $(( $(date +%s) - t0 )) s" > "$E/$1/qemu.txt"
	for f in OUT.TXT TR.BIN HE.BIN S.CK; do mcopy -n -i "$d/disk.img" "::/OLLM/$f" "$d/$f" 2> /dev/null; done
	[ ! -f "$d/OUT.TXT" ] || cp "$d/OUT.TXT" "$E/$1/OUT.TXT"
	fsck.vfat -n "$d/disk.img" > "$d/fsck.txt" 2>&1; r=$?
	sed "s|$here/||g" "$d/fsck.txt" > "$E/$1/fsck.txt"; echo "fsck exit $r" >> "$E/$1/fsck.txt"
}
printf 'check\twant\tgot\tstatus\n' > "$E/summary.tsv"
row() { [ "$2" = "$3" ] && s=ok || s=FAIL; printf '%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$s" >> "$E/summary.tsv"; }
boot main "$W/be/ollm-aa64.efi"
boot mut-b "$W/be/ollm-mut-b-aa64.efi"
sh "$t/efi-check.sh" "$E/main/OUT.TXT" "$E/ref.out" "$jobs" "$bytes" > "$E/main/check.txt" 2>&1
row main EQUAL "$(tail -n 1 "$E/main/check.txt")"
for f in TR.BIN HE.BIN S.CK; do
	want=$(grep " $f\$" "$E/ref-files.txt" | cut -d' ' -f1)
	got=$(sha256sum "$W/main/$f" 2> /dev/null | cut -d' ' -f1)
	row "main-$f" "$want" "${got:-missing}"
done
row main-fsck "fsck exit 0" "$(tail -n 1 "$E/main/fsck.txt")"
sh "$t/efi-check.sh" "$E/mut-b/OUT.TXT" "$E/ref.out" "$jobs" "$bytes" > "$E/mut-b/check.txt" 2>&1
[ "$(tail -n 1 "$E/mut-b/check.txt")" = EQUAL ] && got=same || got=differs
row mut-b differs "$got"

# ask: `ask \\OLLM\\CK.BIN 7 60 700`, then the keys: a line with a mistyped character removed by Backspace,
# a second line, and an empty line that ends the conversation. Turn t uses seed 7 + t.
d=$W/ask; mkdir -p "$d" "$E/ask"
dd if=/dev/zero of="$d/disk.img" bs=1048576 count=64 2> /dev/null
mformat -i "$d/disk.img" -F -v ALLEN :: && mmd -i "$d/disk.img" ::/EFI ::/EFI/BOOT ::/OLLM
mcopy -i "$d/disk.img" "$W/be/ollm-aa64.efi" ::/EFI/BOOT/BOOTAA64.EFI
printf 'ask \\OLLM\\CK.BIN 7 60 700\n' > "$d/JOB.TXT"; mcopy -i "$d/disk.img" "$d/JOB.TXT" ::/OLLM/JOB.TXT
mcopy -i "$d/disk.img" "$CK" ::/OLLM/CK.BIN
printf 'restart when done\n' > "$d/REBOOT.TXT"; mcopy -i "$d/disk.img" "$d/REBOOT.TXT" ::/OLLM/REBOOT.TXT
# shellcheck disable=SC2086
(sleep 12; printf 'Once upon a tix\010me\r'; sleep 12; printf 'The dog\r'; sleep 12; printf '\r'; sleep 4; printf 'k') |
	timeout -k 5 "$WAIT" taskset -c "$CORE" nice -n 19 qemu-system-aarch64 -M virt $accel -m 3072 -smp 1 \
		-display none -no-reboot -bios "$CODE" -drive if=none,id=d0,format=raw,file="$d/disk.img" \
		-device virtio-blk-device,drive=d0 -net none -serial stdio -monitor none > "$E/ask/serial.log" 2>&1
mcopy -n -i "$d/disk.img" ::/OLLM/OUT.TXT "$d/OUT.TXT" 2> /dev/null && cp "$d/OUT.TXT" "$E/ask/OUT.TXT"
# want LINE SEED: the typed line and the Linux build's answer, with a line feed added only when the
# answer does not end in one (the image's rule, eio.om oask)
want() {
	printf 'You: %s\n' "$1"
	taskset -c "$CORE" "$W/ba/ollm" sample "$CK" "$2" 60 700 "$1" > "$d/ans"
	cat "$d/ans"
	# no line feed after an empty answer either: the typed line already ended in one (eio.om olc)
	[ ! -s "$d/ans" ] || [ "$(tail -c 1 "$d/ans" | od -An -tu1 | tr -d ' ')" = 10 ] || echo
}
{ want 'Once upon a time' 7; want 'The dog' 8; } > "$E/ask/want.txt"
tr -d '\r' < "$E/ask/OUT.TXT" 2> /dev/null | sed -n '/^You: /,/^J /p' | grep -v '^J ' > "$E/ask/got.txt"
cmp -s "$E/ask/got.txt" "$E/ask/want.txt" && got=equal || got=differs
row ask equal "$got"
cat "$E/summary.tsv"
! grep -q 'FAIL$' "$E/summary.tsv"
