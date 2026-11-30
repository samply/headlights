#!/bin/sh
# Loads the FHIR bundles in a test data directory's bundles/ (*.json, *.xml) into
# a Blaze, unless it already holds exactly these. A marker resource records a
# hash of the files; when it differs, the Blaze is emptied first.
#
#   load.sh <fhir base url> <directory>    needs curl and jq
set -eu

base=$1
dir=$2/bundles
marker=Basic/headlights-testdata

until curl -sf -o /dev/null "$base/metadata?_summary=true"; do sleep 2; done

files=$(find "$dir" -type f \( -name '*.json' -o -name '*.xml' \) | sort)
if [ -z "$files" ]; then
  echo "No test data in $dir" >&2
  exit 1
fi
# shellcheck disable=SC2086
hash=$(cat $files | sha256sum | cut -d' ' -f1)

loaded=$(curl -sf "$base/$marker" | jq -r '.code.text // empty' || true)
if [ "$loaded" = "$hash" ]; then
  echo "Test data already loaded"
  exit 0
fi

# Remove marker first, so that a run that fails halfway leaves no marker
curl -sfS -o /dev/null -X DELETE "$base/$marker"

# Every type except the conformance resources Blaze ships with
types=$(curl -sfS "$base/metadata" | jq -r '.rest[0].resource[].type' |
  grep -vxE 'StructureDefinition|SearchParameter|CodeSystem|ValueSet|CompartmentDefinition|OperationDefinition|CapabilityStatement|ConceptMap|NamingSystem|ImplementationGuide')

# Empties the Blaze type by type, one transaction per page of 1000 resources
for type in $types; do
  while :; do
    page=$(curl -sfS "$base/$type?_count=1000&_elements=id")
    [ "$(printf '%s' "$page" | jq '.entry // [] | length')" -gt 0 ] || break
    printf '%s' "$page" |
      jq '{resourceType: "Bundle", type: "transaction", entry: [.entry[].resource |
        {request: {method: "DELETE", url: "\(.resourceType)/\(.id)"}}]}' |
      curl -sfS -o /dev/null -H 'Content-Type: application/fhir+json' --data-binary @- "$base"
    echo "Deleted old $type resources"
  done
done

# Four concurrent uploads: faster than sequential ones, and more don't help
# shellcheck disable=SC2086,SC2016
printf '%s\n' $files | xargs -P 4 -I{} sh -c '
  case $1 in
    *.xml) type=application/fhir+xml ;;
    *) type=application/fhir+json ;;
  esac
  curl -sfS -o /dev/null -H "Content-Type: $type" --data-binary "@$1" "$0" &&
    echo "Loaded $1"
' "$base" {}

jq -n --arg hash "$hash" \
  '{resourceType: "Basic", id: "headlights-testdata", code: {text: $hash}}' |
  curl -sfS -o /dev/null -X PUT -H 'Content-Type: application/fhir+json' \
    --data-binary @- "$base/$marker"
echo "Test data loaded"
