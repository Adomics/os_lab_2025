#!/usr/bin/env bash
# Run in a second terminal, after mounting SQLiteFS. Only touches a unique test directory.
set -euo pipefail
m=${1:-/mnt/sqlitefs}
mountpoint -q "$m" || { echo "Not mounted: $m" >&2; exit 1; }
d="$m/check-$$"
mkdir "$d"
trap 'rm -rf -- "$d"' EXIT
printf 'Hello, FUSE!\n' > "$d/test.txt"
cat "$d/test.txt"
[[ $(cat "$d/test.txt") == 'Hello, FUSE!' ]]
printf 'Append\n' >> "$d/test.txt"
[[ $(wc -c < "$d/test.txt") -eq 20 ]]
chmod 600 "$d/test.txt"
[[ $(stat -c %a "$d/test.txt") == 600 ]]
mv "$d/test.txt" "$d/renamed.txt"
truncate -s 5 "$d/renamed.txt"
[[ $(cat "$d/renamed.txt") == Hello ]]
head -c 20000 /dev/urandom > /tmp/fuse-check-$$
trap 'rm -rf -- "$d"; rm -f /tmp/fuse-check-$$' EXIT
cp /tmp/fuse-check-$$ "$d/binary"
cmp /tmp/fuse-check-$$ "$d/binary"
ls -la "$d"
rm "$d/renamed.txt" "$d/binary"
rmdir "$d"
echo 'PASS: real mounted filesystem'
