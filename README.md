# Learnova — BY CODENIXIA
### AI-Powered Learning and Admissions Platform

**Tagline:** *Learn Smarter. Grow Faster.*

![Learnova Architecture](./docs/learnova-architecture.svg)

Learnova helps Codenixia present courses, answer student questions, capture enquiries, classify leads, and automate admissions workflows. It combines a responsive web frontend, FastAPI, retrieval-augmented generation, LangGraph, MongoDB Atlas, Groq, Gemini embeddings, JWT authentication, and Brevo transactional email.

---

## Highlights

- Course discovery with searchable and filterable catalogue pages
- Floating AI assistant grounded in the Learnova Markdown knowledge base
- Student enquiries with email/phone validation and course-aware 24-hour deduplication
- Groq-powered lead triage through a LangGraph workflow
- Role-protected admin dashboard with lead management and automation logs
- Brevo acknowledgement, notification, and registration confirmation emails
- MongoDB Atlas production storage with an automatic local-development fallback

## Architecture Overview

```mermaid
flowchart LR
    Student([Student / Visitor])
    Browser[HTML, CSS & JavaScript<br/>Pages and AI Widget]
    FastAPI[FastAPI Backend]

    subgraph API["FastAPI API"]
        Auth["Auth<br/>JWT + bcrypt"]
        Courses["Courses"]
        Chat["Chat / RAG"]
        Leads["Leads"]
        Admin["Admin"]
    end

    Mongo[(MongoDB Atlas)]
    Chunks[(knowledge_chunks<br/>Vector Search)]
    Gemini[Google Gemini<br/>3072-D Embeddings]
    Groq[Groq<br/>LLM]
    LangGraph[LangGraph<br/>Lead Qualification]
    Brevo[Brevo<br/>Transactional Email]

    Student --> Browser
    Browser -->|HTTPS / JSON| FastAPI
    FastAPI --> Auth
    FastAPI --> Courses
    FastAPI --> Chat
    FastAPI --> Leads
    FastAPI --> Admin

    Auth --> Mongo
    Courses --> Mongo
    Leads --> LangGraph
    LangGraph --> Groq
    Leads --> Mongo
    Leads --> Brevo
    Admin --> Mongo
    Admin --> Brevo

    Chat --> Gemini
    Chat --> Chunks
    Chunks --> Groq
    Groq --> Chat
```

<details>
<summary>Architecture data flow</summary>

1. The browser serves the public pages and sends JSON requests to the FastAPI application.
2. Course, authentication, enquiry, chat, enrollment, and admin routes process each request.
3. RAG ingestion creates Gemini `gemini-embedding-001` vectors for Markdown knowledge-base documents and stores them in MongoDB Atlas Vector Search.
4. Chat queries are embedded, matched against `knowledge_chunks`, and answered by Groq using retrieved context.
5. Lead submissions are validated, deduplicated, classified with LangGraph, persisted in MongoDB, and processed through Brevo.

</details>

---

## Project Structure

```text
AI_Email_Automation/
├── backend/
│   ├── main.py                  # FastAPI entry point + static frontend serving
│   ├── config.py                # Environment configuration and usage limits
│   ├── routes/                  # auth, courses, chatbot, leads, enrollment, admin
│   ├── agents/                  # LangGraph lead qualification workflow & state
│   ├── rag/                     # Gemini embeddings, Atlas Vector Search & ingestion CLI
│   ├── automation/              # Brevo HTTPS client & idempotent email workflows
│   ├── database/                # MongoDB Atlas manager, dev fallback & seeding
│   └── security/                # bcrypt password hashing, JWT & role dependencies
├── frontend/
│   ├── index.html               # Branded homepage + enquiry form
│   ├── courses.html             # Searchable & filterable course catalogue
│   ├── course-details.html      # Dynamic syllabus & prerequisites page
│   ├── login.html               # Student & admin login + student registration
│   ├── student-dashboard.html   # Student enquiry & enrolment status view
│   ├── admin-dashboard.html     # Protected KPI, Chart.js, leads & logs dashboard
│   ├── components/              # Reusable floating Learnova AI Assistant markup
│   ├── css/                     # Blue-and-white design system & chatbot styles
│   ├── js/                      # API client, chatbot widget, enquiry & admin scripts
│   └── assets/                  # Hero and course thumbnail images
├── knowledge_base/              # Clearly labelled [DEMO] .md courses, FAQs & learning paths
├── tests/                       # Automated pytest suite
├── .env.example                 # Environment variable template (no real secrets)
├── requirements.txt
└── README.md
```

