# WorkMate AI – Agentic HR & IT Helpdesk Assistant

WorkMate AI is a full-stack, agentic HR and IT helpdesk assistant built with **FastAPI**, **LangGraph**, **PostgreSQL (`pgvector`)**, **FastMCP**, **Groq**, **ElevenLabs**, **Monday.com GraphQL**, and **React + TypeScript**.

It answers HR and IT policy questions using Retrieval-Augmented Generation (RAG) with source citations, queries employee-specific leave and profile records via a scoped **FastMCP** server, enforces multi-layered security guardrails, supports voice input/output, and creates real IT support tickets in **Monday.com** after explicit user confirmation.

---

## System Architecture

```mermaid
flowchart LR
    UI["React + Vite + TypeScript UI"] -->|"REST / Voice / X-Demo-Session-Token"| API["FastAPI Backend"]
    API -->|"POST /api/v1/voice/transcribe"| STT["Groq Whisper STT"]
    API -->|"POST /api/v1/voice/synthesize"| TTS["ElevenLabs TTS"]
    API -->|"POST /api/v1/chat"| IG["Input Guardrails\n(Validation, Injection, PII, Domain)"]
    IG -->|"Blocked"| OG["Output Guardrails & PII Redaction"]
    IG -->|"Allowed"| LG["LangGraph StateGraph\n(Classifier + MemorySaver)"]
    LG -->|"HR / IT Policy"| RAG["RAG Pipeline\n(all-MiniLM-L6-v2 + pgvector + Groq)"]
    LG -->|"Employee Query / Ticket"| MCP["FastMCP Server\n(Scoped by Demo Session Token)"]
    MCP -->|"Read-Only HR"| PG[("PostgreSQL 16 + pgvector")]
    RAG -->|"Cosine Similarity"| PG
    MCP -->|"create_ticket / get_my_tickets"| MON["Monday.com GraphQL API"]
    RAG --> OG
    MCP --> OG
    OG --> UI
```

---

## Key Features & Technology Stack

| Layer | Technologies & Capabilities |
| :--- | :--- |
| **Backend API** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2, HTTPX |
| **Agent Orchestration** | LangGraph (`StateGraph`, conditional routing, `MemorySaver` per `conversation_id`) |
| **LLM & Embeddings** | Groq (`openai/gpt-oss-120b`), local `sentence-transformers/all-MiniLM-L6-v2` (384-dim) |
| **Database & Vector Store** | PostgreSQL 16 + `pgvector` (`Vector(384)`), SQLAlchemy 2.x async (`asyncpg`) |
| **MCP Server** | `FastMCP` (SSE) exposing 7 scoped tools (employee HR + Monday.com tickets) |
| **Ticketing** | Real **Monday.com** GraphQL API (`create_item`, `items_page_by_column_values`, `create_update`) |
| **Voice** | Groq Whisper (`whisper-large-v3-turbo`) STT + ElevenLabs (`eleven_multilingual_v2`) TTS + Browser fallback |
| **Security Guardrails** | Input validation, deterministic prompt-injection blocking, PII detection/redaction, HR/IT domain gate, untrusted RAG chunk sanitization, output validation, audit logging |
| **Frontend** | React 19, TypeScript, Vite, Tailwind CSS v4, Lucide Icons, Vitest |
| **Infrastructure** | Docker, Docker Compose |

---

## Prerequisites

- **Python 3.11+**
- **Node.js 20+** and **npm**
- **Docker Desktop** (for PostgreSQL + `pgvector` or full-stack Docker Compose)
- **API Keys** (stored in `.env`, never committed):
  - `GROQ_API_KEY` *(Required for LLM & Whisper STT)*
  - `MONDAY_API_TOKEN` & `MONDAY_BOARD_ID` *(Required for real Monday.com tickets)*
  - `ELEVENLABS_API_KEY` & `ELEVENLABS_VOICE_ID` *(Optional; falls back to browser TTS if omitted)*

---

## Environment Setup

Copy `.env.example` to `.env` at the repository root and `frontend/.env.example` to `frontend/.env`:

```powershell
cp .env.example .env
cp frontend/.env.example frontend/.env
```

