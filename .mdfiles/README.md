# DocForge AI

A full‑stack MERN application with a Python FastAPI AI microservice for generating documentation from code and datasets.

## Overview

* **Frontend** – React + Vite + Tailwind CSS
* **Backend** – Node.js + Express + MongoDB (Mongoose)
* **AI Service** – FastAPI + HuggingFace `google/flan‑t5‑base`
* **Containerised** – Docker Compose (client, server, ai‑service, mongodb)

The repo follows a monorepo layout described in the project spec.

## Quick Start

```bash
# Clone repository
git clone <repo-url>
cd docforge-ai

# Install dependencies
npm install            # installs root dev tools (optional)
cd client && npm i && cd ..
cd server && npm i && cd ..
cd ai-service && pip install -r requirements.txt && cd ..

# Run locally (Docker)
docker compose up --build
```

The application will be available at `http://localhost:5173` (frontend) and the API at `http://localhost:5000`.

## License

MIT
