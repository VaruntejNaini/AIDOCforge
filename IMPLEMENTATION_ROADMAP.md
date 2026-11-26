# DocForge AI — Implementation Roadmap

This roadmap outlines the phased migration and implementation plan to evolve DocForge AI from initial prototypes and legacy standalone workers into the production-ready Architecture v2 (React + Express + BullMQ + FastAPI + Hosted Multi-LLM failover).

---

## Phase 0: Repository Baseline and Validation

- [ ] **Task 0.1: Repository Structure Audit**
  - Verify clean separation of directories: `client/`, `server/`, `ai-service/`.
  - Validate `.gitignore` across directories to guarantee no `.env`, local uploads, or build artifacts are checked in.
- [ ] **Task 0.2: Dependency & Runtime Verification**
  - Verify Node.js (v18+) and TypeScript compiler configuration in `server/`.
  - Verify Python 3.10+ runtime and virtual environment configuration in `ai-service/`.
  - Verify Docker and Docker Compose environment availability.
- [ ] **Task 0.3: Baseline Infrastructure Health**
  - Validate local or cloud MongoDB Atlas connectivity.
  - Validate local or containerized Redis connectivity (`redis-cli ping`).
  - Document any breaking discrepancies between `docker-compose.yml` and project configuration.

---

## Phase 1: LLM Provider Infrastructure

- [ ] **Task 1.1: Core Provider Abstraction Layer**
  - Implement `BaseLLMAdapter` abstract base class in `ai-service/app/services/llm/base.py` with standard async `generate()` and `health_check()` contracts.
  - Implement standardized response data model (`LLMResponse` containing `content`, `model_name`, `provider`, `token_usage`, `latency_ms`).
- [ ] **Task 1.2: Hosted Provider Adapters**
  - Implement **Tier 1 (Groq)** adapter using official Groq client / `httpx` targeting `llama-3.3-70b-versatile`.
  - Implement **Tier 2 (Google Gemini)** adapter using official Google GenAI SDK targeting `gemini-2.0-flash`.
  - Implement **Tier 3 (xAI Grok)** adapter using OpenAI-compatible API format targeting `grok-2`.
- [ ] **Task 1.3: Failover Engine & Circuit Breaker**
  - Implement `LLMProviderManager` orchestrator class executing the prioritized chain: `Groq -> Gemini -> Grok`.
  - Add error classifier detecting rate limits (429), timeouts, and service unavailability (5xx).
  - Implement exponential backoff with jitter and per-provider circuit breaker state management.
  - Write isolated unit tests with mock responses to verify failover sequencing and fallback triggering.

---

## Phase 2: Original Colab Functionality Migration

- [ ] **Task 2.1: Dataset / CSV Processing Engine**
  - Port exploratory data analysis algorithms from the original prototype into `ai-service/app/services/data_processing/csv_processor.py`.
  - Use Pandas to parse untrusted CSV streams safely:
    - Extract column headers, data types, missing value ratios, and cardinality.
    - Generate statistical summaries (numeric distributions, categorical frequencies).
    - Cap row inspection to prevent memory exhaustion on oversized files.
- [ ] **Task 2.2: Source Code Chunking & Parsing**
  - Implement `CodeParser` in `ai-service/app/services/data_processing/code_chunker.py`.
  - Enforce **untrusted passive text isolation**: process code with regex or AST parsing, never dynamic import or execution.
  - Support syntax-aware chunking for Python, TypeScript/JavaScript, and common languages with chunk overlapping.
- [ ] **Task 2.3: Prompt Engineering & Markdown Template Engine**
  - Translate Colab prompt templates into structured Jinja2 or formatted string templates.
  - Support multiple documentation output modes: Architecture Overviews, API Reference Specs, Data Dictionary, and Component Walkthroughs.
  - Inject strict prompt guardrails against prompt injection from user-uploaded code.

---

## Phase 3: FastAPI Microservice

- [ ] **Task 3.1: Service Framework & Architecture**
  - Modernize `ai-service/app/main.py` using FastAPI lifespan handlers (`@asynccontextmanager`).
  - Configure CORS middleware, request timeout middlewares, and structured logging.
  - Implement internal authentication middleware validating `X-Internal-Service-Key`.