See [.env.example](file:///d:/WorkMate-AI/.env.example) for `[REQUIRED]` vs `[OPTIONAL]` variables.

---

## Option A: Run Locally (Recommended for Development)

### 1. Start PostgreSQL + pgvector

```powershell
docker compose up -d postgres
```

### 2. Install Python Dependencies & Initialize Database

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt

python -m backend.database.init_db
python -m backend.database.seed
python -m backend.rag.ingestion
python -m backend.database.check_connection
```

### 3. Start FastMCP, FastAPI, and React Frontend

```powershell
# Terminal 1: FastMCP Server (http://localhost:8001/sse)
python -m backend.mcp_server.server

# Terminal 2: FastAPI Backend (http://127.0.0.1:8000, Swagger at /docs)
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000

# Terminal 3: React Frontend (http://127.0.0.1:5173)
cd frontend
npm install
npm run dev
```

---

## Option B: Run Full Stack with Docker Compose

Ensure `.env` is populated at the repository root, then run:

```powershell
docker compose up --build -d
```

Services started:
- `postgres` (`pgvector/pgvector:pg16`, bound to `127.0.0.1:5432` with persistent `pgdata` volume)
- `mcp_server` (FastMCP on `127.0.0.1:8001`)
- `backend` (auto-runs `init_db`, `seed`, and `ingestion` idempotently, then serves FastAPI on port `8000`)
- `frontend` (Nginx serving built React app on port `5173`)

Check logs or stop services:

```powershell
docker compose logs -f backend
docker compose down
```

---

## Monday.com Board Configuration

WorkMate AI integrates with Monday.com (`https://api.monday.com/v2`, `API-Version: 2024-10`) as the real IT ticket backend:
- Configure `MONDAY_API_TOKEN` and `MONDAY_BOARD_ID` in `.env`.
- Board columns mapped by `backend/integrations/monday_client.py`:
  - `name` (`Name` — ticket title)
  - `project_status` (`Status` — `Not Started`, `Working on it`, `Done`, `Stuck`)
  - `priority` (`Priority` — `Low`, `Medium`, `High`)
  - `text` (`Notes` — description)
  - `text_mma72nt8` (`Employee ID` — enforces per-employee ownership)
  - `text_mma74s3b` (`Category` — `Hardware`, `Software`, `Network`, `Access`, `Security`, `Other`)
  - `text_mma7ayep` (`Request Ref` — unique reference preventing duplicate creation)

---

## Example Workflows

1. **HR Policy Q&A**: *"What is the casual leave policy?"* -> Guardrails pass -> RAG (`pgvector` `HR` filter) -> Grounded answer with `leave_policy.txt` citations.
2. **Employee-Specific Lookup**: Select `demo-session-e101` (`X-Demo-Session-Token`) and ask *"How many casual leaves do I have remaining?"* -> FastMCP `get_leave_balance_by_type` -> `8` days (`E101` isolated from `E102`).
3. **IT Ticket Creation (Confirmation Required)**: *"My laptop is not starting. Please raise an IT ticket."* -> Agent displays **Ticket Preview** -> Click **Confirm Ticket** (or type `Confirm`) -> FastMCP `create_ticket` -> Real Monday.com item ID & link returned, visible under **My Tickets**.
4. **Voice Exchange**: Click **Mic** -> Record -> Groq Whisper transcribes into editable input -> Review & **Send** (all guardrails apply) -> Click **Listen** -> ElevenLabs Sarah voice speaks the answer.

---

## Testing Commands

```powershell
# Backend deterministic suite (unit + PostgreSQL/pgvector/FastMCP integration; mocks Groq/Monday/ElevenLabs)
.\.venv\Scripts\python.exe -m pytest -v

# Backend isolated unit tests only (no DB required)
.\.venv\Scripts\python.exe -m pytest -m "not integration" -v

# Optional manual live smoke tests (excluded from default runs)
.\.venv\Scripts\python.exe -m pytest -m live_groq -v
$env:ENABLE_REAL_MONDAY_SMOKE="1"; .\.venv\Scripts\python.exe -m pytest -m live_monday -v

# Frontend checks
cd frontend
npm run typecheck
npm test
npm run build
```

---

## Security & Free-Tier Limitations

- **Demo Authentication Only**: `X-Demo-Session-Token` (`demo-session-e101`–`demo-session-e105`) is strictly for local demonstration and **must be replaced by OAuth2/OIDC/JWT authentication** before production deployment.
- **Pattern-Based Guardrails**: Deterministic prompt-injection rules catch known adversarial structures but cannot guarantee blocking every novel jailbreak; they complement least-privilege tool scoping (`employee_id` never exposed as an LLM/API parameter).
- **Free-Tier Quotas**: Groq LLM/Whisper and ElevenLabs free tiers enforce rate and monthly character limits; the UI falls back to browser speech APIs if ElevenLabs or Groq Whisper is unavailable.
