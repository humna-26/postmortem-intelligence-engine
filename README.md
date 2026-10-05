# PostMortem — Incident Post-Mortem Intelligence Engine

An incident management platform that turns scattered tribal knowledge into queryable organizational memory. Built with polyglot persistence (PostgreSQL + MongoDB) to demonstrate advanced database concepts.

## Problem Statement

Engineering teams lose institutional memory around production failures. Post-mortems get written but root causes repeat, action items go incomplete, and connections between incidents go undetected. PostMortem solves this by capturing the full incident lifecycle, surfacing similar past incidents, and tracking accountability.

## Architecture

**Polyglot Persistence Design:**
- **PostgreSQL** — Structured transactional data: incidents, teams, services, postmortems, action items, escalation policies. ACID transactions, complex joins, aggregate analytics.
- **MongoDB** — Semi-structured data: investigation notes (free-form), metric snapshots (schema varies per service type), log snippets (variable format). Append-heavy, rarely updated.

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Relational DB | PostgreSQL 18 |
| Document DB | MongoDB 8.2 |
| Backend API | Python 3.14 + FastAPI |
| DB Drivers | psycopg2 (raw SQL), pymongo |
| Auth | JWT (python-jose) + bcrypt password hashing |
| Frontend | React + Vite + Tailwind CSS + Recharts |
| Data Simulator | Python (seed_data.py) |

## Database Features

- **15 PostgreSQL tables** with CHECK constraints, foreign keys, composite indexes, partial indexes
- **3 MongoDB collections** with compound indexes and text search
- **3 Views**: active incidents, SLA compliance, team dashboard
- **4 Functions**: MTTR computation, SLA status, blast radius (recursive CTE), dynamic search
- **3 Triggers**: audit logging, auto-timeline, auto-timestamp
- **2 Stored Procedures**: escalation engine (cursor-based), similar incident detection (recursive CTE)
- **Materialized View**: analytics summary with 122x speedup over raw query
- **Role-based access control**: 5 roles (admin, manager, lead, senior_engineer, engineer) with permission enforcement at API and UI levels
- **JWT authentication**: login and register via `/api/auth/login`, `/api/auth/register`, `/api/auth/me`; passwords hashed with bcrypt
- **Org hierarchy**: departments → teams → members with promotion/demotion workflows

## Setup Instructions

### Prerequisites
- PostgreSQL 16+ installed and running
- MongoDB 7+ installed and running
- Python 3.12+ with pip
- Node.js 18+ with npm

### Database Setup
```bash
# Create PostgreSQL database
psql -U postgres -c "CREATE DATABASE postmortem;"

# Apply schema
psql -U postgres -d postmortem -f postmortem_schema.sql
```

### Backend Setup
```bash
# Install Python dependencies
pip install -r requirements.txt

# Seed demo data (creates all users with password: password123)
python simulator/seed_data.py --clean

# Start backend server
python -m uvicorn backend.main:app --reload
```

### Frontend Setup
```bash
cd frontend
npm install
npm run dev
```

The app will be available at http://localhost:5173 and will redirect to the login page.

### Auth Endpoints
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/auth/register` | Create a new account |
| POST | `/api/auth/login` | Login, returns JWT token |
| GET  | `/api/auth/me` | Get current user from JWT |

### Demo Users
All seeded users share the password **`password123`**.

| Name | Role | Access |
|------|------|--------|
| Alex Admin | Admin | Full access, manage roles, Dev Mode |
| Eva Nguyen | Manager | Department-wide view |
| Frank Kim | Lead | Team-level access + reopen incidents |
| Sam Wilson | Engineer | Team-level, limited actions |

**Dev Mode** (admin only): toggleable from the sidebar, reveals a user-switcher dropdown for quickly impersonating any user during development or testing. Only visible to users with the `admin` role.

## Project Structure
```
PostMortem/
├── postmortem_schema.sql    # Full PostgreSQL schema
├── requirements.txt         # Python dependencies
├── backend/                 # FastAPI application
│   ├── main.py
│   ├── config.py
│   ├── permissions.py       # RBAC enforcement
│   ├── database/            # PostgreSQL + MongoDB connections
│   │   ├── postgres.py
│   │   └── mongodb.py
│   ├── routes/              # PostgreSQL API endpoints
│   │   ├── incidents.py
│   │   ├── postmortems.py
│   │   ├── action_items.py
│   │   ├── services.py
│   │   ├── teams.py
│   │   ├── departments.py
│   │   ├── users.py
│   │   ├── analytics.py
│   │   ├── tags.py
│   │   ├── escalation.py
│   │   └── timeline.py
│   ├── mongo_routes/        # MongoDB API endpoints
│   │   ├── investigation_notes.py
│   │   ├── metric_snapshots.py
│   │   └── log_snippets.py
│   └── services_layer/      # Business logic
│       ├── blast_radius.py
│       └── similarity.py
├── frontend/                # React + Vite application
│   └── src/
│       ├── App.jsx
│       ├── main.jsx
│       ├── pages/           # Dashboard, Incidents, IncidentDetail,
│       │                    # Analytics, Teams, Members, Departments, Services
│       ├── context/         # UserContext (RBAC state)
│       └── components/      # Layout, Sidebar, Topbar, Modal,
│                            # SeverityBadge, StatusBadge, StatCard, etc.
├── simulator/               # Data seeding script
│   └── seed_data.py
├── scripts/                 # Performance demos + backup reference
│   ├── explain_analyze.py
│   ├── transaction_demo.py
│   ├── materialized_view.py
│   ├── mongo_explain.py
│   └── backup_recovery.sh
├── docs/                    # Performance analysis outputs + ER diagram
│   ├── explain_analyze_output.txt
│   ├── transaction_demo_output.txt
│   ├── materialized_view_output.txt
│   ├── mongo_explain_output.txt
│   └── er_diagram.dbml
└── backups/                 # Backup storage directory
```

## Course: CS-236 Advanced Database Management Systems
**Instructor:** Dr. Ayesha Hakim
**Institution:** NUST School of Electrical Engineering & Computer Science
**Semester:** Spring 2025
**Student:** Humna Tariq (460497)
