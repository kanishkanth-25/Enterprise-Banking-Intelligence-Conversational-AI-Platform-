# Enterprise Banking Intelligence Conversational AI Platform

A full-stack retrieval-augmented generation (RAG) application for answering questions about banking policies, deposit rules, account rules, and related banking documents.

## What problem does it solve?

Banking policies are often spread across long PDFs, scanned documents, and operational reference material. Finding one precise rule—such as a minimum deposit, account eligibility condition, or permitted tenure—can require manual searching and makes it easy to miss the relevant page.

This platform provides a conversational interface over an approved collection of banking documents. It retrieves the most relevant passages, generates a concise answer from that retrieved context, and returns source filenames and page numbers with the API response. Users can also upload new supported documents, ask questions about screenshots through OCR, or optionally add live web context through Advanced Search.

The system is designed as a document-grounded assistant, not as a replacement for a bank's official policy, compliance review, or customer authentication system.

The platform combines semantic search, keyword search, cross-encoder reranking, OCR, Groq-hosted LLM generation, PostgreSQL conversation storage, and a Next.js chat interface. It also supports optional live web search through an MCP server backed by Tavily. The repository currently contains a prebuilt FAISS/BM25 index covering **1,579 chunks from 16 source documents**.

## Key features

- Hybrid document retrieval using FAISS vector search and BM25 keyword search
- Cross-encoder reranking with BGE reranker
- Grounded answer generation with Groq
- Source citations returned by the API
- PDF, TXT, PNG, JPG, JPEG, WEBP, BMP, and TIFF ingestion
- Tesseract OCR fallback for scanned PDFs and images
- Live document upload and index extension
- Optional live web search through an MCP server
- Explicit internal-document and external-web source citations
- PostgreSQL persistence for conversations and chat messages
- LangSmith tracing for the RAG and LLM pipelines
- Responsive Next.js chat and document-upload interfaces

## Architecture

The project is split into a Next.js frontend, a FastAPI application, local retrieval indexes, and supporting services:

```mermaid
flowchart LR
    U[User] --> FE[Next.js chat / upload UI]
    FE --> API[FastAPI API]
    API --> RAG[Hybrid RAG pipeline]
    RAG --> FAISS[(FAISS semantic index)]
    RAG --> BM25[(BM25 keyword index)]
    RAG --> RR[BGE cross-encoder reranker]
    RR --> LLM[Groq-hosted LLM]
    API --> DB[(PostgreSQL conversations)]
    API -. optional .-> MCP[Tavily MCP server]
    MCP -. live web results .-> RAG
```

At ingestion time, the backend extracts text from PDFs and text files and uses Tesseract OCR for scanned pages and images. A recursive splitter creates overlapping chunks, BGE-M3 embeds them into FAISS, and the same chunks are tokenized into a BM25 corpus. The prebuilt repository index contains 1,579 chunks from 16 source documents.

At query time, FastAPI sends the question to both retrievers. Their ranked results are fused with reciprocal-rank-style scoring, then the candidate passages are reranked with `BAAI/bge-reranker-v2-m3`. The top five passages are supplied to the Groq model as context. The response and its citations are persisted in PostgreSQL.

## Technology stack

| Area | Technology |
|---|---|
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4 |
| API | FastAPI, Pydantic 2, Uvicorn |
| Retrieval | LangChain, FAISS, BM25, Sentence Transformers |
| Embeddings | `BAAI/bge-m3` |
| Reranking | `BAAI/bge-reranker-v2-m3` |
| Answer model | Configurable Groq model; default `openai/gpt-oss-120b` |
| OCR | PyTesseract, Tesseract OCR, PyMuPDF |
| PDF/text processing | PyPDF, LangChain text splitters |
| Database | PostgreSQL with SQLAlchemy 2 |
| MCP integration | Python MCP SDK with Streamable HTTP |
| External search | Tavily API |
| Observability | LangSmith |

## Repository structure

