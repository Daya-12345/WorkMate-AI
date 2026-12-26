# WorkMate AI – Project Implementation Plan

This document outlines the phased implementation roadmap and module dependencies for **WorkMate AI – Agentic HR & IT Helpdesk Assistant**.

---

## Implementation Stages

### Stage 1: Project Initialization & Architecture *(Current Stage)*
- Establish modular folder structure separating backend, agent, RAG, MCP server, database, guardrails, voice, frontend, tests, and documentation.
- Set up `requirements.txt`, `.env.example`, `.gitignore`, `docker-compose.yml`, `README.md`, and `PROJECT_PLAN.md`.

### Stage 2: Database & Synthetic Seed Data (`backend/database/`, `data/seed/`)
- **Dependencies:** Stage 1, PostgreSQL + `pgvector` container.
- **Deliverables:**
  - Database connection management and SQLAlchemy/asyncpg models for `employees`, `leave_balances`, `it_tickets` (mock), and `policy_embeddings`.
  - `pgvector` extension initialization script.
  - Synthetic employee dataset (no real PII) and automated seeding script.

### Stage 3: Security Guardrails (`backend/guardrails/`)
- **Dependencies:** Stage 1, `backend/core/`.
- **Deliverables:**
  - **Prompt Injection Detector:** Heuristic/classifier-based check for instruction-override attempts.
  - **PII Detector & Redactor:** Regex/NER-based masking for emails, phone numbers, SSNs, or employee IDs where appropriate.
  - **Domain Topic Filter:** Ensures queries stay within HR and IT helpdesk scope.

### Stage 4: RAG Pipeline (`backend/rag/`, `data/policies/`)
- **Dependencies:** Stage 2 (`pgvector` database).
- **Deliverables:**
  - Sample HR & IT policy documents in `data/policies/`.
  - Document loader, text splitter, embedding generator, and `pgvector` ingestion pipeline.
  - Retriever returning ranked chunks with source document metadata for inline citations.

### Stage 5: MCP Server Integration (`backend/mcp_server/`)
- **Dependencies:** Stage 2 (PostgreSQL employee/leave tables).
- **Deliverables:**
  - `FastMCP` server exposing read-only tools:
    - `get_employee_details(employee_id)`
    - `get_leave_balance(employee_id)`
  - MCP client wrapper for use by the LangGraph agent.

### Stage 6: Agentic Orchestration & Mock IT Tool (`backend/agent/`, `backend/tools/`)
- **Dependencies:** Stage 3 (Guardrails), Stage 4 (RAG), Stage 5 (MCP).
- **Deliverables:**
  - Mock IT support ticket tool (`create_it_ticket`) in `backend/tools/`.
  - `LangGraph` state machine routing user queries through:
    1. Input guardrails
    2. Intent classification & tool/RAG/MCP selection
    3. Response synthesis with source citations
    4. Output guardrails (PII redaction)

### Stage 7: Backend API & Voice Processing (`backend/api/`, `backend/voice/`)
- **Dependencies:** Stage 6 (LangGraph Agent).
- **Deliverables:**
  - FastAPI REST endpoints (`/health`, `/chat`, `/voice/transcribe`, `/voice/synthesize`, `/tickets`).
  - Whisper-based Speech-to-Text (`STT`) adapter.
  - Configurable Text-to-Speech (`TTS`) provider interface (e.g., OpenAI TTS, Edge/local fallback).

### Stage 8: Frontend Application (`frontend/`)
- **Dependencies:** Stage 7 (FastAPI API).
- **Deliverables:**
  - React + Vite + TypeScript UI with chat interface, source citation cards, microphone recording for Whisper STT, and audio playback for TTS.

### Stage 9: Testing, Evaluation & Containerization (`tests/`, `docker-compose.yml`)
- **Dependencies:** Stages 2–8.
- **Deliverables:**
  - Unit and integration tests in `tests/unit/` and `tests/integration/`.
  - 10-question evaluation suite in `tests/eval/` (including >=2 prompt injection tests and >=1 unanswerable question).
  - Full `docker-compose.yml` verification for backend, PostgreSQL (`pgvector`), MCP server, and frontend.

---

## Module Dependency Graph

```mermaid
flowchart TD
    S1["Stage 1: Project Setup & Core Config"] --> S2["Stage 2: Database & pgvector"]
    S1 --> S3["Stage 3: Security Guardrails"]
    S2 --> S4["Stage 4: RAG Pipeline"]
    S2 --> S5["Stage 5: FastMCP Server"]
    S3 --> S6["Stage 6: LangGraph Agent & Mock IT Tool"]
    S4 --> S6
    S5 --> S6
    S6 --> S7["Stage 7: FastAPI & Voice (Whisper/TTS)"]
    S7 --> S8["Stage 8: React + Vite + TS Frontend"]
    S7 --> S9["Stage 9: Tests & 10-Question Eval"]
    S8 --> S9
```
