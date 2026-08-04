# Changelog

All notable changes will be documented in this file.

Public registry/PyPI publication and `claimable_100=true` remain operator-gated
even when the product version advances.

## [Unreleased]

### Added

- (post-1.2.0 work lands here)

### Release blockers (production BHS / claimable_100 only)

- Production or approved-staging evidence packages + independent manual score  
- Live provider keys when live quality claims are required  
- Corporate IdP tenant approval  
- Multi-DGX / multi-node Ready cluster proof (laptop farm is not multi-DGX)  
- Hosted CI billing if Actions are required evidence  

## [1.2.0] — 2026-08-02

Product version for the production-test readiness freeze on `main` (ZRC T2
laptop-max + lab stack closeout). Supersedes the interim `0.2.0-rc.1` label.
Source license: **MIT** (`SPDX-License-Identifier: MIT`).

`claimable_100` remains **false** until operator production packages and a
manual reviewed score exist. Public PyPI/GHCR still require `RELEASE_AUTHORIZED`.

### Added

- Contract-first API, CLI, MCP-style, client, worker, admin, governance,
  persistence, queue, deployment, and evidence surfaces.
- Optional PostgreSQL, Kafka, CTranslate2, local OpenAI-compatible, OpenRouter,
  and Gemini integration paths.
- Multi-host Docker farm, multi-machine scale controller/sim, chaos reclaim
  (opt-in), full production validation harness, ZRC T2 evidence pack.
- Local OIDC RS256/JWKS API bearer path (`EDC_AUTH_MODE=oidc`).
- Lab compose stack (API/MCP/Postgres/Redpanda), Kafka poison→DLQ path, local
  GPU live-smoke/soak (`qwen2.5:7b-instruct` via Ollama when configured).
- Env + Helm parity for HTTP submit, MCP, auth, and session rate/size limits.
- Staging-shaped readiness smoke (`scripts/production_test_readiness.py`).
- Public-safe sync helper (`scripts/sync_public_release.py`) and staging deploy
  checklist for production live testing.
- Purpose-bound browser sessions, tenant/scoped authorization, token auditing,
  dependency readiness, and fail-closed routing controls.
- Docker Compose, Helm, Ansible, GitOps, KEDA, CNPG, Strimzi, supply-chain,
  backup/restore, custody, retention, residency, and review evidence tooling.
- Deterministic product release smoke and package build checks.

### Changed

- Contract schemas now ship inside the installed Python wheel.
- The default release smoke now executes the real deterministic
  `DocumentBundle v1` to `TranslationBundle v1` CLI path.
- Browser login exchanges access/API credentials for short-lived,
  purpose-bound session JWTs rather than copying the original credential.
- Governance process-local repositories resolve at call time (reload-safe).

- Product version identity set to **`1.2.0`** across package, runtime, Helm,
  Ansible, and OpenAPI surfaces.

### Security

- Client-supplied certification is ignored; certification remains a governed
  review action.
- Session verification is bounded before expensive API-token checks and fails
  closed on auth backend outages or unsafe production auth configuration.
- Farm DSN and bootstrap password fail closed without env/container secrets;
  model-cache recipe validation runs without `shell=True`.

### Notes

- See `docs/releases/v1.2.0.md`.  
- `claimable_100` remains false until real production packages and strict
  bhs-run say otherwise.
