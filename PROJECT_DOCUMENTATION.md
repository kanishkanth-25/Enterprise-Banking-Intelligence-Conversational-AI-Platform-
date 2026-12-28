# AI Banking Intelligence Platform

## 1. Project overview

The AI Banking Intelligence Platform is a full-stack conversational application that helps users find answers in banking policies, deposit rules, account guidelines, and related documents.

Banking information is frequently distributed across lengthy PDFs, scanned documents, and operational reference files. Manually locating a specific rule can be slow and can lead to incomplete or inaccurate answers. This project addresses that problem with a document-grounded AI assistant that searches the approved document collection before generating an answer.

The platform provides:

- Conversational question answering over indexed banking documents.
- Source-aware responses with document names and page numbers.
- Hybrid semantic and keyword retrieval.
- OCR support for scanned PDFs, screenshots, and image documents.
- Upload-time indexing for new banking documents.
- Optional live web search through a Tavily MCP server.
- Conversation persistence in PostgreSQL.

The application is an information-retrieval and assistance tool. It does not replace official bank policy, compliance review, customer authentication, or financial advice from an authorized professional.

## 2. Goals and scope

### Goals

1. Make banking policies easier to search through natural-language questions.
2. Ground generated answers in retrieved source material.
3. Support both exact terminology and semantic paraphrases.
4. Handle text documents as well as scanned or image-based documents.
5. Return source metadata so users can verify the answer.
6. Provide a simple browser interface and an API for integration.

### In scope

- PDF, TXT, PNG, JPG, JPEG, WEBP, BMP, TIF, and TIFF ingestion.
- Text extraction and OCR fallback.
- FAISS vector search and BM25 keyword search.
- Cross-encoder reranking.
- Groq-hosted answer generation.
- PostgreSQL conversation storage.
- Optional external search for time-sensitive information.

### Out of scope

- Authenticated banking transactions.
- Account balance access.
- Customer identity verification.
- Automatic policy approval or compliance decisions.
- Guaranteed accuracy for documents added after the benchmark index.

## 3. High-level architecture

```text
                         ┌──────────────────────────┐
                         │ Next.js web application   │
                         │ Chat and upload pages    │
                         └────────────┬─────────────┘
                                      │ HTTP/JSON/FormData
                         ┌────────────▼─────────────┐
                         │ FastAPI backend           │
                         │ API, orchestration, OCR  │
                         └──────┬───────────┬───────┘
                                │           │
                    ┌───────────▼───┐   ┌──▼──────────────┐
                    │ RAG pipeline  │   │ PostgreSQL      │
                    │ retrieval and │   │ conversations   │
                    │ generation    │   │ and messages    │
                    └──────┬────────┘   └─────────────────┘
                           │
       ┌───────────────────┼────────────────────┐
       │                   │                    │
 ┌─────▼─────┐       ┌─────▼─────┐       ┌────▼─────────┐
 │ FAISS     │       │ BM25      │       │ BGE reranker │
 │ semantic  │       │ keyword   │       │ final rank   │
 │ index     │       │ corpus    │       └────┬─────────┘
 └───────────┘       └───────────┘            │
                                             ▼
                                      Groq language model
```

### Main components

| Component | Responsibility |
|---|---|
| Next.js | Provides the chat and document-upload user interfaces. |
| FastAPI | Exposes the REST API and coordinates the application workflow. |
| LangChain | Provides document, embedding, vector-store, and text-splitting integrations. |
| FAISS | Performs dense semantic similarity search. |
| BM25 | Performs sparse keyword retrieval for exact terms and phrases. |
| Sentence Transformers | Supplies BGE-M3 embeddings and the BGE cross-encoder reranker. |
| Groq | Generates the final natural-language answer from retrieved context. |
| Tesseract OCR | Extracts text from scanned pages and image uploads. |
| PostgreSQL | Stores conversations, messages, and source metadata. |
| Tavily MCP server | Optionally supplies live external web results. |
| LangSmith | Optionally traces retrieval, chain, and LLM operations. |

## 4. Document ingestion pipeline

The ingestion process is used when building the initial index and when a user uploads a new document.

```text
Input file
  -> validate extension and size
  -> extract selectable PDF/text content
  -> use Tesseract OCR when content is scanned or image-based
  -> attach source filename and page metadata
  -> split text into overlapping chunks
  -> create embeddings
  -> write FAISS index and BM25 corpus
```

