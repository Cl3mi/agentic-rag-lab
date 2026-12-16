# Public demo launcher (`./start.sh`) – Design

Date: 2026-12-14 · Branch base: `feat/endbericht-final-system`

## Goal
A colleague clones the public repo on a MacBook M4 (Docker Desktop), runs one command, and
gets the complete stack with seeded data, a local chat model and a showcase UI that makes the
agent architecture visible, so they can take screenshots. No GPU, no manual steps.

## Decisions (made with the user)
- Ollama runs **only in Docker** (CPU on macOS). No native-Ollama detection.
- Default chat model `qwen2.5:7b`; `./start.sh --model llama3.2:3b` is the fast fallback.
- Fine-tuned embeddings are **not** shipped. Fresh clones use base `multilingual-e5-base`
  (downloaded from Hugging Face on first run). The finetuned index/preset is hidden when
  `models/e5-electric-ft` is absent. Default preset = best base-model preset from `results/final`.
- Add an MIT `LICENSE`. Nothing is pushed without explicit user approval.

## Components
1. **`start.sh` / `stop.sh`** (POSIX/bash 3.2-compatible, macOS default shell).
   - Preflight (each with a plain fix message): `docker` present and daemon reachable; Docker memory
     >= 12 GB (`docker info`); free disk >= 15 GB; ports 8501, 8065, 8082, 8080, 6006, 11435 free
     (unless already held by this stack).
   - Creates `.env` from `example.env` only if missing (never overwrites); sets `LLM_MODEL`.
   - `docker compose -f docker-compose.yml -f docker-compose.mac.yml up -d --build`.
   - Waits (with progress output and timeout) for: ollama model present, app healthy, mattermost
     ready; runs the seed once (marker file `var/.seeded`), then the initial index sync.
   - Prints URLs and opens `http://localhost:8501` (`open` on macOS, `xdg-open` fallback).
   - `--reset` (down -v, remove `var/`, re-seed), `--model NAME`, `--no-open`, `--help`.
   - Idempotent: a second run is fast and does not re-seed or re-pull.
2. **`docker-compose.mac.yml`** override: removes the NVIDIA device reservation (`!reset`),
   pins `platform: linux/amd64` for `mattermost` (amd64-only image, emulated on Apple silicon),
   raises healthcheck start periods for emulated services. The base file stays unchanged for the
   NVIDIA dev machine.
3. **Preset visibility**: UI/preset list filters out presets whose model path is missing; default
   preset set in config to the best base preset.
4. **Showcase UI** (Streamlit, no new services; reuses the existing per-answer trace data):
   - *Live agent flow*: diagram Manager/Router -> Internal Retrieval -> Grader -> Data Analysis /
     Web -> Generator -> Reflector; visited nodes highlighted, retries/refusal shown. Rendered as
     inline SVG/HTML from the trace.
   - *Source badges*: chips per data source (Dokumente, Mail, Chat, CSV, Web) with counts.
   - *Technical panel*: per-node timeline with latency, retrieval scores (dense/BM25/rerank),
     applied role/RBAC filter, model and preset.
   - *Demo sidebar*: six one-click questions (document, mail, chat, CSV analysis, web, refusal),
     role switch, and an "Architektur" page with a static diagram.
5. **Docs**: top-level `README.md` (replace GitLab template): quickstart, requirements (Docker
   Desktop >= 12 GB, ~15 GB disk, expected first-run time), expected answer latency on CPU,
   screenshot tips, troubleshooting, untested-on-Apple-silicon note, default demo credentials are public.
6. **Publishing hygiene**: scan tracked files and history for secrets/personal data; `.gitignore`
   check; `LICENSE` (MIT). Synthetic data only.

## Data flow
`start.sh` -> compose up -> `ollama-init` pulls model -> `seed` writes mail/chat/docs/CSV ->
`sync` builds indexes into `var/` -> app serves chat; each answer carries a trace
(nodes, timings, sources, scores) that the new UI components render.

## Error handling
Every preflight failure exits non-zero with a one-line cause and fix. Waits time out with the
relevant `docker compose logs` tail printed. `start.sh` never deletes data except with `--reset`
(which asks for confirmation unless `--yes`).

## Testing
- Unit tests: preflight helpers (as a sourced shell lib tested via bats-free pytest subprocess with
  stubbed `docker`/`df`), trace -> flow/badge/timeline view-model functions, preset filtering.
- Compose validation: `docker compose -f ... -f docker-compose.mac.yml config` succeeds and has no
  nvidia reservation.
- Clean-clone E2E on this machine: `git clone` into a temp dir, `./start.sh` (with the mac override,
  CPU-only ollama, alternate project name/ports so the dev stack is untouched), Playwright asserts
  each demo question shows the expected route and badges; screenshots saved.
- Not verifiable here: real Apple silicon behaviour (emulated Mattermost, Docker Desktop RAM check,
  CPU latency). Documented as untested.

## Out of scope
Native/Metal Ollama, shipping the fine-tuned model, authentication for the UI.
