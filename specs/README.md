# MongoDB specifications

The driver is tested against MongoDB's [specifications](https://github.com/mongodb/specifications),
which define the behaviour every MongoDB driver shares. This directory holds the pinned
checkout and the rules for how this driver treats it.

| Path | What it is |
|---|---|
| `upstream/` | A git submodule: MongoDB's specifications. Never edit it by hand. |
| `config.json` | The pinned revision, plus the suites we run and what we deliberately skip. |
| `results/` | Generated test ledgers. Not committed. |

The specifications are licensed separately from this driver. See
[`upstream/LICENSE`](upstream/LICENSE).

## Getting the fixtures

A fresh clone leaves the submodule empty:

```sh
git submodule update --init specs/upstream
```

Tests that read fixtures do nothing when they can't find them, so a missing submodule makes
`blood test` pass without exercising any specification. `MONGODB_SPECS` still overrides the
location if you want to point at a checkout of your own.

## Which revision is pinned

`config.json` is the source of truth. Its `specifications.sha` is what CI checks out, and
`.github/scripts/sync_specs.py --check` fails if the submodule has drifted away from it.

## Moving to a newer revision

See what a bump would contain, without changing anything:

```sh
python3 .github/scripts/sync_specs.py --dry-run
```

It prints the commit range, which specifications gained or lost fixtures, any skip rule in
`config.json` whose fixture no longer exists upstream, and the new fixtures that would start
running. When the report looks right, adopt it:

```sh
python3 .github/scripts/sync_specs.py
git add specs/config.json specs/upstream && git commit
```

`--sha <rev>` pins a specific revision instead of the branch tip, which is also how you go
back if a bump turns out badly.