The current configuration uses approximately 900-character chunks with 120 characters of overlap. The overlap helps preserve context when a rule crosses a chunk boundary.

The prebuilt index contains 1,579 chunks from 16 source documents. The generated artifacts are stored under:

```text
vector_indexes/banking_support_bge_m3/
```

Important artifacts include the FAISS index and `chunks.json`, which stores the chunk content and metadata used by BM25.

## 5. Retrieval-augmented generation pipeline

### 5.1 Query preparation

The user submits a question through `POST /api/chat`. For image chat, OCR text from the attachment is appended to the search query so that the retrieval stage can use both the user's question and the extracted text.

### 5.2 Candidate retrieval

The question is sent to two independent retrievers:

1. **FAISS semantic search** embeds the question using `BAAI/bge-m3` and retrieves passages with similar meaning.
2. **BM25 keyword search** tokenizes the question and searches the indexed corpus for matching terms.

This combination handles both paraphrased questions and exact banking terminology such as product names, thresholds, periods, and eligibility phrases.

### 5.3 Rank fusion

The semantic and keyword result lists are merged by chunk identity. Each result contributes a reciprocal-rank-style score:

```text
fusion contribution = 1 / (60 + rank)
```

Chunks appearing in both retrieval lists receive contributions from both lists and are prioritized for reranking.

### 5.4 Cross-encoder reranking

The fused candidates are scored by `BAAI/bge-reranker-v2-m3`. Unlike embedding search, the cross-encoder evaluates the question and passage together. The five highest-scoring chunks are passed to the generation stage.

### 5.5 Answer generation

The Groq-hosted language model receives the retrieved internal passages as context. The system prompt instructs it to:

- Answer from the supplied context.
- Avoid inventing rates, dates, rules, or amounts.
- Say when the available documents do not contain the answer.
- Keep the response concise.
- Avoid placing raw citations inside the generated answer.

The API returns the answer and structured citations separately. This makes the answer readable while preserving a verification trail for the client application.

### 5.6 Advanced Search

When `advanced_search` is enabled, the backend also calls the Tavily MCP server. Its results are added as temporary external context and are labeled separately from internal banking documents.

External results are not automatically added to the permanent FAISS or BM25 indexes. This prevents unverified or time-sensitive web content from becoming part of the approved internal corpus.

## 6. Final output

### Chat API response

```json
{
  "session_id": "demo-session",
  "response": "The minimum deposit is described in the indexed deposit policy.",
  "sources": [
    {
      "source": "Comprehensive_Deposit_Policy.pdf",
      "page": 4
    }
  ]
}
```

The exact answer and citations depend on the documents in the current index.

With Advanced Search enabled, an external citation may look like this:

```json
{
  "source": "https://example.com/banking-rule",
  "title": "Banking rule reference",
  "page": null,
  "external": true
}
```

### User interface output

The Next.js interface displays:

- A conversational list of user and assistant messages.
- Suggested banking questions.
- A loading state while retrieval and generation are running.
- An Advanced Search toggle.
- Screenshot attachment support.
- A link to the document-upload page.

The upload interface reports the filename, pages from which text was extracted, and the number of chunks added to the indexes.

## 7. Technology stack

| Layer | Technologies |
|---|---|
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4 |
| Backend | Python 3.11+, FastAPI, Pydantic, Uvicorn |
| RAG framework | LangChain community integrations and text splitters |
| Embeddings | `BAAI/bge-m3` |
| Vector retrieval | FAISS CPU |
| Keyword retrieval | `rank-bm25` |
| Reranking | `BAAI/bge-reranker-v2-m3` |
| LLM | Configurable Groq model; default `openai/gpt-oss-120b` |
| OCR and parsing | Tesseract, PyTesseract, PyMuPDF, PyPDF, Pillow |
| Database | PostgreSQL and SQLAlchemy 2 |
| External search | Tavily through MCP Streamable HTTP |
| Observability | LangSmith tracing |
| Deployment | Independent local development processes |

## 8. API documentation

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Checks whether the service is running. |
| `POST` | `/api/chat` | Answers a text question. |
| `GET` | `/api/chat/{session_id}` | Returns persisted conversation history. |
| `POST` | `/api/chat/image` | Runs OCR on an image and answers a question about it. |
| `POST` | `/api/documents/upload` | Extracts and incrementally indexes a supported document. |

FastAPI's interactive documentation is available at `/docs` when the backend is running.

## 9. Retrieval evaluation

