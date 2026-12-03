#!/bin/bash
# Step 5b: reference panel (annotated artifact only)
#
# Fetches the fixed records in pipeline/reference_panel.tsv into
# $OUTDIR/reference_panel/ and lists them in $OUTDIR/reference_panel.txt.
# Step 6 appends exactly those files after the genome and fallback FNAs.
#
# With --no-supplemental (the base artifact) the list is written empty, so base
# contains only PIR-selected proteomes.
#
# The panel is all or nothing: if any record can't be fetched with the expected
# accession and length, this step fails and step 6 does not run.

source "$(dirname "$0")/config.sh"

logstepstart "Starting Step 5b: Reference panel"

PANEL_FILE="$(cd "$(dirname "$0")" && pwd)/reference_panel.tsv"
PANEL_PY="$(cd "$(dirname "$(dirname "$0")")" && pwd)/scripts/fetch_reference_panel.py"
LIST="$OUTDIR/reference_panel.txt"

cd "$OUTDIR" || exit 1
rm -f "$LIST"

if [[ "${NO_SUPPLEMENTAL:-false}" == "true" ]]; then
  : > "$LIST"
  logstepend "Step 5b skipped (NO_SUPPLEMENTAL=true; base artifact gets no reference panel)"
  exit 0
fi

if [[ ! -f "$PANEL_FILE" ]]; then
  log "ERROR: $PANEL_FILE not found."
  exit 1
fi

if ! python3 "$PANEL_PY" --panel "$PANEL_FILE" --outdir "$OUTDIR/reference_panel" --manifest "$LIST"; then
  log "ERROR: reference panel incomplete; see the messages above."
  exit 1
fi

logstepend "Step 5b completed: $(wc -l < "$LIST") panel record(s) in $LIST"
