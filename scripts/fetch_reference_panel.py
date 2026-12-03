#!/usr/bin/env python3
"""
Fetch the annotated artifact's reference panel: the fixed NCBI nucleotide
records listed in pipeline/reference_panel.tsv, downloaded with Entrez efetch.

Each record is written to OUTDIR/<accession>.fna. A file is used only if it
holds exactly one record, the record's ID is the listed accession (version
included), and its sequence length matches the panel, so a partial or wrong
download is never used. Existing files that pass the check are reused; files
that fail it are fetched again.

The panel is all or nothing: if any record can't be fetched and checked, the
script exits non-zero and writes no manifest, so the annotated artifact is never
built with only part of its panel.

Usage:
    python3 scripts/fetch_reference_panel.py \\
        --panel pipeline/reference_panel.tsv \\
        --outdir OUTDIR/reference_panel \\
        --manifest OUTDIR/reference_panel.txt

The manifest lists the panel FNAs in panel order, with paths relative to the
manifest's directory (e.g. reference_panel/M24734.1.fna).
"""

import argparse
import os
import re
import sys
import time
from pathlib import Path
from typing import List, Optional, Tuple

from fetch_nucleotide_fallback import NCBI_DELAY, fetch_fasta

PanelEntry = Tuple[str, int, str, str]  # accession, length, group, label

VERSIONED_ACC = re.compile(r"^[A-Za-z_0-9]+\.\d+$")


def load_panel(path: str) -> List[PanelEntry]:
    """Parse reference_panel.tsv. Exits on a malformed line or a repeated accession."""
    entries: List[PanelEntry] = []
    seen = set()
    for n, line in enumerate(Path(path).read_text().splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 3)
        if len(parts) < 4:
            sys.exit(f"{path}:{n}: expected 'accession length group label', got {line!r}")
        acc, length, group, label = parts
        if not VERSIONED_ACC.match(acc):
            sys.exit(f"{path}:{n}: accession {acc!r} must include its version (e.g. X61586.1)")
        if not length.isdigit():
            sys.exit(f"{path}:{n}: length {length!r} is not a whole number")
        if acc in seen:
            sys.exit(f"{path}:{n}: accession {acc} is listed twice")
        seen.add(acc)
        entries.append((acc, int(length), group, label))
    if not entries:
        sys.exit(f"{path}: no panel entries found")
    return entries


def check_fasta(text: str, acc: str, length: int) -> Optional[str]:
    """Return None if text is exactly one record with ID acc and the expected
    sequence length, otherwise a description of what is wrong."""
    lines = [l for l in text.splitlines() if l.strip()]
    headers = [l for l in lines if l.startswith(">")]
    if len(headers) != 1 or not lines[0].startswith(">"):
        return f"expected 1 FASTA record, found {len(headers)}"
    rec_id = lines[0][1:].split(None, 1)[0] if len(lines[0]) > 1 else ""
    if rec_id != acc:
        return f"record ID is {rec_id!r}, expected {acc!r}"
    seq_len = sum(len(l.strip()) for l in lines[1:])
    if seq_len != length:
        return f"sequence length is {seq_len} bp, expected {length} bp"
    return None


def fetch_checked(acc: str, length: int, attempts: int = 3) -> Tuple[Optional[str], str]:
    """Fetch acc, retrying on errors and failed checks.
    Returns (fasta_text or None, last error)."""
    error = ""
    for attempt in range(1, attempts + 1):
        try:
            time.sleep(NCBI_DELAY)
            text = fetch_fasta(acc)
            error = check_fasta(text, acc, length) or ""
            if not error:
                return text, ""
        except Exception as e:  # HTTP errors, timeouts, non-FASTA responses
            error = str(e)
        if attempt < attempts:
            wait = 5 * 2 ** attempt
            print(f"  {acc}: attempt {attempt} failed ({error}); retrying in {wait}s",
                  file=sys.stderr)
            time.sleep(wait)
    return None, error


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--panel", required=True, metavar="FILE",
                        help="reference_panel.tsv")
    parser.add_argument("--outdir", required=True, metavar="DIR",
                        help="Directory for <accession>.fna files")
    parser.add_argument("--manifest", required=True, metavar="FILE",
                        help="Output list of panel FNAs, written only if every record passes")
    args = parser.parse_args()

    panel = load_panel(args.panel)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    manifest = Path(args.manifest)
    if manifest.exists():
        manifest.unlink()

    print(f"Reference panel: {len(panel)} record(s) → {outdir}", file=sys.stderr)
    failed: List[str] = []
    paths: List[Path] = []
    for acc, length, group, label in panel:
        out = outdir / f"{acc}.fna"
        paths.append(out)
        if out.exists():
            problem = check_fasta(out.read_text(), acc, length)
            if problem is None:
                print(f"  {acc}\t{length}\t{group}\t{label}\treused", file=sys.stderr)
                continue
            print(f"  {acc}: existing file rejected ({problem}); fetching again",
                  file=sys.stderr)
        text, error = fetch_checked(acc, length)
        if text is None:
            print(f"  {acc}\t{length}\t{group}\t{label}\tFAILED: {error}", file=sys.stderr)
            failed.append(acc)
            continue
        # Write blank-line-free FASTA via a temp file, so an interrupted write
        # never leaves a file that a later run could mistake for a good one.
        part = outdir / f"{acc}.fna.part"
        part.write_text("\n".join(l for l in text.splitlines() if l.strip()) + "\n")
        os.replace(str(part), str(out))
        print(f"  {acc}\t{length}\t{group}\t{label}\tfetched", file=sys.stderr)

    if failed:
        sys.exit(f"ERROR: {len(failed)} panel record(s) could not be fetched and checked: "
                 f"{', '.join(failed)}. No manifest written.")

    base = manifest.resolve().parent
    tmp = manifest.with_name(manifest.name + ".part")
    tmp.write_text("".join(os.path.relpath(str(p.resolve()), str(base)) + "\n" for p in paths))
    os.replace(str(tmp), str(manifest))
    print(f"All {len(panel)} panel record(s) present → {manifest}", file=sys.stderr)


if __name__ == "__main__":
    main()
