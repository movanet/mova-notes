#!/usr/bin/env bash
# Encrypt the drop sources so they can sit in this public repository
# until their release date.
#
# Usage (from the repository root, in Git Bash, macOS or Linux):
#   export DROP_STAGING_KEY='...'   # the same value as the repository secret
#   bash cls-drops/stage.sh /path/to/midterm-cls-2027
#
# The folder given must hold parties/A-fact-file.md ... J-fact-file.md and
# drops/D01-2026-12-14.md ... D10-2027-01-14.md (the WORK-DOCS layout).
# Only the files named in cls-drops/manifest.json are encrypted; the case
# bible is never touched. Output: cls-drops/staged/<name>.enc

set -euo pipefail

src="${1:?give the midterm-cls-2027 folder}"
here="$(cd "$(dirname "$0")" && pwd)"
out="$here/staged"
: "${DROP_STAGING_KEY:?set DROP_STAGING_KEY first}"
mkdir -p "$out"

enc() {
  local in="$1" name
  name="$(basename "$in")"
  case "$name" in *LECTURER*|*bible*) echo "refusing $name"; exit 1;; esac
  openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt \
    -in "$in" -out "$out/$name.enc" -pass env:DROP_STAGING_KEY
  echo "staged $name"
}

for x in A B C D E F G H I J; do
  enc "$src/parties/$x-fact-file.md"
done
for f in $(python3 -c 'import json,sys;print(" ".join(d["file"] for d in json.load(open(sys.argv[1]))["drops"]))' "$here/manifest.json"); do
  enc "$src/drops/$f"
done
echo "Done. Commit cls-drops/staged/ and push."
