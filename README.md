# Paperly — Automated University Question Paper System

A Django web application for managing university question banks, reusable exam paper templates, department/user hierarchies, and automated balanced question paper generation with A4 PDF export.

---

## What Changed

### 1. Paperly UI/UX Redesign (Light Theme & Mobile-First)
- Rebranded the application from **AUQPG System** to **Paperly** (`paperly.`) with a clean white/light theme, coral primary accent (`#D95626`, WCAG AA contrast), rounded cards, Lucide icons, and a collapsible sidebar + sticky top header.
- Removed unnecessary clutter (live clocks in the sidebar/hero banner, duplicate dropdowns, and raw Django Admin links).
- Improved readability and touch targets across desktop and mobile (`390×844`), including a thumb-friendly mobile bottom navigation bar for Student, Admin, Staff, and College roles.
- Replaced cramped mobile tables with clean, tappable stacked **mobile card lists** (`.mobile-card-list`) on **Question Bank**, **Saved Papers**, **Templates**, **Subjects**, **Users**, and **Dashboard**.
- Fixed the desktop welcome banner layout using a responsive CSS Grid (`.welcome-banner`) so text never wraps awkwardly on PC.
- Updated titles, topbar labels, and accessibility helpers (`visually-hidden`, closed DOM shell, removed hardcoded demo credentials from the login page).

### 2. Reusable Exam Paper Templates
- Added `PaperTemplate` model (`qpaper/models.py`, migration `0003_papertemplate.py`) with:
  - Exam types (`Semester End Exam`, `Internal / Mid-Sem Exam`, `Model Exam`, `Unit Test / Quiz`, `Other`)
  - Scope (`All Departments`, specific `Department`, or specific `Subject`)
  - Part A / B / C counts and marks, duration, Easy/Medium/Hard percentages (validated to sum to 100%)
- Added full CRUD pages under `/qpaper/templates/` for Admin, Staff, and College roles.
- Added a spacious, step-by-step **Generate Paper** workflow (`/qpaper/generate/`) where students pick an exam pattern card to auto-fill all marks, timings, and weightage automatically.
- Added idempotent seed command: `python manage.py seed_templates` (seeds 3 default templates: 75M Semester End, 30M Internal/Mid-Sem, 20M Unit Test).

### 3. Built-In Admin Portal & Department Hierarchy
- Replaced raw Django Admin reliance with native, in-app management pages:
  - **Departments & Courses** (`/manage/departments/`): added `code` and `head` (HOD / Department Authority) to `Department`, with live counts and drill-down links for courses, staff, students, and templates.
  - **Subjects by Department** (`/manage/subjects/`): grouped cleanly as **Department → Course → Subjects**, showing each department's authority and a department filter dropdown built to scale to 23+ departments.
  - **Users & Reporting Hierarchy** (`/manage/users/`): added `department`, `designation` (e.g., HOD, Vice Principal, Senior Faculty, Secretary), and `reports_to` (with circular reporting-chain validation) to `User`. Users are grouped by **University-Wide Leadership** and **Department**.
  - **Migrations applied:**
    - `academics/migrations/0002_department_code_department_head.py`
    - `accounts/migrations/0002_user_department.py`
    - `accounts/migrations/0003_user_designation_user_reports_to.py`
    - `qpaper/migrations/0004_papertemplate_department_alter_papertemplate_subject.py`
    - `qpaper/migrations/0005_alter_generatedpaperquestion_question.py`

### 4. Backend Logic, Scoping & Security Hardening
- **Fail-closed department scoping** across `_scoped_subjects`, `_scoped_templates`, and `_scoped_papers`: non-admin users without a department cannot access or mutate other departments' data.
- **Role-based bank protection**: destructive Question Bank & PDF actions (upload, review, add/edit/delete questions, increment frequency, delete PDF) are restricted to `ADMIN`, `COLLEGE`, and `STAFF` within their department. Students can read the bank, view analytics, generate papers, and manage **only their own** saved papers.
- **Template privilege-escalation fix**: non-admins can no longer promote a department template to university-wide (`department=None`).
- **Protected paper integrity**: switched `GeneratedPaperQuestion.question` from `CASCADE` to `PROTECT` with friendly delete error handling.
- **Scoped dashboards & generator**: Student/Staff/College dashboards show only scoped data; `avoid_last_paper` checks the current user's previous paper instead of other users'; `uploaded_pdf_only` defaults to `False` so first-time generation works immediately.
- **Safe query parsing & admin self-protection**: added ASCII integer parsing (`_parse_pos_int`) to prevent Unicode `.isdigit()` crashes, prevented admins from demoting/deactivating themselves, and replaced hardcoded redirects with `reverse(...)`.

---

## Universal Quick Start (Any OS)

### 1. Clone the repository
```bash
git clone https://github.com/awromal/Automated_Qns.git
cd Automated_Qns
```

### 2. Run the one-command launcher
This automatically creates `.venv` (Python 3.12), installs all dependencies, creates `.env` (SQLite mode if missing), runs migrations, seeds all demo data (`seed_phase1`, `seed_phase2`, `seed_templates`, `seed_bulk_data`), and starts the server.

- **macOS / Linux:**
  ```bash
  chmod +x start.sh
  ./start.sh
  ```
- **Windows (Command Prompt / PowerShell / double-click):**
  ```cmd
  start.cmd
  ```
- **Custom port (optional):**
  - macOS / Linux: `PORT=8002 ./start.sh`
  - Windows CMD: `set PORT=8002 && start.cmd`

### 3. Open in your browser
Go to **`http://127.0.0.1:8001/`** (or whichever `PORT` you chose).

> **Requirement:** Python 3.12+ installed and on your `PATH`. On Windows, `start.cmd` checks the `py -3.12` launcher first and falls back to `python`. On macOS/Linux, `start.sh` uses `uv` if available, or `python3.12` / `python3`.

### Manual Setup (Optional)

```bash
python3.12 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env       # Set DB_ENGINE=sqlite for quick local use
python manage.py migrate
python manage.py seed_phase1
python manage.py seed_phase2
python manage.py seed_templates
python manage.py seed_bulk_data  # Optional: populates 6 depts, 12 courses, 26 subjects, 41+ users, 15 templates, 270+ questions
python manage.py runserver 127.0.0.1:8001
```

Open `http://127.0.0.1:8001/`.

### Seeded Demo Accounts (local testing only)
| Role | Username | Password |
|---|---|---|
| Admin (University) | `admin` | `Admin@1234` |
| College | `college_demo` | `College@1234` |
| Staff (CS Dept Authority) | `staff_demo` | `Staff@1234` |
| Student (CS Dept) | `student_demo` | `Student@1234` |

---

## Before Public Production Deployment
- Set `DJANGO_DEBUG=False`, a strong `DJANGO_SECRET_KEY`, HTTPS/secure cookies/HSTS, static serving (`whitenoise` or Nginx), and authenticated media serving for uploaded PDFs.
- Add edit views + confirmation screens for Departments & Courses, plus a built-in Syllabus management screen.
- Add pagination on Users, Subjects, and Question Bank as data grows across all departments.
