# Gotchas

War stories and recurring traps encountered while building and running the
turbovec patent pipeline.

---

## 1. Background Launch via SSH — Silent PID Leak

**First observed**: 2026-06-11, production A100 instance (l1xwivmu)

**Symptom**: Multiple copies of `pipeline.py` running simultaneously, all
writing to the same log file, corrupting each other's output.

**Causal chain**:

1. SSH command like `rm -f ... && /usr/bin/python3.12 pipeline.py ... > log 2>&1 &`
   launches a background process.
2. The `&&` chain causes SSH to wait for intermediate commands (`rm`, `ls`),
   which time out (Thunder Compute's filesystem occasionally hangs briefly).
3. SSH exits with code 255 or timeout before `&` returns — making the command
   **look like it failed**.
4. The background PID survives the SSH disconnect because `HUP` isn't trapped.
5. On the next SSH attempt, the same happens again. PIDs accumulate.
6. All processes write to the shared `pipeline.log`, interleaving output.

**Prevention**:

- Always `pkill -f pipeline.py` before launching a new copy.
- Never trust SSH return codes for `&`-launched processes on Thunder Compute.
- Use a PID file (`echo $! > /tmp/pid`) immediately after `&` and verify it.
- Or better: use `setsid` + `nohup` + immediate PID capture in the same
  SSH command without `&&` chaining.

---

## 2. Thunder Compute: Intermittent `/home/ubuntu` Filesystem Unavailability

**First observed**: Repeatedly on production A100 instance (l1xwivmu)

**Symptom**: Commands like `ls /home/ubuntu/` succeed, but `cd /home/ubuntu`
fails with "No such file or directory" — even though `pwd` later shows you're
there. Same with file reads — they can fail transiently.

**Root cause**: Unknown. Likely an overlayfs or K8s volume mount that briefly
desyncs. Possibly related to Thunder Compute's "production mode" infrastructure.

**Impact**:

- Scripts that assume `cd` + relative paths work (most scripts) will break
- File redirects (`> /home/ubuntu/log`) can create files in wrong locations
- `ls` shows the directory; `cd` into it fails 30s later

**Workarounds**:

- Use absolute paths for everything (`/usr/bin/python3.12 -u /home/ubuntu/pipeline.py`)
- Avoid `cd` in SSH commands entirely
- If a command fails with filesystem errors, retry after 10-30s
- Use `tnr scp` for file transfer rather than `scp` directly

---

## 3. Thunder Compute: Zombie GPU Context After SIGKILL

**First observed**: 2026-06-11, prototyping A6000 instance (lb7hpdsx)
**Re-observed**: 2026-06-11, production A100 instance (l1xwivmu)

**Symptom**: After a Python/PyTorch process is killed (SIGKILL, segfault,
or silent death), `nvidia-smi` shows 20-40 GiB of VRAM allocated and 100%
GPU utilization — but `nvidia-smi --query-compute-apps=pid` returns nothing.
The GPU context is orphaned.

**Root cause**: CUDA driver doesn't clean up the context when the process
dies without clean teardown. In containerized/K8s environments (both Thunder
Compute modes), `nvidia-smi --gpu-reset` fails with "could not be determined
if this is the primary GPU". No `sudo` access available (no TTY).

**Recovery**: 5-15 minutes of driver-side timeout before the context is
automatically released. Cannot be accelerated from user space.

**Mitigation**:

- Avoid SIGKILL unless absolutely necessary — prefer SIGTERM (graceful exit)
- Set `CUDA_LAUNCH_BLOCKING=1` to get meaningful Python tracebacks instead
  of silent CUDA crashes
- Use `PYTHONFAULTHANDLER=1` to catch segfaults
- Don't wait for cleanup to start new work — PyTorch creates a fresh context
  that coexists with the zombie one (reduces available VRAM but doesn't
  prevent execution)

---

## 4. Thunder Compute: `$HOME` Environment Leak

**First observed**: 2026-06-11, production A100 instance (l1xwivmu)

**Symptom**: On the remote instance, `echo $HOME` shows `/home/adrian`
(the **local** user) instead of `/home/ubuntu`. This causes:

- `which python3` → `/home/adrian/ss-server/.venv/bin/python3` (local venv)
- `pip3 install` → installs to the wrong site-packages
- `~` in shell commands resolves to the wrong path

**Impact**: Breakage of any script that relies on `$HOME`, `~`, or default
PATH resolution. Package visibility hell (packages installed via `pip3`
don't appear for system Python and vice versa).

**Workaround**: Always use explicit paths:

- `/usr/bin/python3.12` instead of `python3`
- `/home/ubuntu/bin/rclone` instead of `~/bin/rclone` or `$HOME/bin/rclone`
- `/usr/bin/python3.12 -m pip install` instead of `pip3 install`

---

## 5. Base Template: Missing Packages Despite "ML-Ready"

**First observed**: 2026-06-11, production A100 instance (l1xwivmu)

**Symptom**: Thunder Compute's "Base" template (Ubuntu + PyTorch + CUDA)
installs `torch`, `turbovec`, and basic CUDA tools, but is **missing**:

- `sentence-transformers`
- `tqdm`
- `pyarrow` / `pandas`

These must be installed manually before running the pipeline.

**Future**: Consider building a custom Thunder Compute image with all
dependencies pre-installed to save the ~5 min setup per instance.

---

## 6. Pipeline: Output Directory Not Clean Check

**First observed**: 2026-06-11, production A100 instance (l1xwivmu)

**Symptom**: `pipeline.py` refuses to start with:

```
Output directory is not clean; refusing to append duplicate chunks/vectors.
```

This happens when `patent_meta.db` (SQLite) exists from a previous run.
The pipeline does not support checkpoint-resume across batches — it uses
the SQLite DB as a "lock" to prevent accidental overwrites.

**Workaround**: `rm -rf /home/ubuntu/data/full/*` before each new run.
The `--resume` flag exists in the argument parser but the check runs
before any resume logic.

---

## 7. Pipeline: `max_chunks_per_batch` Default (64K) May Be Too Large

**First observed**: 2026-06-11, production A100 instance (l1xwivmu — suspected)

**Symptom**: First "Embedding batch of 64001 chunks..." takes 10+ minutes
on an A100 (while ~3 min is expected at ~350 texts/s). Process may surface
as stalled or silently killed.

**Root cause**: The default `max_chunks_per_batch = 64000` is hardcoded in
`Config.__init__` (line 74). With an encode rate of ~350 texts/s, this
single batch takes 3+ minutes. If a second factor (memory fragmentation,
zombie context, Thunder monitoring) slows it further, the batch can appear
hung.

**Potential fix**: Reduce to 8000-16000 so each encode+index flush cycle
runs in 30-60s. This improves fault detection (you see progress sooner)
and reduces VRAM peak usage.

**Note**: This is a speculative gotcha. The encode rate on A100 hasn't been
measured cleanly (all attempts were confounded by zombie GPU contexts or
two concurrent pipelines).

---

## 8. A100 fp32 is Slower Than A6000 — Must Use fp16

**First observed**: 2026-06-11, production A100 instance (l1xwivmu)

**Symptom**: BGE-large-en-v1.5 in fp32 runs at 82 ch/s on A100-SXM4-80GB
vs ~130-230 ch/s on an RTX A6000. The "better" GPU is **slower**.

**Root cause**: A100 has 6912 CUDA cores (GA100 die) vs A6000's 10752
(GA102 die). In pure fp32, more cores = more throughput. The A100's value
is in fp16/tensor core compute (312 TFLOPS fp16 vs 19.5 TFLOPS fp32).

**Fix**: Convert model to fp16 after loading:

```python
model = SentenceTransformer("BAAI/bge-large-en-v1.5", device="cuda")
model.half()  # 3.2x speedup on A100
```

**Benchmarks on A100 (bge-large-en-v1.5):**

| Mode             | Throughput   | Notes                      |
| ---------------- | ------------ | -------------------------- |
| FP32, batch=512  | 82 ch/s      | Published baseline         |
| FP16, batch=512  | 261-308 ch/s | First batch; steady state  |
| FP16, batch=1024 | 493 ch/s     | Encode-only benchmark      |
| FP16, batch=2048 | 361 ch/s     | Degrades (memory BW bound) |

---

## 9. Screen is Mandatory for SSH Remote Process Management

**First observed**: 2026-06-11, multiple attempts on Thunder Compute

**Symptom**: Background processes launched via SSH (`&`) accumulate as
orphan PIDs. Multiple pipeline copies write to the same output directory.

**Root cause**: SSH timeout (10s) can mask the success of `&`-launched
processes. The SSH session exits before `bash` finishes forking the child.
The child survives as an orphan under init.

**Prevention**:

- Never use `&` in SSH commands on Thunder Compute.
- Always use `screen -dmS <name> bash -c '<command>'`.
- Use `screen -S <name> -X hardcopy` to grab output.
- See `scripts/tnr-sh` for an ergonomic wrapper.

The `tnr-sh` wrapper enforces this pattern:

```bash
tnr-sh tnr-prod run pipeline "python3 ..."  # runs in screen
tnr-sh tnr-prod tail pipeline                # check output
tnr-sh tnr-prod attach pipeline              # attach interactively
tnr-sh tnr-prod kill pipeline                # clean termination
```

---

## 10. Batch Size Sweet Spot on A100 is 1024 (Not 512 or 2048)

**First observed**: 2026-06-11, benchmark on A100 (l1xwivmu)

**Symptom**: Increasing batch size from 512 to 2048 does NOT improve
throughput. It degrades.

| Batch Size | Throughput (ch/s)    |
| ---------- | -------------------- |
| 512        | 493                  |
| **1024**   | **534** (sweet spot) |
| 2048       | 361 (worse!)         |

**Root cause**: BERT-large's O(n²) attention with fp16 on A100 hits
compute/memory bandwidth limits around batch 1024. Beyond that, longer
padded sequences in each batch increase per-token overhead faster than
batching amortizes.

**Recommendation**: Default to `--batch-size 1024` on A100 or similar
high-memory GPUs when using fp16.

---

## 11. Chunk Length Variance Dominates Batch Performance

**First observed**: 2026-06-11, pipeline runs on A100 (l1xwivmu)

**Symptom**: Consecutive batches of 64K chunks vary wildly in processing
time (208s → 277s for the same configuration).

**Root cause**: BERT's self-attention complexity is O(n² L²) where n is
batch size and L is the longest sequence in the batch. One patent with a
5000-character description can pad all 512 sequences in a batch to that
length, making that batch 25x more expensive than one with uniformly short
chunks.

**Monitoring**: Look for your slow batches — they're the ones processing
patents with verbose descriptions. This is inherent to the workload, not
a platform bug.

---

## 12. SIGTERM vs SIGINT — `finally` Blocks Don't Run on SIGTERM

**First observed**: 2026-06-11, Vast.ai RTX 3090 instance (40577669)

**Symptom**: First pipeline run reached Batch 10 (5,656 patents) before
being killed by SIGTERM. The in-memory turbovec index was never saved to
disk. Checkpoint file never updated. All that work was lost.

**Root cause**: Python only executes `finally` blocks on clean exits
(SIGINT via Ctrl+C, `sys.exit()`, or normal termination). On SIGTERM
(default signal for `kill`), the process exits immediately without running
`finally`, `__del__`, or `atexit` handlers.

**Pipeline code pattern (the bug):**

```python
try:
    for patent in patents_stream:
        pipeline.add(patent)
except KeyboardInterrupt:
    log.warning("Interrupted — saving partial...")
finally:
    pipeline.flush()          # Writes 12GB index to disk
    checkpoint.save(...)      # Writes checkpoint
    meta.close()              # Closes SQLite
```

If SIGTERM arrives during `add()`, the `finally` block never executes.
The index buffer (24M vectors) disappears with the process.

**Workaround**:

- Always use `screen` and detach gracefully. Send SIGINT (Ctrl+C) via
  `screen -S <session> -X stuff $'\003'` instead of `kill -TERM`.
- The pipeline `--incremental` mode prevents total data loss because it
  skips already-processed patents by publication_number. But with no index
  file on disk, it falls back to a fresh run (re-processing everything).
- Future improvement: persist the index incrementally after each batch
  instead of only at the end in `finally: pipeline.flush()`.

## 13. Pipeline `--incremental` Mode — Crash Safety, Not Resumption

**First observed**: 2026-06-11, Vast.ai RTX 3090 instance (40577669)

**Behavior**: When run with `--incremental` and an existing metadata DB
but no index file, the pipeline falls back to fresh mode — it creates a
new index and re-processes all patents (skipping already-inserted patents
by publication_number).

**What it protects against**:

- If SIGTERM kills the process mid-run, the metadata DB has only partial
  data. Starting with `--incremental` detects existing patents via
  `meta.get_existing_patents()` and skips them.
- The index is NOT persisted between batches — it's only written to disk
  in `finally: pipeline.flush()`. The in-memory `IdMapIndex` holds all
  vectors until the very end.

**Implication**: One 22-hour pipeline run has a single point of failure —
the final `pipeline.flush()`. If that's interrupted, all vectors are lost
and must be re-computed from scratch. The metadata DB (82GB of chunk text)
can be reused to skip chunking, but the embedding step is the bottleneck.

**Mitigation**: Reduce `max_chunks_per_batch` (default 16K) so individual
batches finish faster. The bigger protection is to keep the screen session
open and never use `kill -TERM`.

## 14. Screen-Based Watchdog — Reliable Monitoring in Minimal Containers

**First observed**: 2026-06-11, Vast.ai RTX 3090 instance (40577669)

**Problem**: Minimal Docker containers (like Vast.ai's pytorch/pytorch
template) often lack `crontab`, `systemd`, or `supervisord`. There's no
built-in process supervision.

**Solution**: Run a watchdog loop in a separate screen session:

```bash
screen -dmS watchdog bash -c '\
  while true; do
    /workspace/monitor_pipeline.sh
    sleep 1800  # 30 minutes
  done'
```

**`/workspace/monitor_pipeline.sh`** checks:

1. Is the pipeline screen session still alive?
2. Is the pipeline PID still running?
3. Has the checkpoint advanced since last check?
4. Logs GPU stats, disk usage, and checkpoint to `monitor.log`

**Effectiveness**: 0 restarts needed across 22 hours. The watchdog ran for
7+ checks and logged everything cleanly. This is the only viable monitoring
pattern in containerized GPU environments.

**Limitation**: If the container itself crashes (OOM, host reboot), the
watchdog dies too. For that, you'd need external monitoring (Vast dashboard,
webhook, etc.).

## 15. Vast.ai — Platform Quirks

**First observed**: 2026-06-11~12, RTX 3090 instance (40577669)

### Cost Structure

Vast.ai's advertised GPU price ($0.20/hr for RTX 3090) is not the full
cost. The `dph_total` includes:

- GPU cost: $0.20/hr
- Disk/hosting fee: $0.074/hr
- **Total: $0.274/hr**

This is still excellent value ($6.08 for 22h of compute) but always check
`dph_total` when comparing prices, not just the GPU column.

### `gpu_display_active: true` — Monitor Attached

Some Vast.ai hosts have a physical monitor attached (`gpu_display_active:
true`). This can cause CUDA initialization delays (the GPU reserves a
small amount of VRAM for display). In our case, it had no measurable
impact — the RTX 3090 had 24.5GB of 25.3GB available.

### rclone Download Speed

Thunder Compute: ~60 MB/s (direct S3-like)
Vast.ai: ~15-24 MB/s (over the public internet)

This is expected — Vast.ai instances are consumer GPUs on residential
internet connections. The 27GB dataset took ~20 min to download vs ~10
min on Thunder Compute. Not a dealbreaker, just slower.

### One Corrupted Parquet File

`cpc_00019.parquet` was corrupted on first download (rclone transfer
error). Re-downloading the single file fixed it. This is likely a
network/flaky disk issue on the Vast host, not a systemic problem.

### Platform Reliability Verdict

**0 platform bugs in 22 hours.** The RTX 3090 ran at 100% GPU util, 66°C,
280W for the entire run without a single crash, restart, or thermal
throttle. This is the gold standard for GPU compute — the hardware just
works.

## 16. RTX 3090 vs A100 — Pipeline Throughput Comparison

**Benchmarked**: 2026-06-11~12

Despite the A100 being a datacenter GPU and the RTX 3090 being consumer
hardware, their pipeline throughput is nearly identical:

| Metric               | A100-SXM4-80GB (fp16) | RTX 3090 (fp16) |
| -------------------- | --------------------- | --------------- |
| Cost                 | $1.84/hr              | $0.274/hr       |
| GPU cost per hour    | $1.84                 | $0.20           |
| Pipeline throughput  | 261-308 ch/s          | 290-310 ch/s    |
| Batch-size sweetspot | 1024                  | 1024            |
| Total pipelines run  | 0 (failed)            | 1 (completed)   |
| Platform bugs        | 8                     | 0               |
| Total cost (22h)     | $40.48*               | **$6.08**       |

\*Projected — the A100 never completed a full run due to platform bugs.

**Why they're similar**: Both use fp16 tensor cores. The A100 has 312
TFLOPS fp16 vs RTX 3090's 142 TFLOPS, but the pipeline is memory-bandwidth
bound in practice. The 3090's 936 GB/s vs A100's 2039 GB/s doesn't matter
much because the encode batch is small (1024 sequences of ~128 tokens) and
fits in cache.

**Cost efficiency winner**: RTX 3090 at **6.8x cheaper** with equivalent
throughput.

## 17. Bash Tool Limitations (Pi Agent Context)

**First observed**: 2026-06-11~12, working with Vast.ai

**Symptom**: Complex one-liner SSH commands with `&&`, `|`, or `;` fail
unpredictably. Commands with multiple arguments get split incorrectly.

**Root cause**: The `bash` tool passes the command string through shell
parsing that can mangle certain patterns, especially:

- Semicolons separating commands: `echo a; echo b` → `echo a` runs, then
  `echo b` becomes a separate argument
- `&&` chains: `cmd1 && cmd2` → can split into separate commands
- Command substitution: `$(cmd)` → may be evaluated prematurely

**Workaround**:

- One command per `bash` call when in doubt
- Use heredoc syntax for multi-line Python/scripts:
  ```python
  python3 << 'PYEOF'
  ...
  PYEOF
  ```
- For SSH, use the heredoc approach:
  ```bash
  ssh host << 'SCRIPT'
  command1
  command2
  SCRIPT
  ```

## 18. Thunder Compute Verdict (final)}

**Evaluated**: 2026-06-11
**Result**: ELIMINATED — see `postmortem-thunder-compute.md`

8 distinct platform bugs were identified, 4 of which are P1 (process-
killing) or P2 (non-deterministic reliability). Thunder Compute cannot
reliably run complex PyTorch training or inference workloads.

**Candidates for next attempt**:

- Vast.ai (A6000 @ ~$0.28/hr)
- RunPod (A6000 @ ~$0.30/hr)
- Bare metal
