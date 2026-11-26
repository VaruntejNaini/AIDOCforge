# DocForge AI — Architecture Specification (v2.0)

## 1. System Architecture & Component Responsibilities

DocForge AI is an asynchronous, AI-powered documentation generation platform designed to transform source code, structured datasets (CSV), and architectural context into comprehensive technical documentation.

```
+---------------------------------------------------------------------------------------+
|                                    Client Layer                                       |
|                             React (Vite) + Tailwind CSS                              |
|                          (Interactive UI, Document Editor)                           |
+-------------------------------------------+-------------------------------------------+
                                            |
                                HTTP / REST (JWT Bearer)
                                            |
                                            v
+---------------------------------------------------------------------------------------+
|                                  API Gateway & Backend                                |
|                                Node.js + Express (TypeScript)                         |
|  - Auth & Projects / Metadata      - Rate Limiting & Validation   - File Upload Proxy |
|  - Job Dispatcher & Queue Enqueue  - Persistence Orchestration    - Polling Status    |
+--------------------+--------------------------------------+---------------------------+
                     |                                      |
       Job Payload   | Enqueue                              | Mongoose / Drivers
                     v                                      v
+----------------------------+             +--------------------------------------------+
|         Job Queue          |             |                 Persistence                |
|        Redis (BullMQ)      |             |              MongoDB Atlas                 |
+--------------------+-------+             |  - Users            - Projects             |
                     |                     |  - UploadedFiles    - GenerationJobs       |
       Pulls Task    |                     |  - Documents        - DocumentVersions     |
                     v                     +--------------------------------------------+
+----------------------------+                              ^
|       Worker Process       |                              |
|   generationWorker.ts      |                              |
|   (Node.js / TypeScript)   |------------------------------+
+--------------------+-------+        Updates Job Status & Persists Result
                     |
       HTTP POST /api/v1/generate (Internal Service Call)
                     |
                     v
+---------------------------------------------------------------------------------------+
|                                Python AI Microservice                                 |
|                                    FastAPI + Uvicorn                                  |
|  - CSV Parsing & Summaries (Pandas)           - Code Chunking & AST/Regex Extraction  |
|  - Prompt Assembly & Templates               - Untrusted Text Sanitization / Escaping |
|  - Multi-Provider Adapter Engine              - Automatic Failover Orchestration      |
+--------------------+-----------------------------+------------------------------------+
                     |                             |
      1. Primary     |              2. Secondary   |               3. Tertiary
                     v                             v                             v
           +------------------+          +-------------------+         +------------------+
           |    Groq Cloud    |          |   Google Gemini   |         |     xAI Grok     |
           | (Llama 3.3 70B)  |          | (Gemini 2.5/Flash)|         |     (Grok 2)     |
           +------------------+          +-------------------+         +------------------+
```

### Component Responsibilities

1. **Frontend (`client/` - React + Vite + Tailwind CSS)**:
   - Provides workspace UI for authentication, project management, file uploads, prompt configuration, and interactive document editing.
   - **Boundary Enforcement**: Communicates **strictly and exclusively** with the Node.js/Express API gateway. Never accesses Redis, MongoDB, the Python FastAPI service, or external LLM provider APIs directly.
   - Tracks asynchronous job progression via polling (`/api/generations/:jobId`).

2. **Backend API (`server/src/` - Node.js + Express + TypeScript)**:
   - Enforces user authentication (JWT validation) and tenant authorization.
   - Validates incoming requests and metadata using Zod schemas.
   - Handles multi-part file uploads, enforcing file size limits and extension whitelisting. Stores upload metadata in MongoDB.
   - Dispatches document generation jobs to the Redis BullMQ queue (`generationQueue`).
   - Exposes job status and document retrieval endpoints for the frontend.

3. **Background Worker (`server/src/worker/generationWorker.ts` - BullMQ)**:
   - Consumes jobs from `generationQueue`.
   - Fetches file content/context from storage and constructs the generation payload.
   - Issues internal HTTP requests to the Python AI microservice (`ai-service:8000`).
   - Receives final synthesized documentation and persists results to MongoDB (`Document`, `DocumentVersion`, `GenerationJob`).
   - Updates job statuses (`pending` -> `processing` -> `completed` / `failed`).

