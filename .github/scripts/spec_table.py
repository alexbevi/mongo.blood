#!/usr/bin/env python3
"""Print the specification compatibility table as markdown.

Reads what each suite is from ``specs/config.json`` and what it scored from the ledgers a
test run wrote under ``MONGO_SPEC_LEDGER``. Writes nothing: redirect it, or paste the output
where you want it.

    MONGO_SPEC_LEDGER=specs/results bash .github/scripts/integration.sh shared
    MONGO_SPEC_LEDGER=specs/results blood test -k official
    python3 .github/scripts/spec_table.py
"""

from __future__ import annotations

import argparse
import collections
import glob
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
CONFIG = ROOT / "specs" / "config.json"
LEDGERS = ROOT / "specs" / "results"

# The order layers appear in, and the marker each status renders as.
LAYERS = ["Serialization", "Communication", "Connectivity", "Authentication", "Availability",
          "Resilience", "Programmability", "Observability", "Testability"]
COMPLETE, PARTIAL, MISSING, NEVER = "🟢", "🟡", "🔴", "⚪"


def load_ledgers(directory: pathlib.Path) -> dict[str, list[dict]]:
    """Every ledger entry, grouped by the suite it names."""
    by_suite: dict[str, list[dict]] = collections.defaultdict(list)
    for path in sorted(glob.glob(str(directory / "*.json"))):
        with open(path) as f:
            entry = json.load(f)
        if "suite" in entry:
            by_suite[entry["suite"]].append(entry)
    return by_suite


def score(entries: list[dict]) -> tuple[int, int]:
    """(ran, passed) across one suite's ledger entries.

    A test the driver skipped because it needs an unsupported operation or option counts
    against the rate: it is part of the specification that this driver doesn't cover. So does
    a deliberate deviation. Only two things are left out of the denominator, because the
    driver was never asked to pass them: fixtures gated to another server version by
    `runOnRequirements`, and tests turned off in `specs/config.json`.
    """
    ran = passed = 0
    for e in entries:
        if e.get("runner") == "unified":
            differences = sum(e.get("differences", {}).values())
            skipped = sum(e.get("skipped", {}).values())
            passed += e["passed"]
            ran += e["passed"] + e["failed"] + differences + skipped
        else:
            passed += e.get("cases", 0) - e.get("unsupported", 0) - e.get("failed", 0)
            ran += e.get("cases", 0)
    return ran, passed


def render_row(suite: dict, entries: list[dict]) -> tuple[str, str, str, int, int]:
    """(title, marker, rate, ran, passed) for one suite."""
    if suite["status"] == "wont-implement":
        return suite["title"], NEVER, "N/A", 0, 0
    if not entries:
        return suite["title"], MISSING, "—", 0, 0
    ran, passed = score(entries)
    if ran == 0:
        return suite["title"], MISSING, "—", 0, 0
    rate = 100.0 * passed / ran
    marker = COMPLETE if passed == ran else PARTIAL
    return suite["title"], marker, f"{rate:.1f}%", ran, passed