The project assessment reports:

- **Recall@5: 92%**
- **MRR@5: 0.84**

These figures describe retrieval over the 1,579-chunk banking-document index.

### Metric definitions

**Recall@5** measures whether at least one relevant chunk appears in the top five results for a question:

```text
Recall@5 = questions with a relevant result in top 5 / total questions
```

**MRR@5** measures how early the first relevant chunk appears. A relevant result in position 1 contributes `1`, position 2 contributes `1/2`, and so on through position 5. Questions without a relevant result in the top five contribute zero.

```text
MRR@5 = average reciprocal rank of the first relevant result
```

### Interpretation

The reported Recall@5 indicates that relevant evidence was retrieved for most evaluation questions. The MRR@5 score indicates that relevant evidence generally appeared near the top of the ranked list.

These are retrieval metrics only. They do not measure:

- Whether the generated answer is factually correct.
- Whether every citation supports every statement.
- LLM latency or API availability.
- OCR quality on unseen scans.
- Retrieval quality for future uploads or another banking domain.

The labeled evaluation dataset and a dedicated evaluation command are not included in the current checkout. Therefore, the two figures should be treated as the project's reported benchmark. The benchmark should be rerun after changing the corpus, chunking configuration, embedding model, retriever, or reranker.

## 10. Installation and local execution

### Prerequisites

- Python 3.11 or newer.
- Node.js 20 or newer and npm.
- PostgreSQL 14 or newer.
- A Groq API key.
- Tesseract OCR for scanned documents and images.
- A Tavily API key only if Advanced Search is required.

### Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Configure at least `DATABASE_URL` and `GROQ_API_KEY` in `backend/.env`.

Build the index:

```powershell
python -m app.rag.indexer
```

Start the API:

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

Set `NEXT_PUBLIC_API_URL=http://127.0.0.1:8000` in `frontend/.env.local` if the default backend URL is not suitable.

The frontend is available at `http://localhost:3000` and the API documentation at `http://127.0.0.1:8000/docs`.

### Run the services independently

Start PostgreSQL locally and make sure the `DATABASE_URL` in `backend/.env` points to it. Then open separate PowerShell windows for the services.

Backend API:

```powershell
cd "E:\PROJECTS\AI CHATBOT\backend"
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Optional Tavily MCP server:

```powershell
cd "E:\PROJECTS\AI CHATBOT\backend"
.\.venv\Scripts\Activate.ps1
python -m app.mcp.tavily_server
```

Frontend:

```powershell
cd "E:\PROJECTS\AI CHATBOT\frontend"
npm run dev
```

The frontend is available at `http://localhost:3000`, the FastAPI API at `http://127.0.0.1:8000`, and the Tavily MCP endpoint at `http://127.0.0.1:8001/mcp`.

## 11. Repository structure

```text
.
├── backend/
│   ├── app/
│   │   ├── main.py                 # FastAPI routes and RAG orchestration
│   │   ├── config.py               # Environment configuration
│   │   ├── database.py             # PostgreSQL session setup
│   │   ├── models.py               # Conversation and message models
│   │   ├── ocr.py                  # Shared OCR helper
│   │   ├── vision.py               # OCR for attached files
│   │   ├── mcp/                    # Tavily MCP server and client
│   │   └── rag/                    # Ingestion, indexing, and retrieval
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── app/page.tsx                # Chat interface
│   ├── app/upload/page.tsx         # Upload interface
│   └── package.json
├── data/                           # Source and uploaded documents
├── vector_indexes/                 # FAISS and BM25 artifacts
├── README.md                       # Quick-start project README
└── PROJECT_DOCUMENTATION.md        # Detailed project documentation
```

## 12. Security and operational considerations

- Keep API keys and database credentials in environment files, not source control.
- Do not expose the Tavily API key to the browser.
- Restrict CORS origins in production.
- Add authentication and authorization before public deployment.
- Add rate limiting and request auditing.
- Scan uploaded files before processing them in production.
- Use managed PostgreSQL credentials and encrypted connections.
- Treat external web results as supplementary and time-sensitive.
- Review responses before using them for policy, legal, financial, or compliance decisions.

## 13. Validation commands

Backend syntax check:

```powershell
cd backend
python -m compileall app
```

Frontend checks:

```powershell
cd frontend
npm run lint
npm run build
```

## 14. License

This project is licensed under the Apache License 2.0. See [LICENSE](LICENSE).
