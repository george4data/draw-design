#!/usr/bin/env python3
"""Compare the upstream diagram-design checkout with our type registry.

Reports, for the upstream checkout in `reference/diagram-design` (see scripts/fetch-references.sh):

* **new**: upstream has `references/type-<slug>.md` but `data/types.d/<slug>.json` does not exist;
* **planned**: both exist, ours is not shipped yet;
* **changed**: upstream's reference or screenshot changed since we last synced (`data/upstream.lock.json`);
* **ours only**: types we have that upstream does not (informational).

Usage:
    scripts/check-upstream.py                 # report; exit 1 if anything is new or changed
    scripts/check-upstream.py --fetch         # git pull the reference checkout first
    scripts/check-upstream.py --upstream DIR  # use another checkout
    scripts/check-upstream.py --lock          # record current upstream hashes for shipped types
    scripts/check-upstream.py --json          # machine-readable report
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TYPES = ROOT / "skills" / "draw-design" / "data" / "types.d"
LOCK = ROOT / "skills" / "draw-design" / "data" / "upstream.lock.json"
DEFAULT_UPSTREAM = ROOT / "reference" / "diagram-design"
REFS = Path("skills/diagram-design/references")
SHOTS = Path("docs/screenshots")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""


def upstream_types(up: Path) -> dict[str, dict[str, str]]:
    """slug → {reference sha, screenshot sha} for every upstream `type-<slug>.md`."""
    out: dict[str, dict[str, str]] = {}
    for ref in sorted((up / REFS).glob("type-*.md")):
        slug = ref.stem.removeprefix("type-")
        out[slug] = {"reference": sha(ref), "screenshot": sha(up / SHOTS / f"{slug}.png")}
    return out


def our_types() -> dict[str, str]:
    """slug → status."""
    return {
        p.stem: str(json.loads(p.read_text(encoding="utf-8")).get("status", "planned"))
        for p in sorted(TYPES.glob("*.json"))
    }


def upstream_commit(up: Path) -> str:
    try:
        return subprocess.run(
            ["git", "-C", str(up), "rev-parse", "--short", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def report(up: Path) -> dict[str, object]:
    theirs = upstream_types(up)
    ours = our_types()
    lock: dict[str, dict[str, str]] = (
        json.loads(LOCK.read_text(encoding="utf-8")).get("types", {}) if LOCK.is_file() else {}
    )
    changed = []
    for slug, h in theirs.items():
        old = lock.get(slug)
        if old and ours.get(slug) == "shipped":
            what = [k for k in ("reference", "screenshot") if old.get(k) and old.get(k) != h[k]]
            if what:
                changed.append({"slug": slug, "changed": what})
    variants = sorted(
        p.stem for p in (up / SHOTS).glob("*.png") if p.stem not in theirs and p.stem not in ours
    )
    return {
        "upstream": str(up),
        "commit": upstream_commit(up),
        "new": sorted(s for s in theirs if s not in ours),
        "planned": sorted(s for s in theirs if ours.get(s) == "planned"),
        "changed": changed,
        "unlocked": sorted(s for s in theirs if ours.get(s) == "shipped" and s not in lock),
        "ours_only": sorted(s for s in ours if s not in theirs),
        "screenshots_without_type": variants,
        "counts": {
            "upstream": len(theirs),
            "ours": len(ours),
            "shipped": sum(1 for s in ours.values() if s == "shipped"),
        },
    }


def write_lock(up: Path) -> int:
    theirs = upstream_types(up)
    shipped = {s for s, st in our_types().items() if st == "shipped"}
    data = {
        "comment": "Upstream hashes at the last sync, written by scripts/check-upstream.py --lock.",
        "commit": upstream_commit(up),
        "types": {s: h for s, h in sorted(theirs.items()) if s in shipped},
    }
    LOCK.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {LOCK.relative_to(ROOT)} ({len(data['types'])} types at {data['commit']})")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--upstream", type=Path, default=DEFAULT_UPSTREAM)
    ap.add_argument("--fetch", action="store_true", help="git pull the upstream checkout first")
    ap.add_argument("--lock", action="store_true", help="record upstream hashes for shipped types")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    up: Path = args.upstream
    if args.fetch:
        if args.upstream == DEFAULT_UPSTREAM:
            subprocess.run([str(ROOT / "scripts" / "fetch-references.sh")], check=True)
        else:
            subprocess.run(["git", "-C", str(up), "pull", "--ff-only"], check=True)
    if not (up / REFS).is_dir():
        print(f"no upstream checkout at {up}; run scripts/fetch-references.sh", file=sys.stderr)
        return 2
    if args.lock:
        return write_lock(up)
    r = report(up)
    if args.json:
        print(json.dumps(r, indent=2))
    else:
        c = r["counts"]
        assert isinstance(c, dict)
        print(f"upstream {r['commit']}: {c['upstream']} types; ours: {c['ours']} ({c['shipped']} shipped)")
        labels = {
            "new": "new upstream types (add data/types.d/<slug>.json + a type module)",
            "planned": "in our registry, not shipped yet",
            "unlocked": "shipped but not in the lock (run --lock after reviewing)",
            "ours_only": "ours only",
            "screenshots_without_type": "upstream screenshots that are variants or tools",
        }
        for key, label in labels.items():
            items = r[key]
            assert isinstance(items, list)
            if items:
                print(f"\n{label}:\n  " + "\n  ".join(items))
        changed = r["changed"]
        assert isinstance(changed, list)
        if changed:
            print("\nupstream design changed since the last sync (review, then --lock):")
            for ch in changed:
                print(f"  {ch['slug']}: {', '.join(ch['changed'])}")
    return 1 if r["new"] or r["changed"] else 0


if __name__ == "__main__":
    sys.exit(main())
