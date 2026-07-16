---
name: vastai-common-errors
description: 'Diagnose and fix Vast.ai common errors and exceptions.

  Use when encountering Vast.ai errors, debugging failed instances,

  or troubleshooting GPU rental issues.

  Trigger with phrases like "vastai error", "fix vastai",

  "vastai not working", "debug vastai", "vastai instance failed".

  '
allowed-tools: Read, Grep, Bash(vastai:*), Bash(curl:*)
version: 1.0.0
license: MIT
author: Jeremy Longshore <jeremy@intentsolutions.io>
tags:
- saas
- vast-ai
- debugging
compatibility: Designed for Claude Code, also compatible with Codex and OpenClaw
---
# Vast.ai Common Errors

## Overview
Quick reference for the most common Vast.ai errors across CLI, REST API, and instance operations. Vast.ai uses HTTP status codes for API errors and instance status strings for machine-level issues.

## Prerequisites
- Vast.ai CLI installed (`pip install vastai`)
- API key configured

## Instructions

### API Errors

| HTTP Code | Error | Cause | Fix |
|-----------|-------|-------|-----|
| 401 | Unauthorized | Invalid or missing API key | Verify with `vastai show user`; regenerate at cloud.vast.ai |
| 403 | Forbidden | Insufficient balance or permissions | Add credits; check account restrictions |
| 404 | Not Found | Instance or offer ID does not exist | Re-search offers; instance may have been destroyed |
| 409 | Conflict | Offer already rented by someone else | Search again and pick another offer |
| 429 | Rate Limited | Too many API requests | Wait 60s and retry with backoff |
| 500 | Server Error | Vast.ai platform issue | Check status.vast.ai; retry after 5 minutes |

### Instance Status Errors

| Status | Meaning | Action |
|--------|---------|--------|
| `loading` | Docker image downloading | Wait; large images can take 5-10 min |
| `running` | Instance ready | Connect via SSH |
| `exited` | Container stopped | Check logs: `vastai logs INSTANCE_ID` |
| `error` | Provisioning failed | Destroy and try a different offer |
| `offline` | Host machine went down | Destroy; provision on a different host |

### Common CLI Errors

```bash
# Error: "No offers found"
# Cause: Filters too restrictive
# Fix: Relax filters
vastai search offers 'num_gpus=1 rentable=true' --limit 5  # broader search

# Error: "Insufficient funds"
# Fix: Check balance and add credits
vastai show user --raw | python3 -c "import sys,json; d=json.load(sys.stdin); print(f'Balance: \${d[\"balance\"]:.2f}')"

# Error: "Instance creation failed"
# Fix: Try a different offer or smaller disk
vastai create instance OFFER_ID --image ubuntu --disk 10
```

### Docker Image Errors

```bash
# Error: Instance stuck in "loading" for >10 minutes
# Cause: Very large Docker image or slow host internet
# Fix: Use smaller base images or pre-cached templates
# Good: pytorch/pytorch:2.2.0-cuda12.1-cudnn8-runtime (4GB)
# Bad:  custom-image-with-everything:latest (30GB)

# Error: "Container exited immediately"
# Cause: Bad entrypoint or missing dependencies
# Fix: Check logs
vastai logs INSTANCE_ID --tail 50
```

### SSH Connection Errors

```bash
# Error: "Connection refused" after instance shows "running"
# Cause: SSH server not yet started inside container
# Fix: Wait 30-60 seconds after status changes to running

# Error: "Permission denied (publickey)"
# Cause: SSH key not uploaded to Vast.ai
# Fix: Upload at cloud.vast.ai > Account > SSH Keys

# Error: "Host key verification failed"
# Fix: Use -o StrictHostKeyChecking=no for ephemeral instances
ssh -p PORT -o StrictHostKeyChecking=no root@HOST
```

### GPU/CUDA Errors

```bash
# Error: "CUDA not available" inside container
# Cause: Docker image missing CUDA or driver mismatch
# Fix: Use NVIDIA-provided images with matching CUDA version
# Check host CUDA: vastai show instance ID --raw | jq '.cuda_max_good'

# Error: "CUDA out of memory"
# Cause: Model too large for GPU VRAM
# Fix: Search for more VRAM or reduce batch size
vastai search offers 'gpu_ram>=48 num_gpus=1' --order dph_total
```

## Output
- Identified error with matching resolution
- Corrected configuration or command
- Verification that the fix resolves the issue

## Error Handling
| Category | Diagnostic Command |
|----------|--------------------|
| Auth issues | `vastai show user` |
| Instance status | `vastai show instances` |
| Instance logs | `vastai logs INSTANCE_ID` |
| Offer availability | `vastai search offers 'rentable=true' --limit 5` |
| Balance check | `vastai show user --raw \| jq '.balance'` |

## Resources
- [Vast.ai Documentation](https://docs.vast.ai)
- [Vast.ai Status Page](https://status.vast.ai)
- [CLI Reference](https://docs.vast.ai/cli/get-started)

## China Instance Firewall

Instances in China (geolocation contains "CN", "Sichuan", etc.) have GitHub, HuggingFace, and many CDNs blocked by the Great Firewall.

| Symptom | Fix |
|---|---|
| `git clone` fails with "No such device" | Use forks/alternatives: `gitclone.com`, zips via CDN, or SCP files from another instance |
| `wget` to huggingface.co times out | Download on non-China instance, copy via `vastai copy` |
| `pip install` from PyPI fails | Use `--extra-index-url https://mirrors.aliyun.com/pypi/simple/` |
| HuggingFace API calls hang | Set `HF_HUB_OFFLINE=1` before starting apps |
| `cloudflared` works but nothing else | Cloudflare bypasses GFW; use tunnels for web UI access |
| **Workaround**: Reboot + race downloads in first 5min before throttling kicks in |

## Deleted/Moved Repositories

Stability-AI deleted their `stablediffusion` repo. Fix:

```bash
export STABLE_DIFFUSION_REPO="https://github.com/joypaul162/Stability-AI-stablediffusion.git"
export STABLE_DIFFUSION_COMMIT_HASH="f16630a927e00098b524d687640719e4eb469b76"
```

## A1111/SD WebUI Specific

| Error | Cause | Fix |
|---|---|---|
| SHA256 hangs at startup | Trying to reach HuggingFace | Use `--no-hashing` flag + `HF_HUB_OFFLINE=1` |
| `sdapi/v1/sd-models` 404 | A1111 v1.10+ changed API | Use Gradio-based `/api/` endpoints or OpenAPI `/docs` |
| LoRAs not found (0 count) | Wrong model directory | Symlink: `ln -s /workspace/models/Lora stable-diffusion-webui/models/Lora` |
| `libGL.so.1` missing | Missing system dep | `apt-get install libgl1-mesa-glx` |
| xformers version mismatch | PyTorch 2.5 vs xformers for 2.1 | Accept warnings or use `--opt-sdp-attention` instead of `--xformers` |
| `ImportError: model_validator` from pydantic | llama-cpp-python needs pydantic>=2, fastapi needs compat version | `pip install "pydantic>=2" "fastapi>=0.110"` |
| `Cannot GET /` from Open WebUI | Still loading frontend assets | Wait 30-60s; check `nohup` log for "Fetching N files" |

## Next Steps
For comprehensive debugging, see `vastai-debug-bundle`.

## Examples

**Instance won't start**: Run `vastai show instance ID --raw | jq '{actual_status, status_msg}'` to get the status message. If `error`, destroy and reprovision on a different host.

**Billing surprise**: Run `vastai show instances` to check for forgotten running instances. Destroy any you're not using to stop charges.