---

## Local Setup & Knowledge Base Indexing

1. **Create and activate a virtual environment**:
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. **Configure environment variables**:
   Copy `.env.example` to `.env` and fill in your credentials:
   - `SECRET_KEY`: Long random secret for signing JWTs.
   - `MONGODB_URI` & `MONGODB_DATABASE`: MongoDB Atlas connection string and database (`learnova`).
   - `MONGODB_VECTOR_COLLECTION` (`knowledge_chunks`) & `MONGODB_VECTOR_INDEX` (`knowledge_vector_index`).
   - `GOOGLE_API_KEY`: Google AI Studio API key for `gemini-embedding-001` (`EMBEDDING_DIMENSIONS=3072`).
   - `GROQ_API_KEY` & `GROQ_MODEL`: Your Groq API key and active model name.
   - `BREVO_API_KEY`, `BREVO_SENDER_EMAIL`, `ADMIN_NOTIFICATION_EMAIL`: Verified Brevo transactional email credentials.
   - `ADMIN_EMAIL` & `ADMIN_PASSWORD`: Initial administrator login seeded at startup if no admin exists yet.

3. **Index Markdown Knowledge Base (`knowledge_base/*.md`) into MongoDB Atlas**:
   ```powershell
   .\venv\Scripts\python.exe -m backend.rag.ingestion
   ```
   Use `--force` whenever you want to re-embed and re-index all `.md` files regardless of file hash:
   ```powershell
   .\venv\Scripts\python.exe -m backend.rag.ingestion --force
   ```

4. **Create the MongoDB Atlas Vector Search Index** (`knowledge_vector_index` on `learnova.knowledge_chunks`):
   ```json
   {
     "fields": [
       {
         "type": "vector",
         "path": "embedding",
         "numDimensions": 3072,
         "similarity": "cosine"
       },
       {
         "type": "filter",
         "path": "category"
       }
     ]
   }
   ```

5. **Run the Learnova server locally**:
   ```powershell
   .\venv\Scripts\uvicorn.exe backend.main:app --reload --reload-dir backend `
     --reload-exclude "**/venv/**/*.py" --reload-exclude "**/.venv/**/*.py" `
     --reload-exclude "**/__pycache__/**/*.py" --reload-exclude "**/.pytest_cache/**/*.py" `
     --host 127.0.0.1 --port 8000
   ```
   Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

---

## Running Tests

```powershell
.\venv\Scripts\pytest.exe -v
```

---

## Deploying via GitHub & Render

1. **Push to GitHub** (ensure `.env` is ignored by `.gitignore`):
   ```powershell
   git init
   git add .
   git commit -m "Learnova with Gemini 3072 embeddings and MongoDB Atlas Vector Search"
   git branch -M main
   git remote add origin https://github.com/<your-username>/<your-repo>.git
   git push -u origin main
   ```
2. **Prepare MongoDB Atlas**:
   - Allow Render outbound access under Atlas **Network Access**.
   - Run `python -m backend.rag.ingestion --force` to populate `knowledge_chunks`.
   - Create `knowledge_vector_index` (3072 dimensions, cosine) on `learnova.knowledge_chunks` and confirm its status is **Active**.
3. **Create Render Web Service**:
   - Connect your GitHub repository (`main` branch).
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path:** `/api/health`
   - Add all environment variables from `.env.example` (`APP_ENV=production`, `MONGODB_URI`, `GOOGLE_API_KEY`, `EMBEDDING_DIMENSIONS=3072`, `GROQ_API_KEY`, `BREVO_API_KEY`, `SECRET_KEY`, `FRONTEND_ORIGIN`, etc.).

---

## Operational Notes & Known Limitations

- **Markdown-Only Knowledge Source:** RAG indexing only reads `.md` files inside `knowledge_base/` (`courses/`, `faqs/`, `learning_paths/`).
- **Demo Course Content:** Course listings in `knowledge_base/` and seeded database records are clearly labelled `[DEMO]` until verified Codenixia course fees, live batch schedules, and placement-support policies are provided.
- **No Unverified Claims:** The AI Assistant does not invent fees, discounts, schedules, or job placement guarantees. Submitting an enquiry does not automatically confirm registration, enrolment, or payment.
