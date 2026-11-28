#!/bin/bash
set -euo pipefail
for i in {1..60}; do
    if curl -fsS "$S3_ENDPOINT/minio/health/live" >/dev/null; then break; fi
    sleep 2
done
python3 - <<'PY'
import os,boto3
from botocore.config import Config
from botocore.exceptions import ClientError
s=boto3.client('s3',endpoint_url=os.environ['S3_ENDPOINT'],config=Config(s3={'addressing_style':'path'}))
b=os.environ['S3_BUCKET']
try: s.head_bucket(Bucket=b)
except ClientError as e:
    if e.response['Error']['Code'] not in ('404','NoSuchBucket','NotFound'): raise
    s.create_bucket(Bucket=b)
PY
umask 077
printf '%s:%s\n' "$AWS_ACCESS_KEY_ID" "$AWS_SECRET_ACCESS_KEY" > /etc/passwd-s3fs
s3fs "$S3_BUCKET" /mnt/s3 -f -o passwd_file=/etc/passwd-s3fs -o url="$S3_ENDPOINT" -o use_path_request_style &
fuse_pid=$!
worker_pid=''
cleanup() {
    if [[ -n "$worker_pid" ]]; then kill "$worker_pid" 2>/dev/null || true; fi
    fusermount -u /mnt/s3 2>/dev/null || true
    kill "$fuse_pid" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 0' TERM INT
for i in {1..30}; do
    if mountpoint -q /mnt/s3; then break; fi
    kill -0 "$fuse_pid"
    sleep 1
done
mountpoint -q /mnt/s3
python3 -m app.main --daemon &
worker_pid=$!
wait -n "$fuse_pid" "$worker_pid"
