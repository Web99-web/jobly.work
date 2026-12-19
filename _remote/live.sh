#!/usr/bin/env bash
set -euo pipefail
test "$(git ls-remote origin refs/heads/main | cut -f1)" = "$1"
repo="repos/$GITHUB_REPOSITORY"
test "$(gh api "$repo" --jq .visibility)" = public
record=$(gh api "$repo/deployments?environment=github-pages&per_page=1")
test "$(jq -r '.[0].sha' <<< "$record")" = "$1"
id=$(jq -r '.[0].id' <<< "$record")
test "$(gh api "$repo/deployments/$id/statuses" --jq '.[0].state')" = success
echo "Pages $id $1" | tee -a "$GITHUB_STEP_SUMMARY"
if test "${2:-}" = baseline; then
  git diff --quiet "$1" HEAD -- .github _tools _remote
  git show "$1":hr/poslovi/remote/index.html > "$RUNNER_TEMP/previous.html"
  curl -fsS --max-time 25 "https://jobly.work/hr/poslovi/remote/?remote=$1" > "$RUNNER_TEMP/actual.html"
  python -c "import sys,pathlib; a,b=[pathlib.Path(p).read_text() for p in sys.argv[1:]]; assert a.split('<!doctype html>')[1].split('</body>')[0] in b" "$RUNNER_TEMP/previous.html" "$RUNNER_TEMP/actual.html"
else
  python _remote/check.py "$1" | tee -a "$GITHUB_STEP_SUMMARY"
  python _tools/verify.py "$1"
fi
