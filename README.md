# Multi-Tenant Conversational Sales Agent

A clean-architecture, production-ready Python backend leveraging **LangGraph** orchestration, **Multi-Tenant Retrieval-Augmented Generation (RAG)** using Pinecone namespaces, conversational lead capturing persisted in **MongoDB**, and **Google Calendar** appointment scheduling with automated **SMTP email confirmations**.

---

## 🏗️ System Architecture & Data Flow

```mermaid
flowchart TD
    User([User Chat Request]) --> API[FastAPI: POST /api/chat]
    API --> Graph[LangGraph Orchestrator]
    
    subgraph LangGraph Flow
        direction TB
        Entry[START] --> Intent[intent_detector Node]
        Intent -- "purchase_interest OR lead_in_progress" --> LeadNode[lead_capture Node]
        Intent -- "information_query OR other" --> RAGNode[rag_retriever Node]
        Intent -- "book_appointment OR reschedule OR cancel" --> BookNode[booking Node]
        
        LeadNode -- "Details Complete?" --> LeadComplete{Yes / No}
        LeadComplete -- "No (loop)" --> LeadNode
        LeadComplete -- "Yes" --> RAGNode
        
        RAGNode --> END[END]
        BookNode --> END
    end
    
    LeadNode -->|Save Lead| Mongo[(MongoDB: leads)]
    RAGNode -->|Query Isolated Namespace| Pinecone[(Pinecone Namespace: org_id__branch_id)]
    BookNode -->|Schedule/Edit/Cancel| GoogleCal[[Google Calendar API]]
    BookNode -->|Send HTML Email| Mail[SMTP Server]
    
    Graph -->|Return State & Response| API
    API --> Response([API JSON Response])
```

---

## 🛠️ Tech Stack & Design Patterns

- **Core Framework**: FastAPI for high-performance, asynchronous REST APIs.
- **Orchestration**: LangGraph StateGraph with `MemorySaver` in-memory checkpointing for thread-isolated state and context history.
- **RAG & Search**: Pinecone Serverless. Multitenancy is fully enforced at the application level via specific isolated namespaces: `{org_id}__{branch_id}`.
- **Lead Persistence**: MongoDB via Motor (async motor client) with thread-safe offline in-memory fallbacks when MongoDB is not available.
- **Scheduling**: Google Calendar API using Service Account (`credentials.json`) authorizations.
- **Notifications**: Secure SMTP (`smtplib` with TLS/SSL) sending custom formatted HTML confirmation summaries.
- **Environment**: Pydantic Settings for strictly typed configurations with validation.

---

## 🚀 Getting Started

### 1. Prerequisites
- Python 3.10+
- Virtual environment (`venv`) active

### 2. Installation
Install the project requirements into your virtual environment:
```bash
pip install -r requirements.txt
```

### 3. Environment Setup
Configure your environment variables inside a `.env` file:
```bash
cp .env.example .env
```
Ensure you update the `OPENAI_API_KEY`, `PINECONE_API_KEY`, and other credentials in `.env` to enable full functionality. The services are built with robust **graceful degradation / fallback mocks** so that the application will run and return helpful test responses even if some external API keys are left blank!

### 4. Running the Web Server
Launch the FastAPI development server:
```bash
uvicorn app.main:app --reload
```
The server will start locally at **`http://localhost:8000`**. You can inspect and interact with the interactive Swagger documentation by navigating to `http://localhost:8000/docs`.

---

## 🧪 Seeding & Verification

### Seeding Vector Database (RAG Knowledge Bases)
To populate Pinecone with tenant-specific knowledge documents (isolated into `org1__branchA` and `org1__branchB` namespaces):
```bash
python scripts/seed_pinecone.py
```

### Testing the Conversational API Endpoints
You can simulate conversation states by issuing cURL POST requests to `/api/chat`.

#### 1. Information / RAG Query
Queries the Isolated Knowledge Base:
```bash
curl -X 'POST' \
  'http://localhost:8000/api/chat' \
  -H 'accept: application/json' \
  -H 'Content-Type: application/json' \
  -d '{
  "session_id": "session_rag_test",
  "org_id": "org1",
  "branch_id": "branchA",
  "message": "Tell me about your enterprise package pricing and custom consulting support details."
}'
```

#### 2. Purchase Interest (Lead Capture Flow)
Triggers conversational lead capture. Send consecutive messages keeping the same `session_id` to witness memory persistence:
```bash
curl -X 'POST' \
  'http://localhost:8000/api/chat' \
  -H 'accept: application/json' \
  -H 'Content-Type: application/json' \
  -d '{
  "session_id": "session_lead_test",
  "org_id": "org1",
  "branch_id": "branchA",
  "message": "I am interested in buying your premium consulting solutions."
}'
```

#### 3. Appointment Reservation
Schedules an appointment on the tenant's Google Calendar and fires SMTP notifications:
```bash
curl -X 'POST' \
  'http://localhost:8000/api/chat' \
  -H 'accept: application/json' \
  -H 'Content-Type: application/json' \
  -d '{
  "session_id": "session_booking_test",
  "org_id": "org1",
  "branch_id": "branchA",
  "message": "Can I schedule an appointment under the name Alice Vance, email alice@gmail.com, for tomorrow at 3pm?"
}'
```
*(Notice how the AI parses relative dates like "tomorrow at 3pm" automatically relative to the current UTC timestamp!)*