def breakdown(counts: dict[str, int]) -> str:
    return ", ".join(f"{t} ({n})" for t, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def notes(config: dict, by_suite: dict[str, list[dict]]) -> list[str]:
    """What the rates are made of: first what they leave out, then where the gap comes from."""
    elsewhere: dict[str, int] = {}
    disabled: dict[str, int] = {}
    skipped: dict[str, int] = {}
    differences: dict[str, int] = {}
    reasons: dict[str, int] = {}
    for suite in config["suites"]:
        title = suite["title"]
        for e in by_suite.get(suite["id"], []):
            def add(where: dict[str, int], n: int) -> None:
                if n:
                    where[title] = where.get(title, 0) + n
            if e.get("runner") == "unified":
                add(elsewhere, e.get("elsewhere", 0))
                add(disabled, sum(e.get("disabled", {}).values()))
                add(skipped, sum(e.get("skipped", {}).values()))
                add(differences, sum(e.get("differences", {}).values()))
                for why, n in e.get("skipped", {}).items():
                    reasons[why] = reasons.get(why, 0) + n
            else:
                add(skipped, e.get("unsupported", 0))

    out = []
    if elsewhere or disabled:
        out.append("**Left out of the rates.** The driver was never asked to pass these.")
        out.append("")
        if elsewhere:
            out.append(f"- {sum(elsewhere.values())} fixtures gated to another server version by "
                       f"`runOnRequirements`: {breakdown(elsewhere)}.")
        if disabled:
            out.append(f"- {sum(disabled.values())} tests turned off in `specs/config.json`: "
                       f"{breakdown(disabled)}.")
        out.append("")
    if skipped or differences:
        out.append("**What the gap is made of.** These count against the rates, because they are "
                   "specification behaviour this driver doesn't cover.")
        out.append("")
        if skipped:
            out.append(f"- {sum(skipped.values())} tests need an operation or option that isn't "
                       f"supported: {breakdown(skipped)}.")
        if differences:
            out.append(f"- {sum(differences.values())} tests fail by design, where this driver "
                       f"deliberately differs: {breakdown(differences)}.")
        if reasons:
            top = sorted(reasons.items(), key=lambda kv: (-kv[1], kv[0]))[:8]
            out.append("")
            out.append(f"Most common reasons: {', '.join(f'{w} ({n})' for w, n in top)}.")
    return out


def render(config: dict, by_suite: dict[str, list[dict]]) -> str:
    suites = {s["id"]: s for s in config["suites"]}
    out = ["## MongoDB drivers specification compatibility", ""]
    out.append("The [driver specifications](https://github.com/mongodb/specifications) cover behaviour "
               "shared across MongoDB drivers. This table is generated from the pinned revision "
               f"[`{config['specifications']['sha'][:7]}`]"
               f"({config['specifications']['repository']}/tree/{config['specifications']['sha']}).")
    out += ["", f"> {COMPLETE} Complete · {PARTIAL} Partial · {MISSING} No spec test runner yet · "
                f"{NEVER} Will not implement", ""]
    out += ["| Driver layer | Specification suite | Status | Pass rate |", "|---|---|---|---:|"]

    total_ran = total_passed = 0
    for layer in LAYERS:
        rows = [s for s in config["suites"] if s["layer"] == layer]
        for i, suite in enumerate(rows):
            title, marker, rate, ran, passed = render_row(suite, by_suite.get(suite["id"], []))
            total_ran += ran
            total_passed += passed
            out.append(f"| {layer if i == 0 else ''} | {title} | {marker} | {rate} |")
    total = f"{100.0 * total_passed / total_ran:.1f}%" if total_ran else "—"
    out.append(f"| | **Total** | | **{total}** |")

    detail = notes(config, by_suite)
    if detail:
        out += ["", "<details>", "<summary>How the pass rates are counted</summary>", ""] + detail + ["</details>"]
    out += ["", "BSON conformance lives in the [bson.blood](https://github.com/infinitytmbots/bson.blood) "
                "package, so the BSON specifications aren't listed here."]
    return "\n".join(out) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ledgers", default=str(LEDGERS), help=f"directory of ledger JSON (default: {LEDGERS})")
    args = parser.parse_args()

    with CONFIG.open() as f:
        config = json.load(f)
    directory = pathlib.Path(args.ledgers)
    by_suite = load_ledgers(directory) if directory.is_dir() else {}
    if not by_suite:
        print(f"No ledgers under {directory}; every measured suite will read as absent.", file=sys.stderr)
        print("Produce them with MONGO_SPEC_LEDGER=specs/results, then run this again.", file=sys.stderr)
    sys.stdout.write(render(config, by_suite))
    return 0


if __name__ == "__main__":
    sys.exit(main())
