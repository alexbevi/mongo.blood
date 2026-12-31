#!/usr/bin/env python3
"""Keep the MongoDB specifications submodule and its recorded revision in step.

``specs/config.json`` is the source of truth for the pinned revision. The git submodule
gitlink records the same SHA, and ``--check`` fails when the two disagree, so CI pins what
the config declares rather than trusting the gitlink alone.

    sync_specs.py                 move to the tip of the configured branch and record it
    sync_specs.py --sha <rev>     pin to one revision instead
    sync_specs.py --dry-run       report what a bump would contain; write nothing
    sync_specs.py --check         verify gitlink, config and working tree agree
    sync_specs.py --print-sha     print the recorded SHA alone
"""

from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
CONFIG = ROOT / "specs" / "config.json"
SUBMODULE = ROOT / "specs" / "upstream"


def run(args: list[str], cwd: pathlib.Path = ROOT) -> str:
    """Run a command and return its stdout, or exit with its stderr."""
    done = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    if done.returncode != 0:
        sys.exit(f"{' '.join(args)} failed:\n{done.stderr.strip()}")
    return done.stdout.strip()


def load_config() -> dict:
    if not CONFIG.exists():
        sys.exit(f"{CONFIG} is missing")
    with CONFIG.open() as f:
        return json.load(f)


def save_config(config: dict) -> None:
    """Rewrite the config, keeping the two-space style the file is authored in."""
    with CONFIG.open("w") as f:
        json.dump(config, f, indent=2)
        f.write("\n")


def gitlink_sha() -> str:
    """The revision the submodule is checked out at."""
    if not (SUBMODULE / ".git").exists():
        sys.exit(f"{SUBMODULE} is not checked out; run: git submodule update --init")
    return run(["git", "rev-parse", "HEAD"], cwd=SUBMODULE)


def spec_suite(path: str) -> str:
    """The top-level specification folder a changed path belongs to."""
    parts = path.split("/")
    return parts[1] if len(parts) > 2 and parts[0] == "source" else "(other)"


def churn(current: str, target: str) -> tuple[dict, list[str], list[str]]:
    """Fixture and prose changes between two revisions, grouped by specification."""
    raw = run(["git", "diff", "--name-status", f"{current}..{target}", "--", "source/"], cwd=SUBMODULE)
    by_suite: dict[str, dict[str, int]] = {}
    added_fixtures: list[str] = []
    removed_fixtures: list[str] = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        fields = line.split("\t")
        status, path = fields[0][0], fields[-1]
        suite = spec_suite(path)
        kind = "json" if path.endswith(".json") else "prose" if path.endswith(".md") else "other"
        counts = by_suite.setdefault(suite, {})
        counts[f"{kind}:{status}"] = counts.get(f"{kind}:{status}", 0) + 1
        if kind == "json" and status == "A":
            added_fixtures.append(path)
        elif kind == "json" and status == "D":
            removed_fixtures.append(path)
    return by_suite, added_fixtures, removed_fixtures


def declared_files(config: dict) -> list[tuple[str, str, str]]:
    """(section, suite, file) for every disable and known difference that names a file."""
    out = []
    for section in ("disabled", "known_differences"):
        for entry in config.get(section, []):
            if entry.get("file"):
                out.append((section, entry.get("suite", "?"), entry["file"]))
    return out


def report_churn(config: dict, current: str, target: str) -> None:
    by_suite, added, removed = churn(current, target)
    if not by_suite:
        print("No changes under source/.")
        return

    print(f"\nFixture and prose changes by specification ({len(by_suite)} affected):")
    width = max(len(s) for s in by_suite)
    for suite in sorted(by_suite):
        counts = by_suite[suite]
        parts = []
        for kind, label in (("json", "fixtures"), ("prose", "prose")):
            a, d, m = (counts.get(f"{kind}:{s}", 0) for s in "ADM")
            if a or d or m:
                parts.append(f"{label} +{a} -{d} ~{m}")
        print(f"  {suite.ljust(width)}  {', '.join(parts)}")

    # What the bump would mean for the rules this repository declares.
    stale = [(sec, suite, name) for sec, suite, name in declared_files(config)
             if any(r.endswith("/" + name) for r in removed)]
    if stale:
        print("\nConfig rules whose fixture disappears upstream (delete these):")
        for section, suite, name in stale:
            print(f"  {section}: {suite} / {name}")

    # Any suite with a runner executes its fixtures, whether unified or legacy.
    run_suites = {s["path"] for s in config.get("suites", []) if s.get("runners") and s.get("path")}
    landing = sorted(p for p in added if spec_suite(p) in run_suites)
    if landing:
        print(f"\nNew fixtures in suites we run ({len(landing)}); these will execute after the bump:")
        for path in landing[:40]:
            print(f"  {path}")
        if len(landing) > 40:
            print(f"  and {len(landing) - 40} more")


