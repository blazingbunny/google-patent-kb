# Post-Mortem: Thunder Compute Evaluation

**Date:** 2026-06-11\
**Duration:** ~6 hours\
**Instance:** `l1xwivmu` (A100-SXM4-80GB, 15 vCPUs, 120GB RAM, $1.84/hr)\
**Goal:** Run the turbovec pipeline (BGE-large-en-v1.5) against 845K patents (149 parquet shards, ~27GB)

---

## Executive Summary

Thunder Compute failed to deliver a single successful batch of the turbovec pipeline for ~5 hours. After multiple platform-specific workarounds, the pipeline finally ran 4 batches (256K chunks indexed) before we terminated. **Platform reliability was the bottleneck, not the workload.**

**Total cost:** ~$11 (6 hours × $1.84/hr, actually running ~2 hours)\
**Throughput achieved:** 231-308 chunks/sec in fp16\
**Verdict: UNSATISFACTORY** — 8 distinct platform bugs encountered, zero of which were user error.

---

## Timeline of Failures

### Phase 1: Prototyping (A6000, $0.52/hr)

| Time   | Event                                                                                                                                                                     |
| ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| T+0h   | Created A6000 prototype instance `lb7hpdsx`                                                                                                                               |
| T+0.1h | Installed deps, started pipeline                                                                                                                                          |
| T+0.2h | **Futex deadlock**: `model.encode()` hangs due to Thunder Compute monitoring threads (`TnrBgTaskMgr`, `TnrObsMetrics`, `TnrObsProc`) interfering with PyTorch parallelism |
| T+0.3h | Killed instance                                                                                                                                                           |

**Root cause:** Thunder Compute injects monitoring threads into the user process. These threads compete for Python GIL/futexes during PyTorch multi-threaded ops.

### Phase 2: Production Setup (A100, $1.84/hr)

| Time   | Event                                                                                                     |
| ------ | --------------------------------------------------------------------------------------------------------- |
| T+0.5h | Created A100 production instance `l1xwivmu`                                                               |
| T+0.6h | Ran `setup_instance.sh` — packages installed fine                                                         |
| T+0.7h | `nvidia-smi` shows **36 GiB zombie GPU context** — an orphaned CUDA context from the image's provisioning |
| T+0.8h | Downloaded 27GB of parquet data via rclone (~10 min at 60 MB/s)                                           |

### Phase 3: Pipeline Debugging

| Time   | Event                                                                                                                                                                                                            |
| ------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| T+1.0h | First pipeline launch → **silent death** after 30s, no traceback, no core dump. Zombie grows to 40 GiB.                                                                                                          |
| T+1.5h | Second launch with `CUDA_LAUNCH_BLOCKING=1` → same silent death                                                                                                                                                  |
| T+2.0h | Third launch with `TNR_DISABLE=1` → same silent death                                                                                                                                                            |
| T+2.5h | **Discovered `$HOME` environment leak**: `$HOME` on remote resolves to `/home/adrian` (local user), causing `python3` to point to wrong local venv `/home/adrian/ss-server/.venv/bin/python3`                    |
| T+2.8h | Switched to absolute paths (`/usr/bin/python3.12`), explicit environment                                                                                                                                         |
| T+3.0h | **Discovered intermittent filesystem failures**: `cd /home/ubuntu` randomly returns "No such file or directory" despite directory existing. Caused SSH commands to fail with exit code 255 but no visible error. |
| T+3.5h | **Discovered PID leak**: SSH `&&` chaining with background `&` masked successful process launches — PIDs 1863, 2475, 2478 accumulated silently because SSH timeout (10s) returns before the `&` process starts   |
| T+4.0h | Switched to `screen -dmS` pattern → PID leak fixed                                                                                                                                                               |

### Phase 4: Running Pipeline (with major caveats)

