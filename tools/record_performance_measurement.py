#!/usr/bin/env python3
"""Append a sanitized, structured performance measurement to the project's evidence ledger.

usage: record_performance_measurement.py <record.txt>       # required measurement template
       record_performance_measurement.py --selftest
       record_performance_measurement.py --check

This records facts. It never turns an E0-E2 build into an E3/E4 performance conclusion.
"""
import datetime
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
LEDGER = ROOT / "docs/PERFORMANCE-EVIDENCE.md"
REQUIRED = (
    "branch_head", "candidate_hash", "installed_build",
    "gpu_vram_bar1", "macos_build", "display_topology",
    "workload", "controls", "latency", "stability",
    "power_clocks", "pool_peak", "failures", "result",
)
SECRET = re.compile(r"(?i)(password|passwd|token|secret|api[_-]?key)\s*[:=]\s*\S+")


def parse(text):
    out = {}
    for line in text.splitlines():
        if ":" in line and not line.lstrip().startswith("#"):
            key, value = line.split(":", 1)
            out[re.sub(r"[^a-z0-9]+", "_", key.strip().lower()).strip("_")] = value.strip()
    return out


def validate(text):
    record = parse(text)
    missing = [k for k in REQUIRED if not record.get(k)]
    if missing:
        raise ValueError("missing record fields: " + ", ".join(missing))
    if SECRET.search(text):
        raise ValueError("record contains a secret-shaped field; remove it")
    result = record["result"].upper()
    if not re.search(r"\bE[0-4]\b", result):
        raise ValueError("result must name an evidence level E0-E4")
    return record


def selftest():
    body = "\n".join(f"{k}: baseline" for k in REQUIRED[:-1]) + "\nresult: E1 only\n"
    validate(body)
    try:
        validate(body.replace("gpu_vram_bar1: baseline\n", ""))
    except ValueError:
        pass
    else:
        raise AssertionError("a missing required field was accepted")
    try:
        validate(body + "token=not-a-token\n")
    except ValueError:
        pass
    else:
        raise AssertionError("a secret-shaped field was accepted")
    print("PASS: performance ledger requires measurements and refuses secret-shaped fields")


def main(argv):
    if argv == ["--selftest"]:
        selftest()
        return 0
    if argv == ["--check"]:
        if not LEDGER.exists():
            print("STOP: no performance evidence ledger"); return 1
        entries = LEDGER.read_text().split("\n## ")
        for entry in entries[1:]:
            validate("## " + entry.split("\n", 1)[-1])
        print(f"PASS: {len(entries) - 1} sanitized performance record(s)")
        return 0
    if len(argv) != 1:
        print(__doc__); return 2
    try:
        record = pathlib.Path(argv[0]).read_text()
        validate(record)
    except (OSError, ValueError) as error:
        print("STOP: " + str(error)); return 2
    if not LEDGER.exists():
        LEDGER.write_text("# Performance evidence\n\nMeasurements use the fields in `docs/PERFORMANCE-BRANCH.md`.\n")
    stamp = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()
    with LEDGER.open("a") as out:
        out.write(f"\n## {stamp}\n\n{record.rstrip()}\n")
    print(f"recorded in {LEDGER}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
