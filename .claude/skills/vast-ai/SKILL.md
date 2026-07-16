---
name: vast-ai
description: 'Complete Vast.ai skill set for renting, managing, and automating GPU
  compute workloads on the Vast.ai marketplace. Covers the full lifecycle from
  install/auth through production deployment, incident response, and cost tuning.

  Use when working with Vast.ai GPU cloud, renting GPUs, training models on
  remote instances, or building CI/CD pipelines around Vast.ai.

  Triggers: "vastai", "vast.ai", "vast ai", "gpu rental", "rent gpu",
  "cloud gpu training", "vastai setup", "vastai instance".

  Contains 24 sub-skills covering every aspect of Vast.ai usage.
  '
allowed-tools: Read
version: 1.0.0
license: MIT
author: Jeremy Longshore / Adrian del Rosario
tags:
- saas
- vast-ai
- gpu
- cloud-computing
- mlops
- collection
compatibility: Designed for Claude Code, also compatible with Codex and OpenClaw
---
# Vast.ai Skill Collection

This directory contains **24 skills** for working with [Vast.ai](https://vast.ai),
the GPU compute marketplace. Each skill covers a specific aspect of the platform,
from first-time setup through production deployment and incident response.

## Quick Start

New to Vast.ai? Follow these skills in order:

```mermaid
flowchart LR
  A[vastai-install-auth] --> B[vastai-hello-world]
  B --> C[vastai-core-workflow-a]
  C --> D[vastai-local-dev-loop]
  D --> E[vastai-core-workflow-b]
  E --> F[vastai-prod-checklist]
  F --> G[vastai-reference-architecture]
```

## Skill Index

### Getting Started (Foundation)
| Skill | Description |
|---|---|
| **[vastai-install-auth](./vastai-install-auth/SKILL.md)** | Install the CLI, configure API keys, authenticate with REST API and Python client |
| **[vastai-hello-world](./vastai-hello-world/SKILL.md)** | Rent your first GPU instance, run a PyTorch workload, destroy it — full lifecycle demo |

### Core Workflows
| Skill | Description |
|---|---|
| **[vastai-core-workflow-a](./vastai-core-workflow-a/SKILL.md)** | Primary workflow: search offers, provision, transfer data, execute job, collect artifacts, destroy |
| **[vastai-core-workflow-b](./vastai-core-workflow-b/SKILL.md)** | Multi-instance orchestration, spot instances, parallel workloads, cost-aware scheduling |
| **[vastai-local-dev-loop](./vastai-local-dev-loop/SKILL.md)** | Fast iteration: local development with remote GPU execution for rapid testing |

### Deployment & CI/CD
| Skill | Description |
|---|---|
| **[vastai-deploy-integration](./vastai-deploy-integration/SKILL.md)** | Deploy ML training jobs and inference services on Vast.ai GPU cloud |
| **[vastai-ci-integration](./vastai-ci-integration/SKILL.md)** | Configure CI/CD with GitHub Actions and automated GPU job pipelines |

### Environment & Configuration
| Skill | Description |
|---|---|
| **[vastai-multi-env-setup](./vastai-multi-env-setup/SKILL.md)** | Set up dev, staging, and production environments for Vast.ai GPU usage |
| **[vastai-migration-deep-dive](./vastai-migration-deep-dive/SKILL.md)** | Migrate GPU workloads to/from Vast.ai or between GPU providers |

### Data Management
| Skill | Description |
|---|---|
| **[vastai-data-handling](./vastai-data-handling/SKILL.md)** | Securely manage training data and model artifacts on GPU instances |

### Cost & Performance
| Skill | Description |
|---|---|
| **[vastai-cost-tuning](./vastai-cost-tuning/SKILL.md)** | Optimize costs through smart instance selection and usage patterns |
| **[vastai-performance-tuning](./vastai-performance-tuning/SKILL.md)** | Optimize GPU instance selection, startup time, and training throughput |

### Security & Access Control
| Skill | Description |
|---|---|
| **[vastai-security-basics](./vastai-security-basics/SKILL.md)** | Harden API keys, SSH access, Docker images, and network boundaries |
| **[vastai-enterprise-rbac](./vastai-enterprise-rbac/SKILL.md)** | Team access control, spending governance, multi-user management |

### Operations & Observability
| Skill | Description |
|---|---|
| **[vastai-observability](./vastai-observability/SKILL.md)** | Monitor GPU instance health, utilization, and costs |
| **[vastai-incident-runbook](./vastai-incident-runbook/SKILL.md)** | Incident response for GPU instance failures and outages |
| **[vastai-prod-checklist](./vastai-prod-checklist/SKILL.md)** | Production deployment checklist — verify readiness before going live |

### Architecture & Reference
| Skill | Description |
|---|---|
| **[vastai-reference-architecture](./vastai-reference-architecture/SKILL.md)** | Reference architecture for Vast.ai GPU compute workflows |
| **[vastai-sdk-patterns](./vastai-sdk-patterns/SKILL.md)** | Production-ready SDK patterns for Python and REST API |

### Error Handling & Reliability
| Skill | Description |
|---|---|
| **[vastai-common-errors](./vastai-common-errors/SKILL.md)** | Diagnose and fix common Vast.ai errors and exceptions |
| **[vastai-debug-bundle](./vastai-debug-bundle/SKILL.md)** | Collect debug evidence for support tickets and troubleshooting |
| **[vastai-rate-limits](./vastai-rate-limits/SKILL.md)** | Handle API rate limits with backoff and request optimization |

### Lifecycle & Events
| Skill | Description |
|---|---|
| **[vastai-upgrade-migration](./vastai-upgrade-migration/SKILL.md)** | Upgrade CLI, migrate API versions, handle breaking changes |
| **[vastai-webhooks-events](./vastai-webhooks-events/SKILL.md)** | Build event-driven workflows around instance lifecycle events |

## Learning Paths

### 🆕 New User Path (first-timer)
```
vastai-install-auth → vastai-hello-world → vastai-core-workflow-a
```

### 🏭 Production Engineering Path
```
vastai-multi-env-setup → vastai-deploy-integration → vastai-ci-integration
     → vastai-observability → vastai-incident-runbook → vastai-prod-checklist
```

### 💰 Cost-Conscious Path
```
vastai-core-workflow-b → vastai-cost-tuning → vastai-performance-tuning
```

### 🔒 Security Path
```
vastai-security-basics → vastai-enterprise-rbac → vastai-rate-limits
```

## Common Triggers

| If the user says... | Load skill |
|---|---|
| "Set up vastai" / "install vastai" | `vastai-install-auth` |
| "Rent a gpu" / "first instance" | `vastai-hello-world` or `vastai-core-workflow-a` |
| "Run a training job" / "deploy model" | `vastai-core-workflow-a` or `vastai-deploy-integration` |
| "Costs too much" / "optimize costs" | `vastai-cost-tuning` |
| "Production deployment" / "go live" | `vastai-prod-checklist` + `vastai-reference-architecture` |
| "Something broke" / "debug instance" | `vastai-common-errors` or `vastai-debug-bundle` or `vastai-incident-runbook` |
| "Monitor" / "observability" / "alert" | `vastai-observability` |
| "CI/CD" / "automate" / "GitHub Actions" | `vastai-ci-integration` |
| "Migrate" / "move from AWS" | `vastai-migration-deep-dive` |
| "Secure" / "RBAC" / "team access" | `vastai-security-basics` or `vastai-enterprise-rbac` |