4. **AI Microservice (`ai-service/app/` - Python + FastAPI)**:
   - High-performance, stateless processing engine for data extraction and AI orchestration.
   - Ingests file contents and context strictly as untrusted text.
   - Processes tabular datasets (CSV) using Pandas to compute statistical summaries, schemas, and column metrics.
   - Chunks source code files (Python, TypeScript, JavaScript, Go, etc.) using language-aware sliding windows or AST parsers.
   - Constructs engineered prompts incorporating domain instructions and structural guidelines.
   - Routes requests through the LLM Provider Abstraction layer with automated failover across hosted providers.

5. **Persistence & Caching**:
   - **MongoDB Atlas**: Primary database storing users, projects, file metadata, generation jobs, generated documentation, and revision versions.
   - **Redis**: In-memory broker backing BullMQ job queues, concurrency locks, and job states.

---

## 2. Request and Generation Data Flow

### Step-by-Step Generation Lifecycle

```
[User Browser]           [Express API]         [BullMQ / Redis]        [Worker]          [FastAPI AI]         [LLM Provider]        [MongoDB Atlas]
      |                        |                      |                   |                    |                     |                     |
      | 1. POST /generations   |                      |                   |                    |                     |                     |
      |----------------------->|                      |                   |                    |                     |                     |
      |                        | 2. Create Job Record |                   |                    |                     |                     |
      |                        |---------------------------------------------------------------------------------------------------------->|
      |                        |                      |                   |                    |                     |  (status: pending)  |
      |                        | 3. Add to Queue      |                   |                    |                     |                     |
      |                        |--------------------->|                   |                    |                     |                     |
      | 4. Return { jobId }    |                      |                   |                    |                     |                     |
      |<-----------------------|                      |                   |                    |                     |                     |
      |                        |                      | 5. Pop Next Job   |                    |                     |                     |
      |                        |                      |------------------>|                    |                     |                     |
      |                        |                      |                   | 6. Update Status   |                     |                     |
      |                        |                      |                   |---------------------------------------------------------------->|
      |                        |                      |                   |                    |                     | (status: processing)|
      |                        |                      |                   | 7. POST /generate  |                     |                     |
      |                        |                      |                   |------------------->|                     |                     |
      |                        |                      |                   |                    | 8. Chunk & Extract  |                     |
      |                        |                      |                   |                    |    (Pandas / Code)  |                     |
      |                        |                      |                   |                    | 9. Call Provider    |                     |
      |                        |                      |                   |                    |-------------------->|                     |
      |                        |                      |                   |                    |    (Try Groq...)    |                     |
      |                        |                      |                   |                    |    (Failover if err)|                     |
      |                        |                      |                   |                    |<--------------------|                     |
      |                        |                      |                   | 10. Return Doc     |                     |                     |
      |                        |                      |                   |<-------------------|                     |                     |
      |                        |                      |                   | 11. Save Document & Set Completed        |                     |
      |                        |                      |                   |---------------------------------------------------------------->|
      | 12. Poll /status/:id   |                      |                   |                    |                     | (status: completed) |
      |----------------------->|                      |                   |                    |                     |                     |
      | 13. Return Finished Doc|                      |                   |                    |                     |                     |
      |<-----------------------|                      |                   |                    |                     |                     |
```

1. **Submission**: User configures documentation options (target audience, depth, included files) in the client and clicks "Generate Documentation".
2. **Ingestion & Queuing**: Express API validates JWT and request body, writes a `GenerationJob` document with status `pending` to MongoDB, adds `{ jobId, projectId, userId, fileIds, options }` to BullMQ, and immediately returns `{ jobId, status: "pending" }`.
3. **Queue Processing**: A `generationWorker` instance picks up the job, sets job status to `processing`, retrieves associated file buffers or text contents, and invokes the Python AI microservice at `POST /api/v1/generate`.
4. **Data Preparation**: FastAPI sanitizes inputs, analyzes CSV tables via Pandas, segments code chunks, and constructs the LLM prompts.
5. **Model Invocation & Failover**: The adapter chain attempts completion with Groq. If rate-limited or unavailable, it transparently fails over to Google Gemini, and then xAI Grok.
6. **Persistence**: FastAPI returns structured markdown. The worker writes the output to `Document` and `DocumentVersion` collections in MongoDB, then transitions `GenerationJob` to `completed`.
7. **Polling / Delivery**: Client polls `GET /api/generations/:jobId` every 3 seconds until status is `completed`, then transitions UI to the markdown document view.

