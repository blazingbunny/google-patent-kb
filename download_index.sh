#!/usr/bin/env bash
# Download the 12GB patent index from Vast.ai to data/full/
# Rsync is resumable — CTRL+C and re-run to continue.
#
# Usage: bash download_index.sh
# Requires: rclone or rsync (script uses rsync)
#
# The Vast instance must be RUNNING (not stopped) for this to work.
# If the instance is stopped:
#   1. Start it: bash start_instance.sh    (or from Vast dashboard)
#   2. Wait 1-2 min for SSH to come up
#   3. Run: bash download_index.sh

set -e

DEST_DIR="$(dirname "$0")/data/full"
SRC="root@ssh4.vast.ai:/workspace/data/patent_index.tvim"
PORT="17668"

mkdir -p "$DEST_DIR"

echo "=== Downloading 12GB patent index ==="
echo "From:  ssh4.vast.ai:$PORT"
echo "To:    $DEST_DIR/patent_index.tvim"
echo "Speed: ~5 MB/s avg — expect ~40 minutes"
echo "Resumable: yes (just CTRL+C and re-run)"
echo ""
echo "Instance costs ~\$0.27/hr while running (~\$0.18 for the download)"
echo ""
echo "Starting download... (press CTRL+C to pause, re-run to resume)"
echo ""

time rsync \
  --partial \
  --progress \
  -avz \
  -e "ssh -o StrictHostKeyChecking=accept-new -p $PORT" \
  "$SRC" \
  "$DEST_DIR/"

echo ""
echo "=== Download complete ==="
echo "File: $DEST_DIR/patent_index.tvim"
ls -lh "$DEST_DIR/patent_index.tvim"
echo ""
echo "Now stop the Vast instance:"
echo "  python3 -c \"import requests; requests.put('https://vast.ai/api/v0/instances/40577669/?api_key=YOUR_KEY', json={'state': 'stopped'}, allow_redirects=True)\""
echo ""
