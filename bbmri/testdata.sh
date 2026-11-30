#!/bin/sh
# Generates the generated site's test data with bbmri-fhir-gen.
#
#   testdata.sh    writes to /testdata/bundles
set -eu

version=0.4.0
patients=256
seed=1
inputs="bbmri-fhir-gen $version patients=$patients seed=$seed"

if [ "$(cat /testdata/.inputs 2>/dev/null)" = "$inputs" ]; then
  echo "Test data for $inputs is already there"
  exit 0
fi

# The release binary is built against glibc
apk add -q --no-cache curl gcompat jq
arch=$(uname -m | sed 's/x86_64/amd64/;s/aarch64/arm64/')
curl -sfL "https://github.com/samply/bbmri-fhir-gen/releases/download/v$version/bbmri-fhir-gen-$version-linux-$arch.tar.gz" |
  tar xz -C /usr/local/bin

mkdir /tmp/bundles
bbmri-fhir-gen /tmp/bundles -n "$patients" --seed "$seed"

# The bundles' own ids are random despite the seed; Blaze doesn't store them
rm -rf /testdata/* /testdata/.inputs
mkdir /testdata/bundles
for file in /tmp/bundles/*.json; do
  jq -c 'del(.id)' "$file" > "/testdata/bundles/$(basename "$file")"
done
# Last, so that an interrupted run is redone
echo "$inputs" > /testdata/.inputs