```text
.
├── backend/
│   ├── app/
│   │   ├── main.py                 # FastAPI application and API routes
│   │   ├── config.py               # Environment and application configuration
│   │   ├── database.py             # SQLAlchemy engine and sessions
│   │   ├── models.py               # Conversation and chat message models
│   │   ├── ocr.py                  # Shared Tesseract OCR helper
│   │   ├── vision.py               # OCR for chat-attached PDFs and images
│   │   ├── storage.py              # Optional Google Cloud Storage support
│   │   ├── mcp/
│   │   │   ├── tavily_server.py    # MCP server exposing the Tavily search tool
│   │   │   └── tavily_client.py    # FastAPI MCP client
│   │   └── rag/
│   │       ├── indexer.py          # Full index build
│   │       ├── ingest.py           # PDF and image text extraction
│   │       ├── retrieval.py        # Hybrid retrieval and reranking
│   │       ├── uploader.py         # Upload-time extraction and index updates
│   │       └── preview_chunks.py   # Chunking preview utility
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── app/page.tsx                # Chat interface
│   ├── app/upload/page.tsx         # Document upload interface
│   └── package.json
├── data/                           # Source documents and uploaded files
├── vector_indexes/                 # Generated FAISS and BM25 artifacts
└── LICENSE
```

## How it works

1. Source PDFs, images, and text files are discovered under `data/`.
2. Selectable PDF text is extracted; scanned pages and image documents fall back to Tesseract OCR.
3. Text is split into overlapping chunks of approximately 900 characters.
4. Each chunk is embedded with BGE-M3 and stored in a FAISS index.
5. Chunk content is also stored in `chunks.json` for BM25 keyword retrieval.
6. A question retrieves candidates from both FAISS and BM25.
7. Reciprocal-rank-fusion-style scoring combines both result lists.
8. BGE reranker scores the fused candidates and returns the top five chunks.
9. Groq generates an answer from the retrieved context.
10. If Advanced Search is enabled, FastAPI calls the Tavily MCP server, adds the live web results to the context, and labels those results as external sources.
11. Conversation messages and source citations are saved in PostgreSQL.

### RAG pipeline in detail

```text
Documents
  -> text extraction / OCR
  -> 900-character chunks with 120-character overlap
  -> BGE-M3 embeddings --------------------> FAISS semantic search
  -> normalized tokens --------------------> BM25 keyword search
  -> reciprocal-rank-style fusion
  -> BGE cross-encoder reranking
  -> top 5 passages
  -> Groq generation with grounded context
  -> answer + source citations
```

Hybrid retrieval is useful for this domain because semantic search can match paraphrased questions, while BM25 can preserve exact policy terms, product names, amounts, and account terminology. The reranker then makes the final ordering using the question and each candidate passage together.

### Normal search and Advanced Search

The default text and image chat flow uses only the existing indexed banking documents:

```text
Question -> FAISS/BM25 retrieval -> Reranking -> Groq answer
```

When Advanced Search is enabled in the UI, it follows an MCP-backed hybrid retrieval flow:

```text
Question
  -> FastAPI RAG pipeline
  -> FAISS/BM25 internal retrieval
  -> Tavily MCP server over Streamable HTTP
  -> Tavily live web search
  -> Combined internal and external context
  -> Groq answer and source citations
```

Web results are temporary context and are not added to the permanent FAISS/BM25 document index. This keeps the vector database focused on approved banking documents while still allowing live external information.

## Prerequisites

- Windows 10/11 or another supported environment
- Python 3.11+
- Node.js 20+ and npm
- PostgreSQL 14+
- A Groq API key
- Optional: A Tavily API key for Advanced Search
- Tesseract OCR installed for scanned documents
- Optional: A LangSmith account and API key

### Install Tesseract on Windows

Install Tesseract from the official Tesseract installer or package manager. The default executable path is commonly:

```text
C:\Program Files\Tesseract-OCR\tesseract.exe
```

Set `TESSERACT_CMD` in `backend/.env` if Tesseract is installed elsewhere.

## Installation

Open PowerShell in the repository root.

### 1. Configure PostgreSQL

Create a PostgreSQL database for the application, for example `ai_chatbot`, and use an application database URL:

```text
postgresql+psycopg://USER:PASSWORD@localhost:5432/ai_chatbot
```

### 2. Configure the backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env` and set at least:

```dotenv
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/ai_chatbot
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-120b
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
ALLOWED_ORIGINS=http://localhost:3000
MAX_UPLOAD_MB=20
TAVILY_API_KEY=your_tavily_api_key
TAVILY_MCP_URL=http://127.0.0.1:8001/mcp
TAVILY_MAX_RESULTS=5
```

LangSmith settings are optional:

```dotenv
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your_langsmith_api_key
LANGSMITH_PROJECT=ai-banking-assistant
```

### 3. Build or rebuild the vector index

