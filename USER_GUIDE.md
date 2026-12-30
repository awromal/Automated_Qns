# User Guide — Automated University Question Paper Generation System

This guide explains how to run, use, and demonstrate the web application (built strictly from your project abstract PDF).

---

## 1. What This App Does

Faculty normally create exam papers manually using old papers, which takes time, repeats questions, and causes uneven difficulty and syllabus coverage. This web app:
- Stores previous years' questions organized by **subject, unit, marks, and difficulty level**.
- Uses **lightweight NLP rules (no model training)** to extract questions from PDFs, tag difficulty (**Easy / Medium / Hard**), detect similar/repeated questions (**TF-IDF + cosine similarity**), and find important recurring topics.
- Generates **balanced, non-repetitive question papers** and exports them as printable **A4 PDFs** using **ReportLab**.

---

## 2. How to Start the App (Windows / PyCharm)

Open a terminal inside the project folder (`Automated_Qns`) and run:

```powershell
# 1. Start the server (using the project's Python 3.12 virtual environment)
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8001
```

Then open **`http://127.0.0.1:8001/`** in **Chrome or Edge** (recommended over embedded IDE previews when uploading files).

> **Tip:** Port `8001` is used above in case port `8000` is already busy with another app on your computer.

### First-Time Setup on a New Computer

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env: keep DB_ENGINE=mysql when MySQL/XAMPP is installed,
# or set DB_ENGINE=sqlite for quick local testing without MySQL.
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_phase1
.\.venv\Scripts\python.exe manage.py seed_phase2
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8001
```

### Switching from SQLite to MySQL Later
1. Install and start **MySQL Server** or **XAMPP (MySQL)**.
2. Create an empty database named `automated_qns_db`.
3. Update `.env`:
   ```env
   DB_ENGINE=mysql
   DB_NAME=automated_qns_db
   DB_USER=root
   DB_PASSWORD=your_mysql_password
   DB_HOST=127.0.0.1
   DB_PORT=3306
   ```
4. Re-run `migrate`, `seed_phase1`, and `seed_phase2`.

---

## 3. Demo Login Accounts

| Role | Username | Password |
|---|---|---|
| **Admin (University)** | `admin` | `Admin@1234` |
| **College** | `college_demo` | `College@1234` |
| **Staff (University Staff)** | `staff_demo` | `Staff@1234` |
| **Student** | `student_demo` | `Student@1234` |

*(You can change any password after signing in via **Change Password** in the top bar.)*

---

## 4. Roles Overview (Per Project PDF)

| Role | Features in PDF | Current Status |
|---|---|---|
| **Admin (University)** | Verify colleges, verify course requests, manage staff, departments, courses, subjects, syllabus, notifications, view students & timetable, change password | Login, dashboard, change password, Django Admin ready. Dedicated pages: **Phase 4** |
| **College** | Register, manage profile, view courses & send requests, manage students, manage admissions, view notifications, change password | Login, dashboard, change password ready. Dedicated pages: **Phase 5** |
| **Staff (University Staff)** | View profile, manage timetable, view notifications, view application details, change password | Login, dashboard, change password ready. Dedicated pages: **Phase 6** |
| **Student** | Manage profile, view admission, notifications, timetable, syllabus, **manage old questions using NLP**, **generate question paper**, change password | **Question Bank, PDF Upload + OCR, Paste Text, NLP Analytics, Paper Generator & PDF Export are live now!** Other pages: **Phase 6** |

---

## 5. Step-by-Step Guide (Working Features)

Sign in as **Student** (`student_demo` / `Student@1234`) to use all NLP & paper generation tools.

### A. Upload an Old Question Paper PDF
1. Click **Upload PDF** in the top menu (`/qpaper/upload/`).
2. Select the **Subject**, enter the **Exam year** (e.g., `2024`), and set **Default marks** (used if the PDF doesn't show marks next to each question).
3. Under **PDF file**, either:
   - **Drag and drop** your `.pdf` file onto the dashed box, **or**
   - **Click** the box to browse your computer (max 10 MB).
4. Click **Extract & Analyze PDF**:
   - **Text-based PDFs** are read quickly with `pdfplumber`.
   - **Scanned / image-only PDFs** automatically switch to offline OCR (`RapidOCR`, up to 12 pages) and show a yellow notice reminding you to double-check extracted spelling and marks.
5. On the **Review Extracted Questions** screen:
   - Uncheck any unwanted lines (headers/instructions).
   - Edit question text, **Unit**, **Marks**, or **Difficulty**.
   - If the app flags a **Similar** or **Near-Duplicate** question, choose either **Increment #ID** (tracks how often it was asked without duplicating) or **Save as variant**.
   - Click **Save Selected Questions**.

### B. Paste Question Text (Alternative to PDF)
1. Go to **Upload PDF** → switch to the **Paste Question Text** tab.
2. Pick the **Subject** and **Default marks**.
3. Paste numbered questions (e.g., `1. Define DBMS. [2 Marks]`) and click **Analyze Pasted Questions**.
4. You get the exact same NLP tagging, similarity check, and review screen.

### C. Manage the Question Bank
1. Open **Question Bank** (`/qpaper/bank/`).
2. Search by keyword or filter by **Subject**, **Difficulty**, **Unit**, **Marks**, or **Repeated only**.
3. Click **Add Manually** to type a single question (the app warns you if a similar question already exists and lets you increment its frequency instead).
4. Use **Edit** or **Delete** on any row to maintain clean data.

### D. View NLP Analytics
1. Open **Analytics** (`/qpaper/analytics/`) and choose a subject.
2. Inspect:
   - **Total / Unique / Repeated** counts
   - **Difficulty Pattern** bar chart (Easy / Medium / Hard)
   - **Syllabus Unit Coverage** bar chart
   - **Important Topics** (top TF-IDF recurring keywords)
   - **Frequently Asked & Similar Questions** list with frequency badges (`2×`, `3×`)

### E. Generate a Balanced Question Paper & Download PDF
1. Click **Generate** (`/qpaper/generate/`).
2. Choose **Subject**, **Paper title**, optional **Exam date**, and **Duration (minutes)**.
3. Set section counts and marks (default: **Part A: 5×2**, **Part B: 5×5**, **Part C: 4×10 = 75 Marks**).
4. Set **Difficulty Balance** percentages (Easy + Medium + Hard must total **100%**).
5. Keep **"Avoid repeating questions from the last generated paper"** checked for fresh sets.
6. Check the **Question Bank Readiness** table on the right to see how many `2M / 5M / 10M` questions exist per subject.
7. Click **Generate Question Paper**.
8. On the **Preview** page:
   - Review any yellow **Generation Adjustments** warnings (if the bank lacked an exact unit/difficulty match).
   - Inspect the **Difficulty Balance** and **Unit Coverage** bars.
   - Click **Download PDF** to save a formatted A4 exam paper via **ReportLab**.
   - Click **Regenerate** to create a fresh variation using the same blueprint.
9. Find all past papers under **Papers** (`/qpaper/papers/`).

### F. Adding a New Subject (Before Phase 4)
Right now the dropdown includes 3 seeded BCA subjects (`BCA301`, `BCA302`, `BCA303`). Until the Phase 4 Admin UI is built:
1. Sign in as **Admin** (`admin` / `Admin@1234`).
2. Click **Django Admin (Seed/Setup)** (`/django-admin/`).
3. Under **Academics → Subjects**, click **Add subject**, save it, and add its **Syllabus** units.
4. It immediately appears in **Upload PDF**, **Question Bank**, **Analytics**, and **Generate**.

---

## 6. Common Troubleshooting

| Problem | Fix |
|---|---|
| Wrong app opens on `http://127.0.0.1:8000` | Another program is using port 8000. Run and open **`http://127.0.0.1:8001/`**. |
| Clicking **Choose File** does nothing | Embedded IDE preview windows can block file popups. Open **`http://127.0.0.1:8001/qpaper/upload/`** in Chrome/Edge, or use **Paste Question Text**. |
| First scanned PDF upload feels slow | Normal — `RapidOCR` loads its offline ONNX model once into memory on the first scan. Subsequent scans are faster. |
| OCR has minor spelling errors (e.g., `1o` instead of `10`) | Common on low-resolution scans. Fix them right on the **Review Extracted Questions** table before saving. |
| Generator shows a yellow warning | The subject doesn't have enough questions for every `(unit, difficulty, marks)` slot yet. Add or upload more papers for that subject. |
| Need to reset sample DBMS questions | Run `python manage.py seed_phase2` after deleting questions for `BCA301`. |

