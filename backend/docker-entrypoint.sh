#!/bin/sh
set -e

echo "Initializing PostgreSQL schema and pgvector..."
python -m backend.database.init_db

echo "Seeding synthetic employee data (idempotent)..."
python -m backend.database.seed

echo "Ingesting HR and IT policy documents (idempotent)..."
python -m backend.rag.ingestion

echo "Starting FastAPI backend..."
exec uvicorn backend.main:app --host 0.0.0.0 --port 8000