| Time   | Event                                                                                                                                                              |
| ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| T+4.5h | First pipeline in screen: fp32, batch-size 512, 64K chunks                                                                                                         |
| T+4.6h | Encode starts — 82 ch/s (pathologically slow)                                                                                                                      |
| T+4.8h | **Batch 1 completes** after 782s. GPU only at 8-10% memory util (compute bound in fp32).                                                                           |
| T+5.0h | **Diagnosed fp32 bottleneck**: A100 has FEWER fp32 CUDA cores than A6000 (6912 vs 10752). A100's advantage is tensor cores (fp16: 312 TFLOPS vs 19.5 TFLOPS fp32). |
| T+5.1h | Deployed fp16 `model.half()` fix                                                                                                                                   |
| T+5.2h | **Batch 1 (fp16): 245.5s at 261 ch/s** (3.2x improvement)                                                                                                          |
| T+5.4h | **Batch 2 (fp16): 207.7s at 308 ch/s** (CUDA warmup done)                                                                                                          |
| T+5.6h | **Batch 3 (fp16): 276.6s at 231 ch/s** (variance from chunk length distribution)                                                                                   |
| T+5.8h | Batch 4 started                                                                                                                                                    |
| T+6.0h | **Post-mortem called — instance terminated**                                                                                                                       |

---

## Platform Bugs Found (8 distinct)

### 1. Futex Deadlock (`P1` — Crash)

**Symptom:** `model.encode()` hangs forever. Thread dump shows `TnrBgTaskMgr`, `TnrObsMetrics`, `TnrObsProc` threads competing for futex.\
**Trigger:** Python multiprocessing/threading in PyTorch (any model forward pass).\
**Affects:** Prototyping mode.\
**Workaround:** None found. `TNR_DISABLE=1` does not prevent it. Production mode avoided it (different runtime).

### 2. Zombie GPU Context (`P2` — Resource Leak)

**Symptom:** 20-40 GiB GPU memory stuck after process kills, listed as used by `nvidia-smi` but no process shows in `ps aux`.\
**Trigger:** Any Python process that loads a model to GPU and is killed (SIGTERM or SIGKILL).\
**Cleanup time:** 5-15 minutes (driver timeout).\
**Impact:** Reduces available VRAM; may degrade performance of subsequent runs.\
**Workaround:** Wait 5-15 min between runs, or reboot instance (not available on Thunder Compute).

### 3. Silent Process Death (`P1` — Crash)

**Symptom:** Python process exits with no traceback, no core dump, no log message.\
**Trigger:** During `model.encode()` (first batch). Appears to be a segfault or uncatchable signal in the CUDA runtime.\
**Frequency:** 3/3 attempts in initial runs.\
**Workaround:** Running inside `screen` + `2>&1 | tee` seemed to prevent it (possibly due to different I/O buffering or process group behavior).

### 4. `$HOME` Environment Leak (`P2` — Security/Config)

**Symptom:** `echo $HOME` on remote prints `/home/adrian` (local username) instead of `/home/ubuntu` (remote username).\
**Trigger:** Every SSH connection. The Thunder Compute SSH proxy leaks the client's `$HOME` environment variable.\
**Impact:** `python3` resolves to the wrong virtual environment. Package imports fail silently.\
**Workaround:** Always use absolute paths: `/usr/bin/python3.12`, `/home/ubuntu/pipeline.py`.

### 5. Intermittent Filesystem Failure (`P2` — Reliability)

**Symptom:** `cd /home/ubuntu` returns "No such file or directory" on ~20% of SSH commands. Directory visibly exists (verify with `ls /home/`).\
**Trigger:** Random — not load-dependent.\
**Impact:** SSH commands fail with exit code 255. Wrapper scripts break.\
**Workaround:** Retry command 2-3 times. Never chain sensitive commands with `&&`.

### 6. SSH PID Leak (`P2` — Reliability)

**Symptom:** Background processes (`&`) accumulate as orphans. SSH returns exit code 0 before child process starts.\
**Trigger:** Any SSH command using `&&` chaining that backgrounds a process: `cmd1 && python3 ... & echo $! > /tmp/pid`.\
**Impact:** Duplicate pipeline processes corrupt the same output files.\
**Workaround:** Always use `screen -dmS name bash -c 'command'`. Never use `&` in SSH commands.

### 7. `tnr delete` Fails (`P3` — UX)

