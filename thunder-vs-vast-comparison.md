# Thunder Compute vs Vast.ai — Head-to-Head Comparison

Actual data from running the turbovec patent pipeline (872K patents, 24M chunks, BGE-large-en-v1.5 fp16) on both platforms.

---

## Baseline: Thunder Compute A100-SXM4-80GB

**Instance:** `l1xwivmu` (production mode)\
**Cost:** $1.84/hr\
**Data download:** ~10 min via rclone (149 parquet shards, 27GB)\
**Result:** Pipeline never completed (8 platform bugs, see `postmortem-thunder-compute.md`)\
**Platform bugs encountered:** 8 (4 P1/P2 process-killing)

### BGE-large-en-v1.5 Throughput (fp16)

| Configuration                 | ch/s | Notes               |
| ----------------------------- | ---- | ------------------- |
| FP16, batch=512, first batch  | 261  | CUDA warmup         |
| FP16, batch=512, steady state | 308  | Batches 2+          |
| FP16, batch=512, long chunks  | 231  | High variance batch |

### Projected Full Run (24M chunks)

| Metric          | Value      |
| --------------- | ---------- |
| At 270 ch/s avg | 24.7 hours |
| At $1.84/hr     | **$45.40** |

### What We Learned

- A100 fp32 is slower than A6000 (fewer CUDA cores)
- `model.half()` gives 3.2x speedup on A100 (tensor cores)
- Batch-size sweet spot on A100 is 1024 (512 too small, 2048 degrades)
- Screen is mandatory; `&` via SSH creates orphan PIDs
- `$HOME` environment leaks from client to remote
- Zombie GPU contexts persist 5-15 min after SIGKILL

---

## Comparison: Vast.ai

**Instance:** 40577669\
**GPU:** RTX 3090 (24.5 GB VRAM)\
**CPU:** AMD Ryzen 5 7600X, 12 vCPUs\
**Disk:** 200 GB NVMe (WD_BLACK SN850X)\
**Location:** Texas, US\
**Cost:** **$0.274/hr** ($0.20 GPU + $0.074 disk/hosting)\
**Image:** `pytorch/pytorch:2.5.1-cuda12.4-cudnn9-devel`\
**Python:** Python 3.11.10 (/opt/conda/bin/python3)\
**Platform bugs encountered:** **0** (zero — 22h flawless runtime)

### BGE-large-en-v1.5 Throughput

| Configuration                  | ch/s    | Notes                                      |
| ------------------------------ | ------- | ------------------------------------------ |
| FP16, batch=1024, steady state | 290-310 | Pipeline throughput (sustained across 22h) |
| GPU utilization                | 100%    | Continuous full utilization                |
| GPU temperature                | 66°C    | Steady, no thermal throttling              |
| VRAM used                      | 20.1 GB | Out of 24.5 GB available                   |

Note: Encode-only benchmarks on the 3090 were not isolated from the
pipeline's chunking/metadata overhead, so pipeline throughput (290-310 ch/s)
is the real metric. It matches the A100's pipeline throughput of 261-308 ch/s.

### Actual Full Run

| Metric                | Value                                |
| --------------------- | ------------------------------------ |
| Total patents indexed | 872,875                              |
| Total chunks indexed  | 24,228,830                           |
| Total time            | **22h 12m**                          |
| Total cost            | **$6.08**                            |
| Watchdog restarts     | 0                                    |
| Data download         | ~20 min (rclone, 15-24 MB/s)         |
| File errors           | 1 (cpc_00019.parquet, re-downloaded) |

### Output Files

| File                | Size  | Content                                      |
| ------------------- | ----- | -------------------------------------------- |
| `patent_index.tvim` | 12 GB | Turbovec IdMapIndex (24M vectors × 1024-dim) |
| `patent_meta.db`    | 82 GB | SQLite: patent metadata + chunk text         |

---

## Verdict

| Criterion             | Thunder Compute    | Vast.ai                             | Winner      |
| --------------------- | ------------------ | ----------------------------------- | ----------- |
| Cost to complete      | $45.40 (projected) | **$6.08** (actual)                  | **Vast**    |
| Throughput (ch/s)     | 261-308            | 290-310                             | Tie (~3%)   |
| Reliability           | 8 platform bugs    | **0 platform bugs**                 | **Vast**    |
| Setup time            | ~30 min            | ~30 min                             | Tie         |
| Instance availability | Near-instant       | 5-15 min (search + rent)            | **Thunder** |
| Data download speed   | **~60 MB/s**       | 15-24 MB/s                          | **Thunder** |
| Price per hour        | $1.84/hr           | **$0.274/hr**                       | **Vast**    |
| GPU quality           | **A100-SXM4-80GB** | RTX 3090                            | **Thunder** |
| Documentation         | Thin / confusing   | **Good (but scattered)**            | **Vast**    |
| CLI                   | `tnr` (basic)      | `vast` (python, git-style commands) | Tie         |
| GPU selection         | Fixed (A100 only)  | **Marketplace (any GPU)**           | **Vast**    |

### When to use which

| Use case                               | Recommendation                                       |
| -------------------------------------- | ---------------------------------------------------- |
| Single long-running batch job (21-24h) | **Vast.ai** — 6.8x cheaper, just as fast, zero bugs  |
| Interactive model training             | **Vast.ai** — shell access, root, persistent storage |
| Multiple short burst jobs (5 min)      | **Thunder Compute** — near-instant spin-up           |
| Need A100/H100/H200 specifically       | **Vast.ai** — marketplace has them (at higher cost)  |
| CI/CD pipeline (ephemeral, automated)  | **Thunder Compute** — API-first, no search step      |

### Bottom Line

For batch embedding workloads on consumer GPUs, Vast.ai is the clear winner:
**6.8x cheaper** than Thunder Compute's A100 with **equivalent throughput**
and **zero reliability issues**. The RTX 3090 ran at 100% GPU util for 22
hours straight without a single crash — something Thunder Compute couldn't
achieve in 8 attempts.

Thunder Compute may be viable for burst/shorter workloads on their
upcoming H100 clusters, but for the turbovec pipeline specifically, Vast.ai
is the production platform of choice.