---

## 3. Provider Abstraction and Failover Strategy

### Provider Hierarchy
DocForge AI utilizes a resilient multi-tier fallback architecture:
1. **Tier 1 (Primary)**: **Groq** (`llama-3.3-70b-versatile` or `mixtral-8x7b-32768`)
   - Selected for ultra-low latency inference, high throughput, and cost-efficiency.
2. **Tier 2 (Secondary Failover)**: **Google Gemini** (`gemini-2.0-flash` or `gemini-1.5-pro`)
   - Selected for large context window capacity, multimodal support, and reliable availability.
3. **Tier 3 (Tertiary Failover)**: **xAI Grok** (`grok-2` or `grok-beta`)
   - Selected as an independent, high-reasoning tertiary fallback.

### Interface & Class Hierarchy (Python FastAPI)

```
                       +-------------------------+
                       |      BaseLLMAdapter     |
                       |       (Abstract)        |
                       +-------------------------+
                       | + generate(prompt, cfg) |
                       | + check_health()        |
                       +-------------------------+
                                    ^
         +--------------------------+--------------------------+
         |                          |                          |
+------------------+       +-------------------+      +------------------+
|   GroqAdapter    |       |   GeminiAdapter   |      |    GrokAdapter   |
+------------------+       +-------------------+      +------------------+
| - groq SDK / httpx       | - google-genai /  |      | - openai-compatible
| - model: llama-3.3       |   google-generative|      |   httpx client
+------------------+       +-------------------+      +------------------+
                                    ^
                                    | manages
                       +-------------------------+
                       |    LLMProviderManager   |
                       |  (Failover Controller)  |
                       +-------------------------+
                       | + generate_with_failover|
                       | + get_active_providers()|
                       +-------------------------+
```

### Failover Trigger Conditions
Failover is triggered automatically upon encountering:
- **HTTP 429**: Rate limit / Quota exceeded.
- **HTTP 500, 502, 503, 504**: Provider infrastructure downtime or service unavailable.
- **Connection Timeouts**: Gateway or socket timeout (configurable: default 30s connect, 90s read).
- **Authentication Failures (Configuration error)**: If a provider key is expired or unconfigured at boot, it is skipped in the active chain.

### Circuit Breaker & Retry Mechanics
- **Exponential Backoff**: Up to 2 retries per individual provider for transient network blips (503/network drop) with jitter (`wait = 2^attempt + random(0, 1)`).
- **Circuit Breaker**: When a provider fails 3 consecutive times within a 2-minute rolling window, trip circuit to `OPEN` for 5 minutes, routing requests immediately to the next available tier without burning latency.
- **Context Degradation Safety**: If primary token context window is smaller than input size, the manager can route directly to Tier 2 (Gemini) which accommodates larger context windows.

---

## 4. Security & Authentication Boundaries

### Trust Boundaries
```
[ Untrusted Client ]
       |
=== BOUNDARY 1: External Internet / SSL Termination ===
       |
[ Express API Gateway (Node.js) ] <--- Validates JWT, Sanitizes Uploads, Enforces Limits
       |
=== BOUNDARY 2: Internal VPC / Private Network ===
       |
[ BullMQ / Redis ] <---> [ Worker Process ]
                               |
                        [ FastAPI AI Service ]
                               |
=== BOUNDARY 3: Outbound Egress / TLS 1.3 with API Key Headers ===
                               |
                  [ External Hosted LLM APIs ]
```

### Core Security Principles

1. **Untrusted Code Execution Prohibition**:
   - **RULE**: Uploaded source code and files are treated purely as **passive text tokens**.
   - No uploaded file is ever executed, evaluated (`eval()`), imported (`__import__` or `require()`), compiled, or passed to shell processes.
   - Code chunking in FastAPI uses static analysis (e.g. AST parsing without module loading, or token regex).
2. **Authentication & Authorization**:
   - Authentication is handled exclusively at the Express layer using signed JWTs.
   - Every project, file, and generation request validates ownership against `req.user.id`.
   - The FastAPI AI service resides within an internal network (or requires a shared secret `X-Internal-Service-Key` header) and never exposes public internet endpoints.
