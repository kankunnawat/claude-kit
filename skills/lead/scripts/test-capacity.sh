#!/usr/bin/env bash
# Self-check for capacity.sh against recorded readings. Reads nothing live.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
fails=0
# Every case reads a night-mode file under a temp dir, never the live one.
NIGHT_DIR="$(mktemp -d)"
trap 'rm -r "$NIGHT_DIR" 2>/dev/null' EXIT
export VERIFY_LANE_NIGHT="$NIGHT_DIR/until"
# t <name> <expected slots> <"cores load swap% mem_free% free_gib"> [flags...]
t() {
  local name="$1" want="$2" readings="$3"; shift 3
  local out got
  out=$(CAPACITY_READINGS="$readings" "$HERE/capacity.sh" "$@" 2>&1)
  got=$(printf '%s' "$out" | sed -n 's/^slots=\([0-9]*\) .*/\1/p')
  if [ "$got" = "$want" ]; then echo "  ok   $name"; else echo "  FAIL $name: want $want, got: $out"; fails=$((fails+1)); fi
}

t "idle machine fills to the cap"        4 "10 1.5 10 60 60"
t "half loaded leaves room for two"      2 "10 5.0 10 60 60"
t "2026-11-18 reading: load past cores"  0 "10 20.33 77 56 60"
t "low disk stops every start"           0 "10 1.5 10 60 15"
t "full swap stops every start"          0 "10 1.5 75 60 60"
t "low memory stops every start"         0 "10 1.5 10 19 60"
t "quiet hours allow one"                1 "10 1.5 10 60 60" --quiet-hours
t "a machine's own cap is honoured"      2 "10 1.5 10 60 60" --max 2
t "a bigger machine gets more room"      4 "16 5.0 10 60 60"
t "an area's load ceiling stops starts"  0 "10 6.2 10 60 60" --max-load 6
t "under the ceiling the budget rules"   2 "10 5.0 10 60 60" --max-load 6

if CAPACITY_READINGS="10 abc 10 60 60" "$HERE/capacity.sh" > /dev/null 2>&1; then
  echo "  FAIL an unreadable load must exit non-zero"; fails=$((fails+1))
else
  echo "  ok   an unreadable load exits non-zero"
fi

# A machine with no swap at all reports "total = 0.00M"; the live read must
# give 0%, not divide by zero. Every tool the live read calls is faked here.
FAKE="$NIGHT_DIR/bin"; mkdir -p "$FAKE"
cat > "$FAKE/sysctl" << 'SH'
#!/bin/sh
case "$2" in
  hw.ncpu) echo 10 ;;
  vm.loadavg) echo "{ 1.50 1.50 1.50 }" ;;
  vm.swapusage) echo "total = 0.00M  used = 0.00M  free = 0.00M  (encrypted)" ;;
esac
SH
printf '#!/bin/sh\necho "System-wide memory free percentage: 60%%"\n' > "$FAKE/memory_pressure"
printf '#!/bin/sh\necho "Filesystem 1G-blocks Used Available"; echo "/dev/disk 460 400 60"\n' > "$FAKE/df"
printf '#!/bin/sh\nexit 0\n' > "$FAKE/verify-lane"
chmod +x "$FAKE"/*
out=$(PATH="$FAKE:$PATH" "$HERE/capacity.sh" 2>&1)
case "$out" in
  "slots=4 "*" swap=0% "*) echo "  ok   a machine with no swap reads 0%" ;;
  *) echo "  FAIL a machine with no swap: want slots=4 and swap=0%, got: $out"; fails=$((fails+1)) ;;
esac

# m <name> <expected slots> <t3_environment_read JSON> [flags...]
# Readings from Kan's MacBook Pro, 2026-12-14, through t3_environment_read.
m() {
  local name="$1" want="$2" json="$3"; shift 3
  local out got
  printf '%s' "$json" > "$NIGHT_DIR/machine.json"
  out=$("$HERE/capacity.sh" --machine-json "$NIGHT_DIR/machine.json" "$@" 2>&1)
  got=$(printf '%s' "$out" | sed -n 's/^slots=\([0-9]*\) .*/\1/p')
  if [ "$got" = "$want" ]; then echo "  ok   $name"; else echo "  FAIL $name: want $want, got: $out"; fails=$((fails+1)); fi
}
mbp_calm='{"environmentId":"b9","machine":{"pressure":{"memory":"none","cpu":"none","io":"none","disk":"none"},"cpuCount":8,"cpuUsedPercent":25,"memoryAvailableGb":6.3,"memoryTotalGb":17.2,"diskFreeGb":102.5}}'
mbp_busy='{"pressure":{"memory":"elevated","cpu":"severe","io":"none","disk":"none"},"cpuCount":8,"cpuUsedPercent":100,"memoryAvailableGb":4.1,"memoryTotalGb":17.2,"diskFreeGb":101.9}'
mbp_severe='{"pressure":{"memory":"none","cpu":"severe"},"cpuCount":8,"cpuUsedPercent":10,"memoryAvailableGb":8,"memoryTotalGb":17.2,"diskFreeGb":100}'
mbp_mem='{"pressure":{"memory":"elevated","cpu":"none"},"cpuCount":8,"cpuUsedPercent":10,"memoryAvailableGb":8,"memoryTotalGb":17.2,"diskFreeGb":100}'
mbp_low='{"pressure":{"memory":"none","cpu":"none"},"cpuCount":8,"cpuUsedPercent":10,"memoryAvailableGb":2,"memoryTotalGb":17.2,"diskFreeGb":100}'
m "remote calm reading, capped at 2"     2 "$mbp_calm" --max 2
m "remote calm reading, own budget"      3 "$mbp_calm"
m "remote busy reading stops every start" 0 "$mbp_busy" --max 2
m "remote severe CPU stops every start"  0 "$mbp_severe"
printf '%s' "$mbp_severe" > "$NIGHT_DIR/machine.json"
case "$("$HERE/capacity.sh" --machine-json "$NIGHT_DIR/machine.json" 2>&1)" in
  *'reason="cpu pressure severe"') echo "  ok   remote severe CPU names its reason" ;;
  *) echo "  FAIL remote severe CPU must give reason \"cpu pressure severe\""; fails=$((fails+1)) ;;
