#!/bin/sh
# Generate Loopy game IDs with the real Loopy generator from Simon Tatham's Puzzles.
#
#   1. download and unpack https://www.chiark.greenend.org.uk/~sgtatham/puzzles/puzzles.tar.gz
#   2. sh tools/loopygen/run.sh /path/to/puzzles-YYYYMMDD.xxxxxxx > ids.txt   (Linux / WSL)
#   3. python -m tools.dataset import-loopy ids.txt
#
# Our puzzles/loopy_ids.txt was made with puzzles-20261129.8291b01.
set -e
SRC="${1:?usage: run.sh PUZZLES_SOURCE_DIR}"
HERE="$(cd "$(dirname "$0")" && pwd)"
BIN="${TMPDIR:-/tmp}/loopygen"
(cd "$SRC" && gcc -O2 -w -I. -o "$BIN" "$HERE/loopygen.c" loopy.c nullfe.c grid.c loopgen.c \
    penrose.c penrose-legacy.c hat.c spectre.c dsf.c random.c malloc.c misc.c tree234.c \
    sort.c combi.c findloop.c tdq.c divvy.c -lm)
for size in 5 7 10; do
  for diff in e h; do
    "$BIN" "${size}x${size}t0d${diff}" 10 "slitherlink-${size}-${diff}"
  done
done
