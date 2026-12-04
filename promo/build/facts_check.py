#!/usr/bin/env python3
"""Check that every claim in script.json (narration, captions, cards, chips, links) has a fact in facts.json.

With --write, rebuild facts.json's "hook_line" and "script_claim_map" from script.json, so the map cannot drift.
Also checks that each repo source written as path:line in facts.json still exists, with at least that many lines.
Exit 1 if a claim has no fact, a fact ID is unknown, or a source does not resolve.
"""
import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
REPO = ROOT.parent
SCRIPT = json.loads((ROOT / "script.json").read_text(encoding="utf-8"))
FACTS_PATH = ROOT / "facts.json"
SRC = re.compile(r"([\w./-]+\.(?:tsx|md|json|ts|py|yaml|yml|toml|xml|plist|mjs|js))(?::(\d+))?")


def claims() -> list[dict]:
    out = [{"where": "core message", "text": SCRIPT["core_message"], "facts": ["F02"]},
           {"where": "hook (voice and hook headline)", "text": SCRIPT["hook"], "facts": ["F01"]}]
    for b in SCRIPT["beats"]:
        bid = b["id"]
        if bid == "b3_live":
            for f in b["flows"]:
                out.append({"where": f"live flow {f['id']} headline", "text": f["title"], "facts": f["facts"]})
                out.append({"where": f"live flow {f['id']} narration and caption", "text": f["caption"], "facts": f["facts"]})
            continue
        out.append({"where": f"{bid} headline", "text": b["headline"], "facts": b.get("facts", [])})
        out.append({"where": f"{bid} narration and caption", "text": b["caption"], "facts": b.get("facts", [])})
        for c in b.get("cards", []):
            out.append({"where": f"{bid} card {c['title']}", "text": c["line"], "facts": c["facts"]})
        for chip in b.get("chips", []):
            out.append({"where": f"{bid} chip", "text": chip, "facts": b.get("facts", [])})
        if bid == "b6_cta":
            out.append({"where": "end card code link", "text": "github.com/Neelesh-FS-Dev/which-bin", "facts": ["F16"]})
            out.append({"where": "end card app link", "text": "[app link: not set, blocked by B1]", "facts": ["F12"]})
    return out


def check_sources(facts: dict) -> list[str]:
    problems = []
    for f in facts["facts"]:
        for s in f["sources"]:
            if s.startswith("command:"):
                continue  # shell output, not a file
            for m in SRC.finditer(s):
                path, line = m.group(1), m.group(2)
                candidates = [REPO / path, ROOT / path]
                hit = next((p for p in candidates if p.exists()), None)
                if hit is None:
                    problems.append(f"{f['id']}: source file not found: {path}")
                    continue
                if line:
                    n = sum(1 for _ in hit.open("rb"))
                    if int(line) > n:
                        problems.append(f"{f['id']}: {path}:{line} is past the end of the file ({n} lines)")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="rebuild hook_line and script_claim_map in facts.json")
    args = ap.parse_args()
    facts = json.loads(FACTS_PATH.read_text(encoding="utf-8"))
    ids = {f["id"] for f in facts["facts"]}
    problems = []
    items = claims()
    for c in items:
        if not c["facts"]:
            problems.append(f"no fact for: {c['where']}: {c['text']!r}")
        for fid in c["facts"]:
            if fid not in ids:
                problems.append(f"unknown fact {fid} for {c['where']}")
    problems += check_sources(facts)

    if args.write:
        facts["hook_line"] = {
            "english": SCRIPT["hook"],
            "basis": ["F01 (answer depends on where the user lives)", "README.md:3"],
        }
        facts["script_claim_map"] = [
            {"where": c["where"], "text": c["text"], "facts": c["facts"]} for c in items
        ]
        FACTS_PATH.write_text(json.dumps(facts, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"facts.json updated: {len(items)} claims mapped")

    print(f"claims checked: {len(items)}, facts: {len(ids)}")
    if problems:
        print("PROBLEMS:")
        for p in problems:
            print("  -", p)
        return 1
    print("facts check OK: every claim has a fact, every fact ID exists, every path:line source resolves")
    return 0


if __name__ == "__main__":
    sys.exit(main())