- [ ] **Task 3.2: Generation Endpoints**
  - Implement `POST /api/v1/generate/documentation` accepting code/CSV chunks, documentation type, and prompt controls.
  - Implement `POST /api/v1/analyze/csv` for standalone data summary extraction.
  - Implement `GET /health` reporting overall service status and active LLM provider health.
- [ ] **Task 3.3: Containerization & Dockerfile**
  - Update `ai-service/Dockerfile` with slim multi-stage Python build, non-root user execution, and production `uvicorn` runner.

---

## Phase 4: Express, BullMQ and MongoDB Integration

- [ ] **Task 4.1: Database Schemas & Models**
  - Review and align Mongoose models in `server/src/models/`:
    - `User`: Authentication, roles, password hashes.
    - `Project`: Organization container for documentation files and jobs.
    - `UploadedFile`: File metadata, storage key, SHA-256 hash, and MIME type.
    - `GenerationJob`: Job ID, BullMQ task ID, status (`pending`, `processing`, `completed`, `failed`), error logs.
    - `Document` & `DocumentVersion`: Generated markdown contents and revision history.
- [ ] **Task 4.2: Express REST API & Middleware**
  - Implement routes for auth, project CRUD, and file upload endpoints.
  - Enforce authentication via JWT middleware (`authMiddleware.ts`).
  - Configure `multer` upload handler enforcing whitelisted extensions and file size limits (`MAX_FILE_SIZE_MB`).
  - Implement storage abstraction (`storageService.ts`) for local disk and future S3 persistence.
- [ ] **Task 4.3: BullMQ Queue & Worker Migration**
  - Refactor `server/src/worker/generationWorker.ts`:
    - Deprecate direct legacy external API calls from the worker.
    - Connect worker to dispatch payloads to `FastAPI` endpoint (`http://ai-service:8000/api/v1/generate/documentation`).
    - Handle job lifecycle states: update MongoDB record upon initiation, progress, completion, or failure.
  - Implement Redis queue connection retry logic and worker concurrency controls.

---

## Phase 5: React Frontend and Uploads

- [ ] **Task 5.1: API Service Layer**
  - Configure Axios client in `client/src/services/api.ts` with base URL from `VITE_API_URL` and JWT bearer token interceptor.
  - Implement typed service methods for projects, files, and generation job tracking.
- [ ] **Task 5.2: Project Workspace & File Uploader**
  - Build `FileUploader.tsx` supporting drag-and-drop file ingestion, file type validation, and upload progress feedback.
  - Build `ProjectWorkspace.tsx` displaying uploaded source files, CSV datasets, and generation options.
- [ ] **Task 5.3: Generation Panel & Job Status Polling**
  - Build `GenerationPanel.tsx` allowing users to select documentation styles and trigger jobs.
  - Implement polling hook (`useGenerationStatus`) polling `GET /api/generations/:jobId` every 3-5s with spinner / progress bar.
- [ ] **Task 5.4: Document Viewer & Editor**
  - Build `DocumentViewer.tsx` rendering generated Markdown with syntax highlighting and table formatting.
  - Add document export capabilities (Download Markdown, copy to clipboard).

---

## Phase 6: Production Deployment and Testing

- [ ] **Task 6.1: End-to-End Integration Testing**
  - Test complete user workflow: User register/login -> Project creation -> Source/CSV upload -> Queue job -> FastAPI failover handling -> MongoDB persistence -> Frontend viewing.
  - Run chaos testing on LLM providers: verify seamless fallback from Groq to Gemini when Groq API key is invalidated or rate-limited.
- [ ] **Task 6.2: Security Hardening**
  - Verify untrusted code safety: submit exploit/malicious payload code files and verify they are treated strictly as text.
  - Validate JWT expiration, rate limiting thresholds, and API payload sanitization.
- [ ] **Task 6.3: Production Docker Compose & Environment Parity**
  - Update `docker-compose.yml` to include `redis` service, correct environment bindings, health checks, and service dependency ordering (`depends_on` with health conditions).
  - Prepare staging configuration guidelines for managed MongoDB Atlas and hosted Redis.
