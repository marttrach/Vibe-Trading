#!/usr/bin/env bash
# Update a pve-selfhost deployment: merge the fork branch and upstream, then
# rebuild and restart. Replaces the old `git checkout -- ... && sed -i ...`
# hot-patch script. Works through a symlink (see README.pve-selfhost.md).
set -euo pipefail

cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.."

branch="$(git branch --show-current)"
[ "$branch" = pve-selfhost ] || { echo "On '$branch', expected pve-selfhost; aborting." >&2; exit 1; }

# Merge commits need a committer; a fresh root account often has none.
git config user.name >/dev/null || git config user.name "pve-selfhost"
git config user.email >/dev/null || git config user.email "pve-selfhost@localhost"

git fetch origin
git fetch upstream
# A conflict stops the script here (set -e) with the running container
# untouched: resolve and commit, or `git merge --abort`, then run it again.
git merge --no-edit origin/pve-selfhost # fork changes pushed from another machine
git merge --no-edit upstream/main       # new upstream commits

docker compose up -d --build
