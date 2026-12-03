#!/bin/bash
# Report which reference panel records are in an artifact's slimNT.fa.
#
# Usage: scripts/check_reference_panel.sh ARTIFACT_DIR [ARTIFACT_DIR ...]
#
# Prints one row per record in pipeline/reference_panel.tsv, with a column per
# artifact: "yes" if a record with that exact ID (version included) is in the
# artifact's slimNT.fa. For annotated every row should be "yes". For base, a
# "yes" means the PIR-selected genomes already contain that record.
# Reads every header of each slimNT.fa once, so expect a few minutes per artifact.

set -euo pipefail

if (( $# == 0 )); then
  sed -n '2,/^$/s/^# \{0,1\}//p' "$0"
  exit 1
fi

PANEL="$(cd "$(dirname "$0")/.." && pwd)/pipeline/reference_panel.tsv"
TMPD="$(mktemp -d)"
trap 'rm -rf "$TMPD"' EXIT

awk '!/^[[:space:]]*#/ && NF { print $1 }' "$PANEL" | LC_ALL=C sort -u > "$TMPD/panel"

header="accession"
cols=()
i=0
for dir in "$@"; do
  fa="$dir/slimNT.fa"
  [[ -f "$fa" ]] || { echo "ERROR: $fa not found" >&2; exit 1; }
  i=$((i + 1))
  echo "Scanning $fa ..." >&2
  LC_ALL=C grep '^>' "$fa" | LC_ALL=C cut -d' ' -f1 | LC_ALL=C cut -c2- \
    | LC_ALL=C grep -Fx -f "$TMPD/panel" | LC_ALL=C sort -u > "$TMPD/found$i" || true
  header="$header\t$(basename "$(realpath "$dir")")"
  cols+=("$TMPD/found$i")
done

printf '%b\tgroup\tlabel\n' "$header"
awk -v n="$i" -v T="$TMPD" '
  BEGIN {
    for (k = 1; k <= n; k++) {
      f = T "/found" k
      while ((getline id < f) > 0) have[k, id] = 1
      close(f)
    }
  }
  /^[[:space:]]*#/ || NF == 0 { next }
  {
    row = $1
    for (k = 1; k <= n; k++) row = row "\t" (((k, $1) in have) ? "yes" : "NO")
    label = $4; for (j = 5; j <= NF; j++) label = label " " $j
    print row "\t" $3 "\t" label
  }' "$PANEL"
