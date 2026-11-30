#!/bin/sh
# Runs each case of an expected.json through lens and compares the site's answer
# with what the case expects: each count it names, and each stratifier it names,
# exactly. Reports every difference, then fails if there was any.
#
#   expected.sh <lens url> <site> <expected.json>    needs curl and jq
set -u

if [ $# -ne 3 ]; then
  echo "Usage: $0 <lens url> <site> <expected.json>" >&2
  exit 2
fi

lens=$1
site=$2
file=$3

cases=$(jq '.cases | length' "$file") || exit 1
failed=0
i=0
while [ "$i" -lt "$cases" ]; do
  case=$(jq -c ".cases[$i]" "$file")
  i=$((i + 1))
  name=$(printf '%s' "$case" | jq -r .name)
  messages=$(printf '%s' "$case" | jq -c '{expression: .query}' |
    curl -sfS -N --max-time 60 -H 'Content-Type: application/json' -d @- "$lens/api/lens/query" |
    sed -n 's/^data: //p' | jq -c --arg site "$site" 'select(.siteId == $site)')
  result=$(printf '%s\n' "$messages" | jq -c 'select(.type == "result")' | tail -n 1)
  if [ -z "$result" ]; then
    echo "$name: no result from $site: $messages"
    failed=1
    continue
  fi
  differences=$(jq -rn --argjson case "$case" --argjson got "$result" '
    ($case.expected.counts // {} | to_entries[]
      | select($got.counts[.key] != .value)
      | "  counts.\(.key): expected \(.value), got \($got.counts[.key])"),
    ($case.expected.stratifiers // {} | to_entries[]
      | .key as $stratifier | .value as $want | ($got.stratifiers[$stratifier] // {}) as $have
      | ($want + $have | keys[]) | select($want[.] != $have[.])
      | "  stratifiers.\($stratifier).\(.): expected \($want[.]), got \($have[.])")')
  if [ -n "$differences" ]; then
    printf '%s:\n%s\n' "$name" "$differences"
    failed=1
  else
    echo "$name: ok"
  fi
done
exit $failed