3. **Payload Sanitization & Prompt Injection Mitigation**:
   - Uploaded text content is wrapped in delimited markdown fences (`<source_code_context>` tags) in prompts.
   - System prompt instructions explicitly enforce meta-prompt immunity: model instructions override instructions contained within uploaded files.
4. **File Upload Security**:
   - File extensions restricted to whitelisted types: `.py`, `.ts`, `.js`, `.tsx`, `.jsx`, `.go`, `.java`, `.cpp`, `.c`, `.cs`, `.rs`, `.csv`, `.md`, `.json`, `.txt`.
   - Executable extensions (`.exe`, `.sh`, `.bat`, `.bin`, `.msi`) are rejected outright.
   - Maximum upload size strictly capped (default: 10MB per file, configurable via `MAX_FILE_SIZE_MB`).

---

## 5. Environment Variable Requirements

### Express Backend (`server/.env`)
```bash
# Server Runtime
PORT=5000
NODE_ENV=development # development | production | test
CLIENT_URL=http://localhost:5173

# Database & Caching
MONGODB_URI=mongodb+srv://<user>:<password>@cluster.mongodb.net/docforge?retryWrites=true&w=majority
REDIS_HOST=127.0.0.1
REDIS_PORT=6379
REDIS_PASSWORD=

# Security
JWT_SECRET=super_secret_jwt_signing_key_min_32_characters
JWT_EXPIRES_IN=7d

# Microservice Integrations
AI_SERVICE_URL=http://127.0.0.1:8000
AI_SERVICE_INTERNAL_KEY=internal_shared_secret_token

# Storage Configuration
STORAGE_TYPE=local # local | s3
LOCAL_STORAGE_DIR=./uploads
# S3_BUCKET=docforge-uploads
# S3_REGION=us-east-1
# AWS_ACCESS_KEY_ID=
# AWS_SECRET_ACCESS_KEY=

# Rate Limiting & Upload Limits
MAX_FILE_SIZE_MB=10
RATE_LIMIT_WINDOW_MS=900000
RATE_LIMIT_MAX=100
AUTH_RATE_LIMIT_MAX=10
GENERATION_RATE_LIMIT_MAX=10
```

### Python AI Microservice (`ai-service/.env`)
```bash
# Service Runtime
HOST=0.0.0.0
PORT=8000
ENVIRONMENT=development # development | production
INTERNAL_SERVICE_KEY=internal_shared_secret_token

# LLM Providers (Failover Chain)
# Tier 1 - Groq
GROQ_API_KEY=gsk_your_groq_api_key_here
GROQ_MODEL=llama-3.3-70b-versatile

# Tier 2 - Google Gemini
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.0-flash

# Tier 3 - xAI Grok
GROK_API_KEY=xai_your_grok_api_key_here
GROK_API_URL=https://api.x.ai/v1/chat/completions
GROK_MODEL=grok-2-latest

# Engine Settings
MAX_TOKENS_PER_CHUNK=3000
CHUNK_OVERLAP=200
REQUEST_TIMEOUT_SECONDS=90
MAX_FAILOVER_RETRIES=2
```

### Frontend (`client/.env`)
```bash
VITE_API_URL=http://localhost:5000
```

---

## 6. Deployment Architecture

### Container Orchestration
The reference deployment leverages multi-stage Docker builds configured via `docker-compose.yml`:

```
+---------------------------------------------------------------------------------+
|                                 Docker Network                                  |
|                                                                                 |
|  +------------------+          +------------------+                             |
|  |   client (5173)  |          |   server (5000)  |                             |
|  |   (Nginx/Vite)   |          |   (Node.js API)  |                             |
|  +--------+---------+          +----+-------+-----+                             |
|           |                         |       |                                   |
|           +---- Reverse Proxy ------>|       |                                   |
|                                     |       +-------+                           |
|                                     v               v                           |
|                            +-----------------+  +-----------------+             |
|                            |  redis (6379)   |  | ai-service(8000)|             |
|                            | (Job Broker)    |  | (FastAPI)       |             |
|                            +--------+--------+  +--------+--------+             |
|                                     ^                    |                      |
|                                     |                    |                      |
|                            +--------+--------+           |                      |
|                            | generationWorker|           |                      |
|                            | (Worker Pod)    |-----------+                      |
|                            +-----------------+                                  |
+---------------------------------------------------------------------------------+
                                      |
                           Public Internet (HTTPS)
                                      |
                      +---------------+---------------+
                      |                               |
                      v                               v
             +-----------------+             +------------------+
             |  MongoDB Atlas  |             | Hosted LLM APIs  |
             | (Managed DB)    |             | (Groq, Google,   |
             +-----------------+             |  xAI)            |
                                             +------------------+
```

