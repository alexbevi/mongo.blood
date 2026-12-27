#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")"
mkdir -p .build/node
(
    # Blood path dependencies require both packages in the same workspace.
    dir=$(mktemp -d .build/workspace.XXXXXX)
    trap 'rm -rf "$dir"' EXIT
    mkdir "$dir/bench" "$dir/mongo"
    cp ../*.blood "$dir/mongo/"
    sed "/toolchain:/d" ../package.blood > "$dir/mongo/package.blood"
    cp -R ../internal "$dir/mongo/"
    cp blood/workspace.blood ../package.lock "$dir/"
    cp blood/{main,package}.blood "$dir/bench/"
    (cd "$dir" && blood build bench.main --release -o ../bench-blood && blood lint bench/main.blood)
    cmp ../package.lock "$dir/package.lock"
)
(cd go && go build -o ../.build/bench-go .)
(cd rust && cargo build --release --locked --target-dir ../.build/rust)
# Blood rejects symlinks in the package tree. Keep pnpm's modules under .build.
cp node/{main.mjs,package.json,pnpm-lock.yaml} .build/node/
(cd node && source "$HOME/.nvm/nvm.sh" && nvm use && pnpm --dir ../.build/node install --frozen-lockfile)
uv venv --allow-existing --python 3.14 .venv
uv pip install -r requirements.txt
