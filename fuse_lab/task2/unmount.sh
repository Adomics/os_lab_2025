#!/usr/bin/env bash
set -e
for p in /mnt/s3fs /mnt/goofys; do
    if mountpoint -q "$p"; then fusermount -u "$p"; fi
done