### Process Topologies
- **Web Tier**: Express instances behind a reverse proxy (Nginx or cloud ALB) terminating TLS.
- **Worker Tier**: Dedicated `generationWorker.ts` instances scaled horizontally according to queue depth in Redis.
- **Compute Tier**: Stateless FastAPI instances scaled on CPU/memory usage.
- **Database**: Managed MongoDB Atlas replica set with automated backups and encryption at rest.

---

## 7. Storage Strategy for Uploaded Files

### Storage Abstraction (`StorageService`)
File handling utilizes a pluggable storage provider pattern:
- **Development/Test**: `LocalStorageService` writes files to a secured directory (`server/uploads/`) with hashed, non-colliding names (`${uuidv4()}-${sanitizedOriginalName}`).
- **Production Option**: `S3StorageService` (AWS S3 or Cloudflare R2) storing encrypted blobs with short-lived pre-signed URLs.

### File Metadata Schema (MongoDB `UploadedFile`)
```typescript
interface IUploadedFile {
  _id: ObjectId;
  userId: ObjectId;
  projectId: ObjectId;
  originalName: string;
  storageKey: string;      // local filepath or S3 key
  storageType: 'local' | 's3';
  mimeType: string;
  sizeBytes: number;
  lineCount?: number;
  fileCategory: 'code' | 'csv' | 'text' | 'archive';
  hashSha256: string;
  createdAt: Date;
  updatedAt: Date;
}
```

### Lifecycle & Cleanup
- Intermediate files generated during worker execution are deleted upon job completion or terminal failure.
- When a user deletes a project or document, an asynchronous cascade cleanup job purges corresponding disk/S3 records.

---

## 8. Error Handling, Logging and Monitoring

### Structured Error Handling
- **API Error Hierarchy**: All Express responses adhere to a consistent error schema:
  ```json
  {
    "success": false,
    "message": "Human readable explanation",
    "errorCode": "PROJECT_NOT_FOUND",
    "details": {}
  }
  ```
- **Worker Error Isolation**: Uncaught errors in worker execution update `GenerationJob.status = "failed"` with a sanitized `errorMessage`, preventing jobs from hanging in `processing` indefinitely.

### Logging Standards
- Structured JSON logging (via Winston / Pino in Node.js, and Loguru in Python).
- Contextual tracking with `correlationId` passed from Express -> BullMQ -> FastAPI -> LLM calls to enable unified distributed tracing.

### Health Checks & Monitoring
- `server`: `GET /health` (validates MongoDB connection and Redis ping).
- `ai-service`: `GET /health` (reports operational status and API key reachability for Groq, Gemini, and Grok).

---

## 9. Architectural Decisions Log & Open Questions

| Decision Area | Status | Chosen Approach / Unresolved Note |
|---|---|---|
| **AI Orchestration Location** | Resolved | Python FastAPI handles chunking, prompt engineering, and LLM communication. BullMQ worker acts only as HTTP dispatcher. |
| **Worker Boundary** | Resolved | Legacy code called external API directly from worker; Architecture v2 routes all LLM work through FastAPI microservice. |
| **Failover Chain** | Resolved | Hosted LLMs in order: 1. Groq -> 2. Google Gemini -> 3. xAI Grok. |
| **Authentication Flow** | Open Question | JWT via `Authorization: Bearer <token>` header vs. `httpOnly` secure cookies. (Bearer token assumed standard for v2). |
| **File Persistence in Production** | Open Question | Local filesystem (volume mount) vs. AWS S3/Cloudflare R2 bucket. Abstraction layer supports both. |
| **Code Execution Risk** | Resolved | Untrusted passive text only. Zero execution or compilation of uploaded scripts. |
