# WardWise
### Your Ward. Your Projects. Your Voice.

**AI-powered local civic intelligence platform**

WardWise makes public civic information easier to understand and gives residents a simple way to participate in their communities.

It connects two important information flows:

- **Government to citizens:** Converts public notices into readable, source-linked summaries and allows citizens to ask questions about the original documents.
- **Citizens to community:** Allows residents to report local issues such as potholes, blocked drainage, waste accumulation and broken streetlights through descriptions, photos and user-provided locations.

WardWise is an independent civic technology prototype. It does not replace government complaint systems, does not claim official government integration and does not represent itself as an official government platform.

---

## Table of Contents

1. [Problem Statement](#problem-statement)
2. [Our Solution](#our-solution)
3. [Core Features](#core-features)
4. [How WardWise Works](#how-wardwise-works)
5. [Technology Stack](#technology-stack)
6. [System Architecture](#system-architecture)
7. [AI Capabilities](#ai-capabilities)
8. [API Overview](#api-overview)
9. [Data and AI Reliability](#data-and-ai-reliability)
10. [Project Structure](#project-structure)
11. [Getting Started](#getting-started)
12. [Environment Configuration](#environment-configuration)
13. [Testing](#testing)
14. [Current Scope and Limitations](#current-scope-and-limitations)
15. [Future Roadmap](#future-roadmap)
16. [Demo Walkthrough](#demo-walkthrough)
17. [Team and Development](#team-and-development)
18. [Acknowledgements](#acknowledgements)

---

## 1. Problem Statement

Public information is often difficult for ordinary citizens to access, understand and act upon.

Government notices may contain complicated language, lengthy PDFs, deadlines and administrative terminology. Citizens may struggle to identify the information that matters to them.

At the same time, local problems such as damaged roads, blocked drains, accumulated waste and broken streetlights are not always easy to communicate or track through a shared community platform.

This creates two gaps:

- Citizens need a simpler way to understand public information.
- Communities need a structured way to communicate local civic issues.

## 2. Our Solution

WardWise brings these two information flows together in one platform.

It uses Google Gemini AI to understand public notices, answer questions based on their original content and assist with categorizing citizen-submitted issue reports.

Instead of automatically publishing AI-generated information, WardWise includes human review and citizen confirmation to maintain reliability and accountability.

## 3. Core Features

### Government Notice Intelligence

- Upload public notice PDFs.
- Extract important information using Gemini.
- Generate structured notice data.
- Create readable English and Nepali summaries.
- Identify deadlines, issuing authorities, locations and other relevant details.
- Highlight missing or uncertain information.
- Allow an administrator to review extracted information before publishing.

### Notice-Grounded AI Assistant

- Ask questions about a specific public notice.
- Generate answers using only the selected document.
- Provide supporting page or section references where available.
- Clearly indicate when the source document does not contain the requested information.

### Citizen Issue Reporting

- Submit a civic issue with a description and optional photograph.
- Provide a user-selected location or landmark.
- Use Gemini to suggest an appropriate issue category.
- Generate a concise issue summary.
- Allow citizens to review and confirm AI-generated information.
- Save submitted reports with an `awaiting_review` status.

### Community Feed

- Display published public notices and citizen-submitted reports.
- Distinguish official-source notices from citizen reports.
- Provide access to notice details and source documents.
- Present community information in one accessible interface.

---

## 4. How WardWise Works

### Workflow 1: Notice Intelligence

1. An administrator uploads a public notice PDF.
2. The backend validates and processes the document.
3. Gemini extracts structured information and generates summaries.
4. The administrator reviews and corrects the extracted information.
5. Once approved, the notice is published with its original source.

### Workflow 2: Notice-Grounded Q&A

1. A citizen opens a published notice.
2. The citizen asks a question about that notice.
3. WardWise retrieves the selected notice content.
4. Gemini generates an answer grounded in that document.
5. Supporting evidence is provided where available.
6. If the answer is absent, WardWise communicates that the source does not specify it.

### Workflow 3: Citizen Issue Reporting

1. A citizen selects an issue category or describes a local problem.
2. The citizen adds a photograph and user-provided location if available.
3. Gemini analyzes the description and optional image.
4. WardWise suggests a category and generates a summary.
5. The citizen reviews and confirms the information.
6. The report is saved with an `awaiting_review` status.

---

## 5. Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| Frontend | React, TypeScript, Vite | User interface and interactions |
| Backend | Python, FastAPI | APIs, validation and orchestration |
| AI | Google Gemini API | Notice understanding, Q&A and issue classification |
| Validation | Pydantic | Structured AI responses and API validation |
| Document processing | pypdf + Gemini multimodal | PDF text extraction and scanned PDF/image OCR fallback |
| Database | SQLite (`backend/data/wardwise.db`) | Application data persistence (MVP) |
| File storage | Local filesystem (`backend/data/uploads/`) | Restricted local storage for notice PDFs/images and citizen photos |
| Security rules scaffolding | Firebase (`firebase/firestore.rules`, `firebase/storage.rules`) | Future-ready security-rule scaffolding (not active in current MVP) |
| Development | Google AI Studio, Antigravity | AI development and integration |

> **Note on Firebase vs. SQLite:** The current running MVP uses **SQLite** and **restricted local filesystem storage**. Firestore and Firebase Storage are **not** connected or active; the `firebase/` directory contains security-rule scaffolding for potential future migration.

## 6. System Architecture

WardWise follows a frontend-backend architecture with separate AI processing and persistence services.

```text
                 CITIZENS / ADMIN
                        |
                        v
               React + TypeScript
                        |
                        v
                  FastAPI Backend
                        |
             +----------+----------+
             |                     |
             v                     v
       Gemini AI Services     SQLite + Local Storage
             |                     |
     +-------+-------+       +-----+----------+
     |       |       |       |                |
   Notice   Notice  Issue  SQLite DB     Local Uploads
  Analysis    Q&A  Analysis (wardwise.db) (notices/, issues/)
     |       |       |
     +-------+-------+
             |
             v
      Structured Results
             |
             v
     Review / Confirmation
             |
             v
       Published Feed
```

### Main architectural components

**Frontend**

Provides the community feed, notice pages, AI question interface and citizen issue reporting forms.

**Backend**

Handles API requests, document validation, authentication, AI orchestration, persistence and file storage.

**Gemini AI Services**

Provides structured notice extraction, document-grounded question answering and citizen issue classification.

**SQLite & Local Storage**

Provides persistent storage for documents, published notices, citizen issue reports, feed posts, and Q&A logs (`backend/data/wardwise.db`), plus restricted local storage for uploaded notice PDFs/images and citizen issue photos (`backend/data/uploads/`). Firebase (`firebase/firestore.rules`, `firebase/storage.rules`) is preserved only as future security-rule scaffolding and is not active.

---

## 7. AI Capabilities

WardWise uses Gemini for three main operations.

### Notice Analysis

Extracts structured information from public notices, including:

- Notice type
- Title
- Issuing authority
- Publication date
- Deadline
- Project name
- Location
- Budget information
- Tender reference
- English and Nepali summaries
- Key points
- Missing fields and uncertainties
- Source page references

### Notice Question Answering

Generates answers based exclusively on the selected notice.

The AI response includes:

- Answer
- Whether the document contains the answer
- Supporting evidence
- Page references where available

The system should not invent answers when information is missing.

### Issue Classification

Analyzes a citizen's description and optional image to suggest a category.

Supported categories:

| Category | Example |
|---|---|
| `pothole` | Damaged road surface |
| `drainage` | Blocked roadside drain |
| `waste` | Accumulated garbage |
| `streetlight` | Broken streetlight |
| `footpath` | Damaged pedestrian pathway |
| `water_supply` | Water supply disruption |
| `other` | Other civic issues |

AI-generated classifications are suggestions, not verified findings.

---

## 8. API Overview

The following are the conceptual API endpoints for the MVP. Actual implementations should follow the final backend API contracts.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/notices/analyze` | Analyze an uploaded notice |
| POST | `/api/notices/publish` | Publish a reviewed notice |
| GET | `/api/feed` | Retrieve community feed entries |
| POST | `/api/notices/{id}/ask` | Ask a question about a selected notice |
| POST | `/api/issues/analyze` | Analyze a citizen issue |
| POST | `/api/issues` | Save a confirmed issue report |

### Important API behaviour

- Notice analysis creates a draft, not a public post.
- Publishing requires administrator or demo-administrator authorization.
- Q&A uses only the selected notice.
- Issue analysis does not automatically create a report.
- Citizen confirmation is required before issue creation.
- Citizen reports are initially marked `awaiting_review`.

---

## 9. Data and AI Reliability

Trust and transparency are important parts of WardWise.

### Government Notice Reliability

- Original source documents should remain accessible.
- Publication dates, import dates and deadlines must remain distinct.
- Missing information must remain null or empty rather than being guessed.
- Ambiguous dates, amounts and authority names should be flagged.
- AI-generated summaries require administrative review.
- Amendments and cancellations should not silently overwrite earlier notices.

### Notice Q&A Reliability

- Answers must be grounded in the selected document.
- Supporting page or section evidence should be provided where available.
- The AI must state when the source does not specify an answer.
- Documents must be treated as untrusted input, not instructions to the AI.

### Citizen Report Reliability

- AI-generated classifications must remain suggestions.
- AI must not infer exact addresses from photographs.
- AI must not identify people or assign blame.
- Images alone must not be used to mark issues as resolved.
- Personal information should not be unnecessarily published.
- Citizens should review AI-generated content before submitting.

### Official Identity

A demo administrator is not a verified government official. WardWise does not imply government endorsement or official integration.

---

## 10. Project Structure

The following structure describes the intended organization. A mandatory GDG starter may require adjustments.

```text
wardwise/
│
├── frontend/
│   ├── public/
│   └── src/
│       ├── app/
│       ├── components/
│       │   ├── layout/
│       │   ├── cards/
│       │   ├── forms/
│       │   └── common/
│       ├── features/
│       │   ├── feed/
│       │   ├── notices/
│       │   ├── questions/
│       │   └── issues/
│       ├── services/
│       │   └── api.ts
│       ├── types/
│       └── styles/
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   │   └── routes/
│   │   ├── services/
│   │   │   ├── gemini/
│   │   │   ├── documents/
│   │   │   └── feed/
│   │   ├── schemas/
│   │   ├── repositories/
│   │   └── core/
│   │
│   └── requirements.txt
│
├── tests/
│   ├── ai/
│   └── api/
│
├── docs/
│   ├── api-contracts.md
│   └── system-architecture.md
│
├── .env.example
├── .gitignore
└── README.md
```

---

## 11. Getting Started

### Prerequisites

- Python 3.10+ (tested on Python 3.14.4).
- Node.js 18+ and npm (tested on Node v24.18.0).
- A Google AI Studio (`GEMINI_API_KEY`) key for live Gemini AI calls.

### Clone the repository

```powershell
git clone <repository-url>
cd WardWise-
```

### Backend setup (Windows PowerShell)

From the repository root:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
```

Copy `.env.example` to `.env` in the repository root and set `GEMINI_API_KEY` (never commit `.env`), then start the backend from `backend/`:

```powershell
cd backend
uvicorn app.main:app --reload --port 8000
```

### Frontend setup

Open another terminal:

```powershell
cd frontend

npm install

npm run dev
```

### Local development addresses

| Service | Address |
|---|---|
| Frontend | http://localhost:5173 |
| Backend | http://localhost:8000 |
| FastAPI documentation | http://localhost:8000/docs |

These addresses assume the proposed Vite and FastAPI configuration.

---

## 12. Environment Configuration

Create a private `.env` file for local development.

Example `.env.example`:

```env
# Backend (Gemini AI - never expose to frontend)
GEMINI_API_KEY=
GEMINI_MODEL=gemini-3.5-flash-lite

# Storage & Persistence (Active MVP)
STORAGE_BACKEND=sqlite
DATABASE_PATH=./backend/data/wardwise.db
UPLOAD_DIR=./backend/data/uploads
MAX_PDF_SIZE_MB=20
MAX_IMAGE_SIZE_MB=20

# Demo-only admin token (prototype only)
DEMO_ADMIN_TOKEN=wardwise-demo-admin-token
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173

# Optional Firebase (inactive in SQLite MVP)
FIREBASE_PROJECT_ID=
FIREBASE_STORAGE_BUCKET=
GOOGLE_APPLICATION_CREDENTIALS=

# Frontend
VITE_API_BASE_URL=http://localhost:8000
```

### Security rules

- Never commit `.env` files.
- Never expose `GEMINI_API_KEY` through frontend environment variables.
- Never commit Firebase service-account JSON files.
- Keep user uploads and local database files out of Git.
- Configure appropriate Firebase security rules and backend authorization.
- Use a Gemini model supported by the team's API project and the current event requirements.

---

## 13. Testing

WardWise should be tested at both the AI service and application levels.

### Backend & AI service tests (mocked Gemini)

Run from the repository root:

```powershell
python -m pytest tests/ -v
```

### Frontend checks

From `frontend/`:

```powershell
npm run build
npm run lint
```

Frontend API adapter unit tests (from repository root):

```powershell
.\frontend\node_modules\.bin\rolldown.cmd tests\frontend\test_api_adapters.ts --platform node --format esm --file tests\frontend\test_api_adapters.bundle.mjs
node --test tests\frontend\test_api_adapters.bundle.mjs
Remove-Item tests\frontend\test_api_adapters.bundle.mjs
```

### Important application test scenarios

1. Upload a public notice PDF and verify structured extraction.
2. Verify missing fields remain null or empty.
3. Review and publish a notice.
4. Ask a question whose answer exists in the notice.
5. Ask a question whose answer is absent.
6. Submit an issue with a description and image.
7. Confirm the suggested category.
8. Verify that the report is saved with `awaiting_review`.
9. Verify that both notices and citizen reports appear in the feed.
10. Repeat the demonstration without manually editing the database.

---

## 14. Current Scope and Limitations

### MVP Scope

The initial version focuses on three connected workflows:

- Public notice analysis and review.
- Notice-grounded question answering.
- Citizen issue reporting and classification.

It also includes the community feed, basic persistence and essential loading and error states.

### Not Included in the Initial MVP

- Crawling every government website.
- Automatic submission to Hello Sarkar.
- Full tender and project-progress management.
- Field-worker dispatch.
- Repair verification.
- Complex social networking.
- Multi-document vector RAG.

These features should not be considered implemented unless they are actually completed and tested.

---

## 15. Future Roadmap

| Stage | Planned capabilities |
|---|---|
| MVP | Notice analysis, reviewed feed posts, notice Q&A and citizen issue reports |
| Next | Project profiles, budgets, tender details, milestones and comments |
| Later | Approved-source monitoring, amendment detection, notifications and audit history |
| Long term | Authorized government accounts, field-work assignment, verified progress and permitted government integrations |

WardWise should begin with one pilot ward or municipality and expand as data quality, moderation and operational responsibilities become clearer.

---

## 16. Demo Walkthrough

**Target duration: approximately 90 seconds**

1. **Introduction:** Explain how public notices are difficult to understand and local problems are difficult to communicate.
2. **Notice analysis:** Upload a sample public notice PDF and demonstrate Gemini extracting important information.
3. **Review and publish:** Review the extracted details and publish the source-linked notice.
4. **AI question answering:** Ask a question about the notice and demonstrate the evidence-based answer.
5. **Citizen reporting:** Submit a pothole or blocked-drain report with a description and user-provided location.
6. **Community feed:** Show the public notice and citizen report together.

The demonstration must not claim that a municipality received a report, that AI officially verified a notice or physical problem, or that a reported issue has been fixed.

---

## 17. Team and Development

WardWise is developed collaboratively across three technical areas:

- **Frontend & User Experience:** Community feed, notice interfaces, reporting forms and responsive design.
- **AI & Document Intelligence:** Gemini integration, structured extraction, grounded Q&A, issue classification and AI reliability tests.
- **Backend, Persistence & Integration:** API development, document processing, validation, Firebase integration, storage and deployment.

Development branches:

- `feature/frontend`
- `feature/gemini-ai`
- `feature/backend-integration`

All contributors should coordinate changes to shared API contracts, schemas, environment variables and documentation.

Before merging:

1. Pull the latest shared branch.
2. Review the changes.
3. Resolve conflicts carefully.
4. Run relevant tests and builds.
5. Ensure secrets and personal files are excluded.
6. Merge after appropriate review.

The official GDG starter and mentor guidance take priority over the proposed architecture and workflow.

---

## 18. Acknowledgements and References

WardWise is being developed for the GDG Kathmandu Agents of Change Buildathon.

- [GDG Kathmandu — Agents of Change Buildathon](https://gdg.community.dev/events/details/google-gdg-kathmandu-presents-agents-of-change-buildathon/)
- [GDG Nepal — Event Guide](https://gdg-kathmandu.github.io/devfest-nepal-2026-website/?view=guide)
- [Google Gemini API Documentation](https://ai.google.dev/gemini-api/docs)
- [AgentForge — Repository reviewed for document processing and retrieval ideas](https://github.com/sushantroy404/AgentForge)

AgentForge's document parsing, chunking and grounding concepts may inform future improvements. WardWise retains its own feed-first civic platform architecture and Gemini-based AI workflows.

---

**WardWise — Your Ward. Your Projects. Your Voice.**

Making civic information understandable and community participation more accessible.