Place source documents in `data/`, then run:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m app.rag.indexer
```

This scans `data/`, extracts text, creates 900-character chunks with 120-character overlap, and writes the FAISS and BM25 artifacts to `vector_indexes/banking_support_bge_m3/`.

To preview chunks and embedding behavior:

```powershell
python -m app.rag.preview_chunks
```

### 4. Start the backend

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

The API documentation is available at:

- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc
- Health: http://127.0.0.1:8000/api/health

### 5. Configure and start the frontend

In a second PowerShell window:

```powershell
cd frontend
npm install
npm run dev
```

If `.env.local.example` is not present in this repository, create `frontend/.env.local` with:

```dotenv
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
```

Open http://localhost:3000.

### 6. Start the Tavily MCP server for Advanced Search

Set `TAVILY_API_KEY` in `backend/.env`, then open another PowerShell window:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m app.mcp.tavily_server
```

The MCP server listens at `http://127.0.0.1:8001/mcp`. Enable **Advanced Search** in the Next.js chat UI to have FastAPI call the Tavily MCP tool and merge live web results with existing FAISS and BM25 retrieval. Advanced Search is optional; normal chat continues to use the indexed banking documents only.

## Environment reference

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | PostgreSQL localhost example | SQLAlchemy PostgreSQL connection URL |
| `GROQ_API_KEY` | Empty | Required to generate answers |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Groq chat completion model |
| `EMBEDDING_MODEL` | `BAAI/bge-m3` | Chunk embedding model |
| `RERANKER_MODEL` | `BAAI/bge-reranker-v2-m3` | Cross-encoder reranker |
| `RERANKER_CANDIDATE_COUNT` | `20` | Maximum candidate count before reranking |
| `TESSERACT_CMD` | Empty | Optional explicit path to `tesseract.exe` |
| `MAX_UPLOAD_MB` | `20` | Maximum PDF/document/image upload size |
| `ALLOWED_ORIGINS` | `http://localhost:3000` | Comma-separated CORS origins |
| `TAVILY_API_KEY` | Empty | API key for Advanced Search |
| `TAVILY_MCP_URL` | `http://127.0.0.1:8001/mcp` | MCP endpoint exposed by the Tavily server |
| `TAVILY_MAX_RESULTS` | `5` | Maximum live web results added to Advanced Search |
| `GCS_BUCKET_NAME` | Empty | Optional Google Cloud Storage bucket |
| `LANGSMITH_TRACING` | Optional | Enables LangSmith tracing |
| `LANGSMITH_API_KEY` | Optional | Authenticates LangSmith tracing |
| `LANGSMITH_PROJECT` | Optional | LangSmith project name |
| `NEXT_PUBLIC_API_URL` | `http://127.0.0.1:8000` | Backend URL used by the Next.js application |

## API overview

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Basic service health check |
| `POST` | `/api/chat` | Ask a text question for a session |
| `GET` | `/api/chat/{session_id}` | Retrieve persisted conversation history |
| `POST` | `/api/chat/image` | Ask a question with OCR-extracted PDF or image text |
| `POST` | `/api/documents/upload` | Upload and incrementally index a PDF or image |

Example chat request:

```bash
curl -X POST "http://127.0.0.1:8000/api/chat" ^
  -H "Content-Type: application/json" ^
  -d "{\"session_id\":\"demo-session\",\"message\":\"What is a fixed deposit?\",\"advanced_search\":false}"
```

Example Advanced Search request:

```bash
curl -X POST "http://127.0.0.1:8000/api/chat" ^
  -H "Content-Type: application/json" ^
  -d "{\"session_id\":\"demo-session\",\"message\":\"What are the latest central bank deposit rules?\",\"advanced_search\":true}"
```

Example document upload:

```bash
curl -X POST "http://127.0.0.1:8000/api/documents/upload" ^
  -F "file=@data/Comprehensive_Deposit_Policy.pdf"
```

### Example final output

For a request such as `What is the minimum deposit for a fixed deposit?`, the backend returns a grounded answer and structured source metadata:

```json
{
  "session_id": "demo-session",
  "response": "The minimum deposit is ... according to the indexed banking policy.",
  "sources": [
    {
      "source": "Comprehensive_Deposit_Policy.pdf",
      "page": 4
    }
  ]
}
```

The exact answer and citation depend on the documents currently in `data/`. The web UI renders the response as an assistant message in the chat, while the upload page reports the uploaded filename, pages with extracted text, and number of chunks added. When Advanced Search is enabled, the `sources` array can also contain external URLs marked with `"external": true`.

## Frontend

The chat page provides:

- Suggested banking questions
- Text conversation
- Screenshot or document-image attachment
- An **Advanced Search** toggle for optional Tavily MCP web retrieval
- Loading and connection error states
- A direct link to the upload page

