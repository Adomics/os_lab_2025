#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export AWS_ACCESS_KEY_ID=minioadmin AWS_SECRET_ACCESS_KEY=minioadmin123 AWS_DEFAULT_REGION=us-east-1
export AWS_EC2_METADATA_DISABLED=true
for p in /mnt/s3fs /mnt/goofys; do
    if mountpoint -q "$p"; then echo "Already mounted: $p" >&2; exit 1; fi
done
sudo mkdir -p /mnt/s3fs /mnt/goofys
sudo chown "$(id -u):$(id -g)" /mnt/s3fs /mnt/goofys
for i in {1..30}; do
    if curl -fsS http://localhost:9000/minio/health/live >/dev/null; then break; fi
    sleep 2
done
../.venv/bin/python -m benchmark.main --init-bucket
# Use a private temporary credential file, not an existing ~/.passwd-s3fs.
cred=$(mktemp); chmod 600 "$cred"; trap 'rm -f "$cred"' EXIT
printf '%s:%s\n' "$AWS_ACCESS_KEY_ID" "$AWS_SECRET_ACCESS_KEY" > "$cred"
s3fs benchmark /mnt/s3fs -o passwd_file="$cred" -o url=http://localhost:9000 -o use_path_request_style
if ! goofys --endpoint http://localhost:9000 benchmark /mnt/goofys; then
    fusermount -u /mnt/s3fs || true; exit 1
fi
mountpoint /mnt/s3fs; mountpoint /mnt/goofys