def describe_range(current: str, target: str) -> None:
    print(f"current: {current}")
    print(f"target:  {target}")
    if current == target:
        return
    count = run(["git", "rev-list", "--count", f"{current}..{target}"], cwd=SUBMODULE)
    dates = run(["git", "log", "--format=%cs", f"{current}..{target}"], cwd=SUBMODULE).splitlines()
    span = f" ({dates[-1]} to {dates[0]})" if dates else ""
    print(f"{count} upstream commits{span}")


def cmd_check(config: dict) -> int:
    declared = config["specifications"]["sha"]
    actual = gitlink_sha()
    if declared != actual:
        print(f"specs/config.json declares {declared}", file=sys.stderr)
        print(f"specs/upstream is at      {actual}", file=sys.stderr)
        print("Run .github/scripts/sync_specs.py --sha <rev> to agree on one.", file=sys.stderr)
        return 1
    dirty = run(["git", "status", "--porcelain"], cwd=SUBMODULE)
    if dirty:
        print(f"specs/upstream has local modifications:\n{dirty}", file=sys.stderr)
        return 1
    print(f"specs/upstream matches specs/config.json at {declared}")
    return 0


def resolve_target(config: dict, sha: str | None) -> str:
    """The revision to move to: an explicit one, or the tip of the configured branch."""
    if sha:
        return run(["git", "rev-parse", f"{sha}^{{commit}}"], cwd=SUBMODULE)
    branch = config["specifications"].get("branch", "master")
    print(f"Fetching {branch} from upstream.")
    run(["git", "fetch", "origin", branch], cwd=SUBMODULE)
    return run(["git", "rev-parse", "FETCH_HEAD"], cwd=SUBMODULE)


def cmd_dry_run(config: dict, sha: str | None) -> int:
    current, target = gitlink_sha(), resolve_target(config, sha)
    describe_range(current, target)
    if current == target:
        print("Already at target; nothing to adopt.")
        return 0
    report_churn(config, current, target)
    print("\nDry run: specs/config.json and the submodule are unchanged.")
    return 0


def cmd_sync(config: dict, sha: str | None) -> int:
    current, target = gitlink_sha(), resolve_target(config, sha)
    describe_range(current, target)
    if current == target:
        print("Already at target; nothing to do.")
        return 0
    report_churn(config, current, target)
    run(["git", "checkout", "--detach", target], cwd=SUBMODULE)
    config["specifications"]["sha"] = target
    config["specifications"]["committed"] = run(["git", "log", "-1", "--format=%cs", target], cwd=SUBMODULE)
    config["specifications"]["synced"] = datetime.date.today().isoformat()
    save_config(config)
    print(f"\nMoved specs/upstream to {target} and recorded it in specs/config.json.")
    print("Review the change, then run: git add specs/config.json specs/upstream && git commit")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sha", help="pin to this revision instead of the branch tip")
    parser.add_argument("--dry-run", action="store_true", help="report what a bump would contain; write nothing")
    parser.add_argument("--check", action="store_true", help="verify gitlink, config and working tree agree")
    parser.add_argument("--print-sha", action="store_true", help="print the recorded revision alone")
    args = parser.parse_args()

    config = load_config()
    if args.print_sha:
        print(config["specifications"]["sha"])
        return 0
    if args.check:
        return cmd_check(config)
    if args.dry_run:
        return cmd_dry_run(config, args.sha)
    return cmd_sync(config, args.sha)


if __name__ == "__main__":
    sys.exit(main())