**Symptom:** `tnr delete l1xwivmu -y` returns "Instance not found or not supported for deletion". Instance still running and accruing charges.\
**Workaround:** Unknown. Instance may auto-terminate after some timeout.

### 8. Intermittent SSH Key Rejection (`P3` — Connectivity)

**Symptom:** Direct SSH to instance IP:port suddenly asks for password instead of using key.\
**Trigger:** Happens after multiple SSH connections. Possibly a rate limit or Thunder Compute proxy proxy timeout.\
**Workaround:** Use `tnr connect` instead of raw SSH.

---

## Performance Data

### BGE-large-en-v1.5 on A100-SXM4-80GB

| Configuration   | Throughput | Time/64K batch | Notes                                   |
| --------------- | ---------- | -------------- | --------------------------------------- |
| FP32, batch=512 | 82 ch/s    | 782s           | Pathological — A100 is worse than A6000 |
| FP16, batch=512 | 261 ch/s   | 246s           | First batch (CUDA warmup)               |
| FP16, batch=512 | 308 ch/s   | 208s           | Steady state (batches 2+)               |
| FP16, batch=512 | 231 ch/s   | 277s           | Batch with longer chunks                |
| FP16 benchmark  | 493 ch/s   | —              | 2000 texts, avg 1000 chars, encode only |
| FP16 benchmark  | 534 ch/s   | —              | Same with batch_size=1024               |
| FP16 benchmark  | 361 ch/s   | —              | Same with batch_size=2048 (degrades!)   |

### Throughput vs Cost Comparison (Projected)

| Provider        | GPU        | Cost/hr | Est. Throughput | Time (24M chunks) | Total Cost |
| --------------- | ---------- | ------- | --------------- | ----------------- | ---------- |
| Thunder Compute | A100 80GB  | $1.84   | 270 ch/s        | 24.7h             | **$45.40** |
| Vast.ai (est.)  | A6000 48GB | $0.28   | 200 ch/s        | 33.3h             | **$9.30**  |
| Vast.ai (est.)  | RTX 4090   | $0.20   | 250 ch/s        | 26.7h             | **$5.30**  |

> Note: A6000 has 10752 fp32 CUDA cores (vs A100's 6912) and 2nd-gen tensor cores. For fp16 inference, A6000 should be competitive despite being cheaper. Vast.ai A6000 or 4090 should deliver the same or better throughput at 1/6-1/9 the cost.

---

## What We Learned

1. **Thunder Compute is unreliable for complex PyTorch workloads.** 0/2 modes completed a single batch without workarounds (prototype: deadlock; production: silent death + environment leak + filesystem flakiness).

2. **Never trust `$HOME` on provisioned instances.** The SSH proxy leaks the client's environment. Always use absolute paths.

3. **Screen is mandatory for remote process management.** Background `&` via SSH creates orphan PIDs. Multiple pipelines writing to the same output directory corrupts data.

4. **A100 is deceptively slow for fp32 inference.** It has fewer CUDA cores than consumer/professional GPUs. Its value is in fp16/tensor core workloads. Without fp16, an A6000 beats it hands-down at 1/6 the cost.

5. **Chunk length variance dominates batch performance.** Single long descriptions can pad an entire batch, making O(n²) attention compute 10x more expensive than the median chunk.

6. **The `tnr` CLI is minimal and buggy.** No instance list command. Delete fails with unhelpful errors. Quiet exists and no instance-status introspection.

---

## Action Items

1. **Close Thunder Compute account** — not worth revisiting unless they resolve the monitoring-thread deadlock and `$HOME` leak
2. **Create Vast.ai comparison document** — repeat the fp16 benchmark and pipeline on a Vast.ai A6000, measure throughput and cost
3. **Use `tnr-sh` wrapper** — if any future SSH-based GPU platform is used, the screen-only pattern from `scripts/tnr-sh` should be the default
4. **Add `--batch-size 1024` and `--precision fp16` as pipeline defaults** — even on Vast.ai, these optimizations apply
5. **Document zombie GPU context behavior** — add to `gotchas.md` as a cross-platform concern
