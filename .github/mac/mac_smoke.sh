#!/bin/bash
# MAC1: opens a finished Mac version on a REAL Mac, reads what it says, closes it. For testers, not for players.
#   bash mac_smoke.sh <zip or Vowkeepers.app> [--full] [--refuse] [--seconds 45] [--headless]
#     --full      the owner's full copy: expects tier=full (default: the trial, tier=trial)
#     --refuse    the full Steam edition without Steam: it must NOT open its menu. Close Steam first.
#     --headless  no window (build servers without a screen): proves the start, not the picture. The game ends by itself after a number of frames
# Real saves are not touched: the game gets an empty home folder in a temporary place. Nothing is sent anywhere.
# It never switches off a Mac security check. If macOS blocks the app, use System Settings > Privacy & Security > Open Anyway, then run it again.
# A finished game writes its log only when it closes. So this waits a fixed time, asks the game to close, then reads.
# With --headless the engine does not listen to "please close" (INT), so there it gets --quit-after instead.
# Works with the bash 3.2 of macOS. Exit code 0 = good.
set -u
SRC=""; WANT=trial; REFUSE=0; SECS=45; HEAD=0
while [ $# -gt 0 ]; do case "$1" in
  --full) WANT=full;; --refuse) REFUSE=1;; --headless) HEAD=1;;
  --seconds) shift; SECS="${1:-45}";;
  -*) sed -n '2,12p' "$0"; exit 2;; *) SRC="$1";; esac; shift; done
[ "$(uname -s)" = Darwin ] || { echo "This test needs a real Mac."; exit 2; }
[ -n "$SRC" ] && [ -e "$SRC" ] || { sed -n '2,12p' "$0"; exit 2; }
case "$SECS" in ''|*[!0-9]*) echo "--seconds needs a number"; exit 2;; esac
if [ $REFUSE = 1 ] && pgrep -x steam_osx >/dev/null; then echo "Close Steam first, then run this again."; exit 2; fi
T="$(mktemp -d "${TMPDIR:-/tmp}/vkmac.XXXXXX")" || exit 2
PID=""
trap '[ -n "$PID" ] && kill -9 "$PID" 2>/dev/null' EXIT      # only the game this script started
case "$SRC" in
  *.zip) ditto -x -k "$SRC" "$T/app" || { echo "FAIL: the zip does not open"; exit 1; }; APP="$T/app/Vowkeepers.app";;
  *) APP="${SRC%/}";; esac
BIN="$APP/Contents/MacOS/Vowkeepers"; LOG="$T/game.log"; BAD=0
no(){ echo "FAIL: $*"; BAD=1; }
[ -x "$BIN" ] || { echo "FAIL: $BIN is missing or is not marked as a program"; exit 1; }

echo "Mac:        macOS $(sw_vers -productVersion), $(sysctl -n machdep.cpu.brand_string 2>/dev/null)"
echo "Version:    $(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$APP/Contents/Info.plist") ($(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$APP/Contents/Info.plist"))"
echo "Processors: $(lipo -archs "$BIN" 2>/dev/null)"
if codesign --verify --deep --strict "$APP" 2>"$T/sign.txt"; then echo "Signature:  whole ($(codesign -dvv "$APP" 2>&1 | grep -m1 -E '^Authority=|^Signature=adhoc'))"; else no "the signature is broken: $(head -1 "$T/sign.txt")"; fi
echo "Gatekeeper: $(spctl -a -vv -t exec "$APP" 2>&1 | head -2 | sed "s#^$APP: ##" | paste -sd ' ' -)   (rejected is normal until Apple has checked the app)"

mkdir -p "$T/home/Library/Application Support"
echo "Running for $SECS seconds. Please do not touch the game."
if [ $HEAD = 1 ]; then HOME="$T/home" "$BIN" --headless --print-fps --quit-after $((SECS*60)) > "$LOG" 2>&1 &
else HOME="$T/home" "$BIN" --print-fps > "$LOG" 2>&1 & fi
PID=$!
MAX=$SECS; [ $HEAD = 1 ] && MAX=$((SECS*4))      # headless: a slow Mac needs more time for the same frames
i=0; while [ $i -lt "$MAX" ] && kill -0 "$PID" 2>/dev/null; do sleep 1; i=$((i+1)); done
EARLY=0
if kill -0 "$PID" 2>/dev/null; then kill -INT "$PID"; else EARLY=1; fi      # INT = "please close", the game ends its normal way
i=0; while [ $i -lt 20 ] && kill -0 "$PID" 2>/dev/null; do sleep 1; i=$((i+1)); done
if kill -0 "$PID" 2>/dev/null; then no "the game did not close in 20 seconds"; kill -9 "$PID"; fi
wait "$PID" 2>/dev/null; RC=$?; PID=""
# colour codes off, or an error line would not start with "ERROR" and would be missed
LC_ALL=C sed $'s/\033\[[0-9;]*m//g' "$LOG" > "$LOG.plain" && mv "$LOG.plain" "$LOG"
[ $RC -gt 128 ] && no "the game crashed or was stopped by macOS (code $RC)"

BOOT="$(grep -m1 'VK_BOOT main_menu_ready' "$LOG" | tr -d '\r')"
echo "Start line: ${BOOT:-none}"
echo "Renderer:   $(grep -m1 'Using Device' "$LOG")"
grep -oE '\([0-9.]+ mspf\)' "$LOG" | tr -d '(' | awk '{print $1}' | sort -n > "$T/ms.txt"
N=$(wc -l < "$T/ms.txt" | tr -d ' ')
[ "$N" -gt 0 ] && echo "Frame time: middle $(sed -n "$(( (N+1)/2 ))p" "$T/ms.txt") ms, worst second $(tail -1 "$T/ms.txt") ms ($N seconds, in the menu)"
if [ $REFUSE = 1 ]; then
  [ -z "$BOOT" ] || no "the full Steam game opened its menu without Steam"
  grep -qE 'VK_BOOT steam_gate state=(broken_install|need_steam|not_owned|relaunching)' "$LOG" || no "no refusal from the Steam gate"
else
  if [ $HEAD = 1 ]; then [ $RC = 0 ] || no "the game ended with code $RC"; else [ $EARLY = 0 ] || no "the game closed by itself"; fi
  [ "$N" -gt 0 ] || no "the game did not run for even one second after its start"
  [ -n "$BOOT" ] || no "the main menu did not open"
  case "$BOOT" in *" tier=$WANT "*) ;; *) no "expected tier=$WANT";; esac
fi
E1="$(grep -cE '^(SCRIPT ERROR|ERROR|USER ERROR)' "$LOG")"; echo "Errors:     $E1"
[ "$E1" = 0 ] || { no "errors in the log:"; grep -E '^(SCRIPT ERROR|ERROR|USER ERROR)' "$LOG" | sort | uniq -c | head -15; }
echo "Log:        $LOG"
[ $BAD = 0 ] && echo "MAC SMOKE OK" || echo "MAC SMOKE FAILED"
exit $BAD
