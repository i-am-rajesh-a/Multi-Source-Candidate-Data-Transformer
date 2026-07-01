#!/usr/bin/env python3
"""
CLI entrypoint for the Multi-Source Candidate Data Transformer.

Usage:
    python src/cli.py --inputs sample_inputs/recruiter.csv sample_inputs/ats.json \
        sample_inputs/resume_rajesh.pdf sample_inputs/notes.txt \
        [--config config/example_config.json] [--out output/result.json]

If --config is omitted, the full default canonical schema is emitted for
every detected candidate.
"""
import argparse
import json
import sys

from pipeline import run_pipeline


def main():
    parser = argparse.ArgumentParser(description="Multi-Source Candidate Data Transformer")
    parser.add_argument("--inputs", nargs="+", required=True, help="Input source files")
    parser.add_argument("--config", help="Path to runtime projection config JSON")
    parser.add_argument("--out", default="output/result.json", help="Output JSON path")
    args = parser.parse_args()

    config = {}
    if args.config:
        with open(args.config) as f:
            config = json.load(f)

    result = run_pipeline(args.inputs, config)

    with open(args.out, "w") as f:
        json.dump(result["profiles"], f, indent=2)

    print(f"Wrote {len(result['profiles'])} candidate profile(s) to {args.out}")
    if result["warnings"]:
        print("\nWarnings:", file=sys.stderr)
        for w in result["warnings"]:
            print(f"  - {w}", file=sys.stderr)

    print(json.dumps(result["profiles"], indent=2))


if __name__ == "__main__":
    main()
