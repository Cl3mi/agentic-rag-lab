<div align="center">

<img src="docs/images/logo.svg" alt="KMU Knowledge Assistant logo" width="96" height="96">

# KMU Knowledge Assistant

**A local, agent-orchestrated RAG system for knowledge management in small and medium-sized businesses.**

Ask questions across PDFs, spreadsheets, databases, e-mail, team chat and the web. Specialised agents choose the
right source, access rules decide what each role may see, and a reflector refuses instead of guessing.

<sub>Much of the functionality and many of the findings in this project build on [rag-arena](https://github.com/Cl3mi/rag-arena), the author's earlier RAG evaluation lab. See [Origins](#-origins).</sub>

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![CI](https://github.com/Cl3mi/agentic-rag-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/Cl3mi/agentic-rag-lab/actions/workflows/ci.yml)
[![Python 3.11](https://img.shields.io/badge/python-3.11-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![LangGraph](https://img.shields.io/badge/orchestration-LangGraph-1C3C3C)](https://github.com/langchain-ai/langgraph)
[![Ollama](https://img.shields.io/badge/LLM-Ollama%20(local)-000000)](https://ollama.com)
[![Streamlit](https://img.shields.io/badge/UI-Streamlit-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io)
[![Docker Compose](https://img.shields.io/badge/run-Docker%20Compose-2496ED?logo=docker&logoColor=white)](docker-compose.yml)
[![Local first](https://img.shields.io/badge/data-stays%20local-2F7D4F)](#-security-and-privacy)

[Features](#-features) · [Screenshots](#-screenshots) · [Architecture](#-architecture) · [Results](#-results) ·
[Getting started](#-getting-started) · [Configuration](#-configuration) · [Development](#-development) ·
[Limitations](#-known-limitations)

</div>

---

## 📖 Overview

Small companies keep their knowledge scattered over documents, spreadsheets, mailboxes and chat channels. This project is a
research prototype that makes all of it searchable through one assistant **without sending data to a cloud service**: language
model, embeddings, reranker, search and tracing all run on your own machine.

The system is built around four ideas:

- **Route before you retrieve.** A manager agent decides whether a question belongs to the internal knowledge base, to a table
  (answered with generated, sandboxed analysis code) or to the public web.
- **Access control first.** Roles are enforced *before* retrieval, so restricted content never reaches the prompt.
- **Verify before you answer.** A relevance grader filters retrieved passages and a reflector checks every answer for
  groundedness, relevance and completeness, with up to three retries and an honest refusal as the last step.
- **Measure everything.** A built-in evaluation harness, an LLM judge<sup>[RA](#-origins "Taken from rag-arena")</sup> and a live test run quantify each design decision
  (chunking, hybrid search, reranking, fine-tuning, agents).

The demo data describes a fictitious company, *Electric Inc*. The user interface is in German.

<sub><sup>[RA](#-origins "Taken from rag-arena")</sup> marks functionality that originates from [rag-arena](https://github.com/Cl3mi/rag-arena), the author's earlier RAG evaluation lab. Details in [Origins](#-origins).</sub>

## ✨ Features

| | Feature | What it does |
|---|---|---|
| 🧭 | **Agent orchestration** | A LangGraph pipeline with a manager/router (rules first, LLM as fallback), internal retrieval with relevance grading, a data-analysis agent, a web-search agent, a generator with citations and a reflector. |
| 📚 | **Heterogeneous sources** | PDF, DOCX, TXT and Markdown files, CSV tables, SQLite databases, IMAP mailboxes and Mattermost channels, plus web search via a local SearXNG instance. |
| 🔎 | **Hybrid retrieval** | Structure-aware chunking, dense search with `multilingual-e5-base`, BM25<sup>[RA](#-origins "Taken from rag-arena")</sup>, reciprocal-rank fusion and a cross-encoder reranker (`bge-reranker-base`)<sup>[RA](#-origins "Taken from rag-arena")</sup>. spaCy adds entity tags to every passage. |
| 🧮 | **Data analysis instead of guessing** | Questions about tables are answered by LLM-generated pandas code that runs in a layered, best-effort sandbox (AST allow-list, restricted builtins, audit hook, resource limits). |
| 🔐 | **Role-based access control** | `manager` and `user` roles. First-match rules in `sources.yaml` decide per source; uploads can only *narrow* access. A leak detector is part of the evaluation. |
| 🔄 | **Incremental synchronisation** | Hash-based diffing detects new, changed and removed sources. A background job re-indexes every five minutes; documents can also be uploaded in the UI. |
| 🪞 | **Reflector with honest refusal** | Answers are checked for grounding, relevance and completeness. After three failed runs the assistant says so instead of inventing an answer. |
| 🧬 | **Embedding fine-tuning** | Domain adaptation of `multilingual-e5-base` with MultipleNegativesRanking loss on synthetic question-passage pairs, split by document. |
| 👍 | **Feedback and tracing** | Thumbs-up/down feedback<sup>[RA](#-origins "Taken from rag-arena")</sup> is stored locally; every agent step is traced in a local Arize Phoenix instance and shown in the UI as a decision path. |
| 📈 | **Evaluation harness** | 61 test questions in seven categories, eight pipeline configurations, an LLM judge with three-vote majority<sup>[RA](#-origins "Taken from rag-arena")</sup>, retrieval metrics (Recall@K, MRR, nDCG)<sup>[RA](#-origins "Taken from rag-arena")</sup> and an interactive live test run. |

## 📸 Screenshots

All screenshots come from the running application with the local `llama3.2:3b` model.

### Grounded answers with sources and a visible decision path

<img src="docs/images/chat-answer.png" alt="Chat answer with route, key figures, citation and source card" width="880">

Each answer shows the chosen route, latency, number of agent steps and reflector runs, the cited sources with access labels
and retrieval scores, and expandable details.

<img src="docs/images/agent-flow.png" alt="Agent flow graph with step timeline" width="880">

The agent flow highlights the path taken and the duration of every step.

### Analysis of tables, and a reflector that refuses

<table>
<tr>
<td width="50%"><img src="docs/images/data-analysis.png" alt="Data analysis route with generated code"></td>
<td width="50%"><img src="docs/images/reflector.png" alt="Reflector loop ending in a controlled refusal"></td>
</tr>
<tr>
<td align="center"><sub><b>Data-analysis agent:</b> generated pandas code, executed in a sandbox, cited as a source.</sub></td>
<td align="center"><sub><b>Reflector:</b> three checked runs, then a controlled refusal instead of a hallucination.</sub></td>
</tr>
</table>

### Knowledge base and architecture

<table>
<tr>
<td width="50%"><img src="docs/images/knowledge-base.png" alt="Knowledge base with upload, sync and role-labelled sources"></td>
<td width="50%"><img src="docs/images/architecture.png" alt="Architecture page with layers and agent data flow"></td>
</tr>
<tr>
<td align="center"><sub><b>Knowledge base:</b> sources by type, access labels, upload and synchronisation.</sub></td>
<td align="center"><sub><b>Architecture page:</b> layers from sources to the interface, and the agent data flow.</sub></td>
</tr>
</table>

### Evaluation

<table>
<tr>
<td width="50%"><img src="docs/images/evaluation-ablation.png" alt="Retrieval ablation R0 to R4"></td>
<td width="50%"><img src="docs/images/evaluation-system.png" alt="Agent system S0 to S2 per category"></td>
</tr>
<tr>
<td align="center"><sub><b>Retrieval ablation:</b> chunking, hybrid search, reranking and fine-tuning, one step at a time.</sub></td>
<td align="center"><sub><b>Agent system:</b> prototype (S0) versus agents without (S1) and with reflector (S2).</sub></td>
</tr>
</table>

<img src="docs/images/live-test.png" alt="Live test run against the running system" width="880">

The **live test run** sends one question per category through the running system and reports routing, source retrieval,
refusal behaviour, leaks and latency without needing an LLM judge.

## 🧱 Architecture

```mermaid
flowchart LR
    UI["Streamlit UI<br/>role + preset"] --> M{"Manager agent<br/>rules, then LLM"}
    M -->|internal| R["Retrieval agent<br/>hybrid search, rerank, grader"]
    M -->|tables| D["Data-analysis agent<br/>pandas in a sandbox"]
    M -->|public| W["Web-search agent<br/>SearXNG"]
    R --> G["Generator<br/>Ollama LLM, citations"]
    D --> G
    W --> G
    G --> F{"Reflector<br/>max. 3 runs"}
    F -->|grounded and complete| A["Answer with sources"]
    F -->|rewrite query| R
    F -->|still unsupported| X["Honest refusal"]
```

```mermaid
flowchart LR
    S1["Files<br/>PDF, DOCX, TXT, MD"] --> C
    S2["Tables<br/>CSV, SQLite"] --> C
    S3["Mail<br/>IMAP"] --> C
    S4["Chat<br/>Mattermost"] --> C
    C["Connectors<br/>hash-based sync"] --> K["Chunking<br/>fixed or structure-aware"]
    K --> E["Embeddings<br/>e5 base or fine-tuned"]
    E --> I[("Vector index<br/>FAISS + BM25")]
    I --> RB["RBAC filter<br/>sources.yaml"]
    RB --> RR["Fusion + reranker"]
```

### Agents

| Agent | Responsibility | Technique |
|---|---|---|
| **Manager** | Chooses the route: internal knowledge, data analysis or web | Keyword/regex rules first, LLM classification as fallback |
| **Retrieval** | Finds passages the current role may see and keeps the relevant ones | Dense + BM25, reciprocal-rank fusion, cross-encoder reranking<sup>[RA](#-origins "Taken from rag-arena")</sup>, LLM relevance grader |
| **Data analysis** | Answers questions about CSV and SQLite data | LLM-written pandas/SQL in a layered sandbox; the code is shown to the user |
| **Web search** | Answers public-knowledge questions | Local SearXNG metasearch, results cited with URLs |
| **Generator** | Writes the answer with numbered citations | Local LLM through Ollama |
| **Reflector** | Checks grounding, relevance and completeness; rewrites the query or refuses | Up to three runs, then a controlled refusal |

### Pipeline presets

The same code runs in eight configurations, so every design decision can be measured in isolation.

| Preset | Chunking | Retrieval | Rerank | Embedding | Agents |
|---|---|---|:-:|---|---|
| **R0** | fixed | dense | – | base | – |
| **R1** | structure-aware | dense | – | base | – |
| **R2** | structure-aware | hybrid | – | base | – |
| **R3** | structure-aware | hybrid | ✓ | base | – |
| **R4** | structure-aware | hybrid | ✓ | fine-tuned | – |
| **S0** | fixed | dense (PDF only) | – | base | prototype baseline |
| **S1** | structure-aware | hybrid | ✓ | fine-tuned¹ | manager, retrieval, data, web |
| **S2** | structure-aware | hybrid | ✓ | fine-tuned¹ | S1 plus reflector |

¹ Falls back to the base embedding when the fine-tuned model is not installed (the UI then says so).

## 📊 Results

Measured on the 61-question test set (65 evaluated items including change scenarios) with `llama3.2:3b` as the generator and
`qwen2.5:7b` as the judge. The full data is in [`results/final/`](results/final/).

**Retrieval ablation** (internal questions):

| Preset | Recall@5 | MRR | nDCG@5 | Correct (judge) |
|---|--:|--:|--:|--:|
| R0 fixed chunks, dense | 0.801 | 0.762 | 0.760 | 54.1 % |
| R1 structure-aware chunks | 0.787 | 0.793 | 0.766 | 59.0 % |
| R2 + hybrid (BM25) | 0.773 | 0.769 | 0.750 | 59.0 % |
| R3 + reranker | 0.752 | 0.706 | 0.705 | 62.3 % |
| **R4 + fine-tuned embedding** | **0.816** | 0.738 | 0.746 | **65.6 %** |

**Agent system:** prototype S0 reaches 41.0 % correct answers, S1 39.3 % and S2 36.1 %. The agents add capabilities the baseline
lacks (tables, web, mail and chat, refusals) but, with a 3B model, **do not beat the simple baseline on overall correctness**:
routing accuracy is only 50.8 % and the reflector sometimes rejects acceptable answers. No configuration leaked restricted
content in the test set (0.0 % leak rate; a test set is evidence, not proof).

**Fine-tuning:** on held-out documents, chunk Recall@1 rose from 0.647 to 0.863 (n = 51 synthetic questions, so treat it as a
tendency).

## 🚀 Getting started

### Prerequisites

| Requirement | Notes |
|---|---|
| **Docker** with **Compose v2** | Runs the whole stack |
| **~16 GB RAM, ~25 GB free disk** | Images, models and indexes |
| **NVIDIA GPU** (recommended) | With the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/). Tested on a 6 GB GTX 1660 Super |
| Internet on first run | Downloads the LLM and about 2 GB of embedding and reranker models; afterwards everything runs offline (except web search) |
| [`uv`](https://docs.astral.sh/uv/) and Python 3.11 | Only for local development, tests, evaluation and fine-tuning |

### Installation

```bash
git clone https://github.com/Cl3mi/agentic-rag-lab.git
cd agentic-rag-lab

cp example.env .env                                        # defaults work out of the box
make up                                                    # build and start all services
make seed                                                  # load demo mail, chat messages and documents
docker compose exec app python -m kmu_rag.ingestion.sync   # build the indexes (first run downloads models)
```

Open **http://localhost:8501**. The first answer after a cold start can take a while because the models are loaded.

> **No NVIDIA GPU (for example macOS)?** Before `make up`, run
> `export COMPOSE_FILE=docker-compose.yml:docker-compose.limits.yml:docker-compose.mac.yml`.
> The override removes the GPU reservation and caps CPU and memory. Generation then runs on the CPU and is much slower;
> `LLM_MODEL=llama3.2:3b` is the sensible choice. The Mattermost image is amd64-only and runs emulated on Apple silicon.

Stop the stack with `make down`. GreenMail keeps mail in memory, so after a restart run `make seed` and the sync command again.
More operations notes, including troubleshooting, are in the [runbook](docs/RUNBOOK.md) (German).

### Services

| Service | URL | Purpose |
|---|---|---|
| Knowledge assistant (Streamlit) | http://localhost:8501 | Chat, knowledge base, architecture, evaluation, feedback |
| Arize Phoenix | http://localhost:6006 | Traces of every agent step |
| Roundcube | http://localhost:8082 | Webmail for the demo mailbox (`wissen@electric-inc.local` / `wissen`) |
| Mattermost | http://localhost:8065 | Demo team chat |
| SearXNG | http://localhost:8080 | Local metasearch for the web agent |
| Ollama | http://localhost:11435 | Language models |

All ports are bound to `127.0.0.1` only.

### First steps in the app

1. **Pick a role** in the sidebar: *Mitarbeiter:in (User)* or *Manager:in*.
2. **Ask a question.** Try `How many sick days do employees get per year?` (documents), `Which product category has the highest
   total revenue in the retail sales data?` (table analysis) or `Wie hoch ist der Großglockner?` (web).
3. **Open the details:** sources, agent flow and the decision path show how the answer came about.
4. **Check access control:** as *Manager* ask `What was Electric Inc's total revenue in 2025?`, then switch to *User* and ask
   again. The restricted report is neither cited nor leaked.
5. **Tune the pipeline:** switch on *Expertenmodus* to choose a preset (R0 to S2).
6. **Change knowledge:** upload a file on the *Wissensbasis* page and synchronise, or run
   `make scenario ACTION=apply NAME=pdf-update` (also `mail-correction`, `chat-edit`) and ask the affected question again.
7. **Give feedback** with 👍 / 👎 and review it on the *Feedback* page.
8. **Run the live test** on the *Evaluation* page to see routing, retrieval, refusals and leaks for your current preset.

## 🔧 Configuration

Settings live in `.env` (copy `example.env`). The most important ones:

| Variable | Default | Meaning |
|---|---|---|
| `LLM_MODEL` | `llama3.2:3b` | Generation model, pulled automatically by Ollama |
| `JUDGE_MODEL` | `qwen2.5:7b` | Model for the offline LLM judge<sup>[RA](#-origins "Taken from rag-arena")</sup> |
| `DEFAULT_PRESET` | `S1` | Pipeline used when no preset is chosen (`R0`–`R4`, `S0`–`S2`; the code default is `S2`) |
| `EMBED_MODEL_BASE` | `intfloat/multilingual-e5-base` | Base embedding model |
| `EMBED_MODEL_FINETUNED` | `models/e5-electric-ft` | Fine-tuned model (created by `make finetune`) |
| `RERANKER_MODEL` | `BAAI/bge-reranker-base` | Cross-encoder reranker<sup>[RA](#-origins "Taken from rag-arena")</sup> |
| `SYNC_INTERVAL_S` | `300` | Background synchronisation interval |
| `PHOENIX_COLLECTOR_ENDPOINT` | *(set by Compose)* | Where traces are sent; keep it local |
| `IMAP_*`, `MATTERMOST_*`, `SEARXNG_URL` | demo values | Connector endpoints and credentials |

Access rules are plain YAML in [`sources.yaml`](sources.yaml): the first matching rule wins, otherwise the default applies.

```yaml
default: [manager, user]
rules:
  - match: "file:Report_25.pdf"
    roles: [manager]
  - match: "mail:Management/*"
    roles: [manager]
```

## 🧪 Development

```bash
make install     # create the Python 3.11 environment with uv
make test        # unit tests (no Docker or Ollama needed, about a minute)
make app         # run Streamlit locally against the Docker services
make eval        # full evaluation: R0-R4 and S0-S2, pulls the judge model first
make finetune    # generate pairs, fine-tune the embedding, evaluate, re-index
make eval-smoke  # tiny end-to-end check of the evaluation harness
```

When your shell has LangSmith keys set, prefix local commands so nothing leaves the machine:
`LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false PYTHONPATH=app:. uv run pytest -q`.

<details>
<summary><b>Project structure</b></summary>

```text
app/kmu_rag/
├── agents/        LangGraph nodes: manager, retrieval, data analysis, web search, generator, reflector
├── connectors/    files, CSV, SQLite, IMAP, Mattermost
├── ingestion/     chunking, embeddings, NER, hash-diff sync, uploads, index store
├── retrieval/     BM25, reciprocal-rank fusion, reranker, retrieve()
├── sandbox/       layered, best-effort sandbox for generated pandas/SQL
├── eval/          test set, metrics, LLM judge, harness, live test run, reports
├── finetune/      pair generation, training, evaluation of the embedding model
├── ui/            Streamlit app: chat, knowledge base, architecture, evaluation, feedback
├── access.py      role-based access policy (sources.yaml)
└── answer.py      single entry point used by the UI and the evaluation
seed/              synthetic Electric Inc. data: documents, mails, chat, change scenarios
docker/            service configuration (SearXNG)
results/final/     committed evaluation results, charts and fine-tuning metrics
docs/              runbook, report draft, images
tests/             unit and integration tests (fakes instead of live services)
```

</details>

## 🔐 Security and privacy

- **Local by design.** Model, embeddings, reranker, search and traces run on your machine. External tracing is forced off in
  the containers, and web search goes only through your own SearXNG.
- **Enforced before retrieval.** Restricted sources are filtered out before any text reaches the prompt. Uploads cannot widen
  access, and only managers may delete uploads or see the full synchronisation report.
- **Sandboxed code.** Generated analysis code passes an AST allow-list, runs in an isolated interpreter with restricted
  builtins, an audit hook and resource limits. This is defence in depth, **not** a hardened security boundary.
- **Demo credentials are public.** The values in `example.env` are for local use only. Ports are bound to `127.0.0.1`.

## 🚧 Known limitations

- **No authentication in the UI.** The role is chosen in the sidebar. Put a real identity layer in front before any shared use.
- **Small local models.** With a 3B model the agent system is not more accurate than the baseline overall; routing and the
  reflector are the weak points. A larger model should improve this, but it has not been measured here.
- **Evidence is limited.** 61 test questions, a single run per configuration and a synthetic corpus. The fine-tuning gain is
  measured on 51 synthetic questions.
- **Phoenix has no authentication** and stores prompts and retrieved context, including restricted content.
- **German UI and demo data.** The test set and prompts mix German and English.

## 🔗 Origins

Parts of the evaluation and retrieval design come from [rag-arena](https://github.com/Cl3mi/rag-arena) (formerly *web-rag*), a
SvelteKit/TypeScript lab for comparing RAG pipelines over a website. This project is a separate Python implementation; nothing
is imported from it. Items marked <sup>[RA](#-origins "Taken from rag-arena")</sup> fall into two groups:

| Functionality | Relation to rag-arena |
|---|---|
| **LLM judge** (groundedness, hallucination, answerable-from-context, `qwen2.5:7b`) | **Adapted.** The prompt and the handling of unanswerable questions are ported from `judge.ts`. This project adds a reference answer and a correctness score. |
| **Three-call majority vote** and an explicit Ollama context window for judge calls | **Adapted** from the same judge, so long prompts are not silently truncated. |
| **Retrieval metrics** (Recall@K, MRR, nDCG) | **Same metric set**, reimplemented in Python; reported per configuration. |
| **Hybrid retrieval** (BM25 + dense) | **Same idea.** rag-arena weights the two scores; this project fuses the rankings with reciprocal-rank fusion. |
| **Cross-encoder reranker** (`bge-reranker-base`) | **Same model and optional step**, wired into the retrieval pipeline here. |
| **Thumbs-up/down feedback** on answers | **Same idea**; stored as local JSON lines and reviewed on the *Feedback* page. |
| **Side-by-side comparison** of pipeline variants | **Same idea**, applied to the presets R0 to S2 instead of three indexing strategies. |

Everything else is specific to this project: the agent graph, role-based access control, the connectors, incremental
synchronisation, the sandboxed data analysis, the reflector and the embedding fine-tuning. rag-arena features that are not
part of this project include web crawling, failure-type classification, the embeddable chat widget and partner comparison.

## 📚 Documentation

| Document | Content |
|---|---|
| [`docs/RUNBOOK.md`](docs/RUNBOOK.md) | Setup, demo script, operations and troubleshooting (German) |
| [`docs/Endbericht_Entwurf.md`](docs/Endbericht_Entwurf.md) | Project report draft with methodology and results (German) |
| [`results/final/`](results/final/) | Evaluation rows, judgments, tables and charts |
| [`docs/superpowers/specs/`](docs/superpowers/specs/) | Design specifications |

## 🤝 Contributing

Issues and pull requests are welcome. Please run `make test` before submitting and keep new behaviour covered by tests
(the suite uses fakes, so it needs neither Docker nor a model).

## 📄 License

[MIT](LICENSE) © 2026 Cl3mi. Preset S0 reproduces the behaviour of the earlier prototype as a baseline. The project builds on
[LangGraph](https://github.com/langchain-ai/langgraph), [Ollama](https://ollama.com),
[sentence-transformers](https://www.sbert.net), [FAISS](https://github.com/facebookresearch/faiss),
[spaCy](https://spacy.io), [Streamlit](https://streamlit.io), [SearXNG](https://github.com/searxng/searxng),
[Arize Phoenix](https://github.com/Arize-ai/phoenix), [GreenMail](https://greenmail-mail-test.github.io/greenmail/),
[Roundcube](https://roundcube.net) and [Mattermost](https://mattermost.com).