Advanced Search sends `advanced_search: true` for text chats. For image chats, the same setting is sent as a form field together with the OCR image request.

The upload page accepts PDF, PNG, JPG, JPEG, WEBP, BMP, and TIFF files up to 20 MB. On success, it reports the source filename, number of pages with extracted text, and chunks added to the index.

The included demo UI currently uses the fixed session ID `web-demo-session`. API consumers can provide their own session IDs.

## Data and index management

- Source documents are stored under `data/`.
- User uploads are saved under `data/uploads/` before extraction.
- Uploaded files are removed if indexing fails.
- The prebuilt index is stored under `vector_indexes/banking_support_bge_m3/`.
- Rebuilding replaces the complete FAISS and BM25 index.
- Uploading incrementally appends documents to the current FAISS and BM25 indexes.
- Restart the backend after a full index rebuild so cached vectorstore and BM25 objects are reloaded.

## Build and validation

Frontend production build:

```powershell
cd frontend
npm run build
npm run lint
```

Backend syntax check:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m compileall app
```

## Docker setup

Docker Compose runs PostgreSQL, FastAPI, the Tavily MCP server, and the Next.js frontend.

Before starting, ensure `backend/.env` exists and contains the Groq and optional Tavily credentials:

```dotenv
GROQ_API_KEY=your_groq_api_key
TAVILY_API_KEY=your_tavily_api_key
```

The compose file supplies the container database URL, Tavily MCP URL, allowed frontend origins, and Tesseract executable automatically.

Build and start the complete stack:

```powershell
cd "E:\PROJECTS\AI CHATBOT"
docker compose up --build
```

Start the stack in the background:

```powershell
docker compose up --build -d
```

Rebuild only the application containers:

```powershell
docker compose build backend tavily-mcp frontend
docker compose up -d
```

Stop the containers:

```powershell
docker compose down
```

Remove containers and the PostgreSQL data volume:

```powershell
docker compose down -v
```

Container endpoints:

- Frontend: http://localhost:3000
- FastAPI: http://localhost:8000
- Swagger: http://localhost:8000/docs
- Tavily MCP: http://localhost:8001/mcp
- PostgreSQL: localhost:5432

The compose stack mounts `data/` and `vector_indexes/` into the backend container. On first startup, FastAPI automatically builds the vector index from documents in `data/` if `index.faiss` is missing. Populate `data/` or use the upload endpoint before chat retrieval. The PostgreSQL data is stored in the `postgres_data` named volume.

## Project assessment

The current project assessment reports **92% Recall@5** and **0.84 MRR@5** across the 1,579-chunk banking-document index. These metrics describe the indexed banking-document retrieval setup; they are not replacement guarantees for every new document or domain.

Retrieval was assessed at `k = 5` using a labeled question set in which each question is associated with one or more relevant chunks:

- **Recall@5**: the percentage of questions for which at least one relevant chunk appears in the five returned passages. The reported 92% means the retriever surfaced relevant evidence for roughly 92 out of every 100 evaluation questions.
- **MRR@5**: the mean reciprocal rank of the first relevant chunk, counting only the first five positions. The reported 0.84 indicates that relevant evidence generally appeared near the top of the ranked results.

The evaluation should be rerun whenever the source corpus, chunking settings, embedding model, or reranker changes. It measures retrieval quality, not the factuality of the generated answer, citation correctness, latency, or performance on future uploads. The repository does not currently include the labeled evaluation dataset or a separate reproducible evaluation command, so the two figures above should be treated as the project's reported benchmark rather than an independently reproducible claim from this checkout.

## Security and production considerations

- Never commit real API keys or database passwords.
- Keep `backend/.env` and `frontend/.env.local` out of version control.
- Store the Tavily key only in `backend/.env`; do not expose it to the Next.js frontend.
- Do not permanently index unverified web content without retention, deduplication, and freshness rules.
- Clearly separate internal banking-document sources from external web sources in answers and citations.
- Restrict `ALLOWED_ORIGINS` to trusted frontend origins in production.
- Add authentication and authorization before exposing chat or document upload publicly.
- Add rate limiting and request auditing for abuse prevention.
- Scan uploaded documents and isolate OCR/storage processing in production.
- Use managed PostgreSQL credentials and TLS.
- The current chat endpoint uses a fixed demo session in the UI but supports arbitrary API session IDs.
- Answers should be reviewed where policy, financial, legal, or compliance decisions are involved.

## License

This project is licensed under the Apache License 2.0. See [LICENSE](LICENSE).