---

## 7. Quick Viva Cheat-Sheet

- **How does difficulty detection work?**  
  Rule-based Bloom's verb matching (`qpaper/nlp_utils.py`): *define/list/state* → **Easy**, *explain/compare/discuss* → **Medium**, *analyze/evaluate/design* → **Hard**. If no verb matches, it falls back to marks (`≤2` Easy, `3–6` Medium, `≥7` Hard). Users can override tags during review.
- **How does the app detect repeated/similar questions?**  
  `scikit-learn` **TF-IDF vectorization + cosine similarity** (removing question verbs like *explain/describe/suitable* so paraphrased questions still match). `≥ 0.65` flags as **Similar**; `≥ 0.90` flags as **Near-Duplicate**.
- **How does it handle PDFs (including scanned ones)?**  
  Tries `pdfplumber` first for digital text PDFs. If almost no text is found, it automatically renders pages with `pypdfium2` and reads them with offline `RapidOCR`.
- **How does it generate a non-repetitive, balanced paper?**  
  It converts Easy/Medium/Hard percentages into exact slot targets, iterates syllabus units round-robin, rejects candidates with in-paper cosine similarity `≥ 0.50`, avoids the last generated paper when possible, and falls back gracefully with clear warning notices if the question bank is small.
- **Why is there no ML training?**  
  Transparent NLP rules + TF-IDF require zero labeled training datasets, run fast on normal student laptops, and every decision can be explained clearly in a viva.