esac
m "remote memory elevated stops starts"  0 "$mbp_mem"
m "remote low memory stops every start"  0 "$mbp_low"
printf '%s' "$mbp_calm" > "$NIGHT_DIR/machine.json"
case "$("$HERE/capacity.sh" --machine-json "$NIGHT_DIR/machine.json" 2>&1)" in
  *" swap=n/a "*" free=95GiB verify_lane_busy=n/a "*) echo "  ok   a remote reading shows GiB, and swap and verify-lane as n/a" ;;
  *) echo "  FAIL a remote reading must show free=95GiB (102.5 GB), swap=n/a and verify_lane_busy=n/a"; fails=$((fails+1)) ;;
esac
# r <name> <text the error must hold> <JSON, or "stale" for an old calm file>
r() {
  local name="$1" text="$2" json="$3" out
  if [ "$json" = stale ]; then
    printf '%s' "$mbp_calm" > "$NIGHT_DIR/machine.json"
    touch -t 202001010000 "$NIGHT_DIR/machine.json"
  else
    printf '%s' "$json" > "$NIGHT_DIR/machine.json"
  fi
  if out=$("$HERE/capacity.sh" --machine-json "$NIGHT_DIR/machine.json" 2>&1); then
    echo "  FAIL $name: want an error, got: $out"; fails=$((fails+1))
  else
    case "$out" in *"$text"*) echo "  ok   $name" ;; *) echo "  FAIL $name: want \"$text\", got: $out"; fails=$((fails+1)) ;; esac
  fi
}
r "remote reading with missing fields is refused" "missing cpuCount" '{"machine":{"cpuCount":8}}'
r "remote reading without pressure is refused"    "pressure.memory"  '{"cpuCount":8,"cpuUsedPercent":10,"memoryAvailableGb":8,"memoryTotalGb":17.2,"diskFreeGb":100}'
r "remote unknown pressure word is refused"       "pressure.memory"  '{"pressure":{"memory":"critical","cpu":"none"},"cpuCount":8,"cpuUsedPercent":10,"memoryAvailableGb":8,"memoryTotalGb":17.2,"diskFreeGb":100}'
r "remote reading older than 10 minutes is refused" "older than 10 minutes" stale

# n <name> <expected night_mode> <file content, or "missing">
n() {
  local name="$1" want="$2" content="$3" out got
  rm -f "$VERIFY_LANE_NIGHT"
  [ "$content" = missing ] || printf '%s\n' "$content" > "$VERIFY_LANE_NIGHT"
  out=$(CAPACITY_READINGS="10 1.5 10 60 60" "$HERE/capacity.sh" 2>&1)
  got=$(printf '%s' "$out" | sed -n 's/.* night_mode=\([a-z]*\) .*/\1/p')
  if [ "$got" = "$want" ] && [ "${out%% *}" = "slots=4" ]; then echo "  ok   $name"; else echo "  FAIL $name: want night_mode=$want and slots=4, got: $out"; fails=$((fails+1)); fi
}
now=$(date +%s)
n "no night-mode file is off"            off missing
n "an end time ahead is on, same slots"  on  "$((now + 3600))"
n "an end time passed is off"            off "$((now - 60))"
n "an unreadable file is off"            off "soon"

if [ "$fails" -eq 0 ]; then echo "all checks passed"; else echo "$fails failed"; exit 1; fi
