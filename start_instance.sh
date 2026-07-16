#!/usr/bin/env bash
# Start the Vast.ai instance for index download, then wait for SSH.
set -e

echo "=== Starting Vast.ai instance 40577669 ==="
python3 -c "
import requests
r = requests.put('https://vast.ai/api/v0/instances/40577669/?api_key=ef0e55d9d4bf0bb81883b06a33cb5d3449c5939250e33e483b634909cb290232', json={'state': 'running'}, allow_redirects=True, timeout=15)
print(f'Start request: {r.status_code}')
"

echo "Waiting for SSH to come up..."
for i in $(seq 1 12); do
  sleep 10
  if echo "" | nc -w3 ssh4.vast.ai 17668 2>&1 | grep -q SSH; then
    echo "SSH ready! (attempt $i)"
    echo "Now run: bash download_index.sh"
    exit 0
  fi
  echo "  Waiting... (attempt $i/12, ${i}0s elapsed)"
done

echo "SSH not ready yet. Try manually: ssh -p 17668 root@ssh4.vast.ai"
