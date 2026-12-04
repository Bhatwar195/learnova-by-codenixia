# Learnova — BY CODENIXIA
### AI-Powered Learning and Admissions Platform
*Learn Smarter. Grow Faster.*



<p align="center">   <a href="https://learnova-by-codenixia.onrender.com/index.html">     <img src="https://img.shields.io/badge/Live%20Demo-Explore%20Learnova-2563EB?style=for-the-badge&logo=render" alt="Live Demo">   </a>   &nbsp;   <a href="https://drive.google.com/file/d/1kz3E719paUxChv6tCz1uMxiAWfR9oVYD/view?usp=sharing">     <img src="https://img.shields.io/badge/Project%20Video-Watch%20Demo-DC2626?style=for-the-badge&logo=google-drive" alt="Project Video">   </a> </p>



![Learnova Architecture](./docs/learnova-architecture.svg)

About

Learnova is an AI-powered learning and admissions platform developed by Codenixia. It helps students explore courses, receive intelligent learning guidance, submit enquiries, and connect with automated admissions workflows.

The platform integrates RAG-based AI assistance, intelligent lead qualification, and automated email notifications.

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

## Student Enquiry & Email Automation Workflow

```mermaid
flowchart TD
    A([Student Visits Learnova]) --> B[Explore Courses]
    B --> C[Submit Enquiry Form]
    C --> D[FastAPI Validation]
    D --> E[(MongoDB Atlas)]
    E --> F[LangGraph Lead Qualification]
    F --> G[Groq AI Analysis]
    G --> H[Hot / Warm / Cold Classification]
    H --> I[Update Lead Status in MongoDB]
    I --> J[Brevo Email Automation]
    J --> K[Student Acknowledgement Email]
    J --> L[Admin Notification Email]
    K --> M([Workflow Completed])
    L --> M
```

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
## Operational Notes & Known Limitations

- **Markdown-Only Knowledge Source:** RAG indexing only reads `.md` files inside `knowledge_base/` (`courses/`, `faqs/`, `learning_paths/`).
- **Demo Course Content:** Course listings in `knowledge_base/` and seeded database records are clearly labelled `[DEMO]` until verified Codenixia course fees, live batch schedules, and placement-support policies are provided.
- **No Unverified Claims:** The AI Assistant does not invent fees, discounts, schedules, or job placement guarantees. Submitting an enquiry does not automatically confirm registration, enrolment, or payment.
](https://learnova-by-codenixia.onrender.com/)
