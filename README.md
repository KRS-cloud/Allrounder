# EduPath AI

**Intelligent Academic, Document & Career Intelligence Platform**
*Learn Smarter. Understand Better. Build Your Future.*

Started as a B.Tech CSE (AI & ML) minor project; now growing into one learning app for students from
Class 1 to university (CBSE / ICSE / State Boards, B.Tech, B.Sc, B.Com, BA, BCA, MBA). All modules share one student profile:

| Module | What it does | Status |
|---|---|---|
| Syllabus | Class 1-12 and degree courses: subjects, chapters, and AI study tools per chapter (summary, important questions, MCQs, flashcards, mind map, flowchart) | Done (Phase 8) |
| Doubt solver | Ask any study question; step-by-step answer at the student's level, can use their own notes | Done (Phase 8) |
| Study planner | Day-by-day timetable from subjects and exam date, with revision days and progress ticks | Done (Phase 8) |
| DocuMind AI | Document summaries, Q&A (RAG), quizzes, mind maps from your own notes | Done (Phase 2, 8) |
| EduPredict | Academic performance analysis with ML | Done (Phase 3) |
| CareerMap AI | Resume skills, career match (26 careers across Science, Commerce and Arts), skill gaps, roadmap | Done (Phase 4, 8) |

**Phase 1 (done):** Flask app, PostgreSQL database, register/login/logout, student profile, dashboard.
**Phase 2 (done):** DocuMind AI – secure uploads, text extraction, keywords, summaries, quizzes, flashcards and Q&A with page references.
**Phase 3 (done):** EduPredict – marks entry, SGPA/CGPA, strong/weak subjects, charts, a measured ML model and explainable recommendations.
See [DEVELOPMENT_CHECKLIST.md](DEVELOPMENT_CHECKLIST.md) for what is done and what is pending.

## Documents for your submission

- [Project report](docs/PROJECT_REPORT.md)
- [Diagrams: architecture, use case, ER, sequence, class](docs/DIAGRAMS.md) (PNG files in `docs/diagrams/`)
- [Test results](docs/TEST_RESULTS.md)
- [Deploy on Render](docs/DEPLOYMENT.md)
- [ML model card](ml/edupredict/MODEL_CARD.md)
- [Development checklist](DEVELOPMENT_CHECKLIST.md)

## Project structure

```
app/
  __init__.py          create_app(): builds the app, registers blueprints, error pages, security headers
  config.py            settings read from .env (Development / Production / Testing)
  extensions.py        db, migrate, login_manager, csrf
  models/              user.py (User), student_profile.py (StudentProfile)
  auth/                register, login, logout (forms.py + routes.py)
  profile/             view and edit own profile
  dashboard/           landing page and dashboard
  modules/
    documind/          Phase 2
    edupredict/        Phase 3
    careermap/         Phase 4
  services/            shared logic: profile_service.py, security.py (intelligence engine goes here later)
  templates/           Jinja2 HTML pages (Bootstrap 5)
  static/              CSS, and Bootstrap files stored locally (no CDN needed)
migrations/            database migrations (Flask-Migrate / Alembic)
tests/                 pytest tests
run.py                 entry point
```

## Setup (Windows, macOS or Linux)

You need **Python 3.11+** and **PostgreSQL 14+**.

1. **Create the database** (in `psql` as the postgres user):
   ```sql
   CREATE USER edupath WITH PASSWORD 'choose_a_password';
   CREATE DATABASE edupath OWNER edupath;
   CREATE DATABASE edupath_test OWNER edupath;
   ```
2. **Create a virtual environment and install packages:**
   ```bash
   python -m venv venv
   # Windows: venv\Scripts\activate      macOS/Linux: source venv/bin/activate
   pip install -r requirements.txt
   ```
3. **Create your `.env` file:** copy `.env.example` to `.env`, put your password in the two database URLs,
   and set a new `SECRET_KEY`:
   ```bash
   python -c "import secrets; print(secrets.token_hex(32))"
   ```
   Never commit `.env` to GitHub (it is already in `.gitignore`).
4. **Create the tables:**
   ```bash
   flask --app run db upgrade
   ```
5. **Run the app:**
   ```bash
   flask --app run run --debug
   ```
   Open http://127.0.0.1:5000 and create an account.
6. **(Optional) Create an admin account.** Admins are only created from the command line, never from the website:
   ```bash
   flask --app run create-admin
   ```

## Database: PostgreSQL or SQLite

SQLite is the default for local use (no install needed). `.env.example` already has:
```
DATABASE_URL=sqlite:///edupath.db
```
Run `flask --app run db upgrade` once to create the tables. If `DATABASE_URL` is missing in development,
the app also falls back to this SQLite file. For a real deployment, use PostgreSQL
(`DATABASE_URL=postgresql://user:password@host:5432/edupath`).

## DocuMind AI: how it works (simple version)

1. **Upload** – the file is checked (real type, size, no macros/scripts), saved with a random name in a private folder.
2. **Read** – text is extracted page by page (PyMuPDF, python-docx, python-pptx).
3. **Understand** – headings, keywords (TF-IDF) and document type are detected, with the reason shown.
4. **Chunk** – text is split into ~900-character passages that remember their page and section.
5. **Search** – a question is matched against the student's own passages (TF-IDF, or Sentence Transformers + FAISS).
6. **Answer** – with an LLM key: the AI model (Gemini or Claude) answers using only those passages and cites them as [S1], [S2].
   Without a key: the best-matching sentences are shown. If nothing matches well enough, the app says
   **"Not found in your documents"** instead of guessing.

**ML model vs LLM:** EduPredict (Phase 3) trains its own ML models on a dataset and reports measured metrics.
The LLM (Gemini or Claude) is a pre-trained model we only call through an API; we do not train it, and every LLM result is labelled.

**Forgot password:** set `MAIL_SERVER`, `MAIL_USERNAME`, `MAIL_PASSWORD` and `MAIL_FROM` in `.env` to email reset
links. Without them (in development) the link is printed in the server log so you can still test it.

**Syllabus data** lives in `app/modules/syllabus/data/tracks.json`. It is a starter set (NCERT/CBSE pattern for school,
common subjects for degrees). Add a board or course by adding a "track" to that file; no code change is needed.

**Optional AI key:** turn on LLM summaries, quizzes, mind maps and the doubt solver with one of these in `.env`:

| Provider | Settings in `.env` | Cost |
|---|---|---|
| Google Gemini | `LLM_PROVIDER=gemini` and `GEMINI_API_KEY=...` (get it at aistudio.google.com/apikey) | Free tier (daily limits) |
| Claude (Anthropic) | `LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY=...` | Paid |

The default models are `gemini-3.8-flash` and `claude-opus-5-5`; change them with `LLM_MODEL`. Restart the app after
editing `.env`. Without a key, everything still works using extractive methods. The key stays on the server and is
never sent to the browser. On Gemini's free tier, Google may use your prompts to improve its products, so do not
send private documents through it.

**Optional better search:** `pip install sentence-transformers` and set `EMBEDDING_BACKEND=sentence-transformers`
(downloads a ~90 MB model once). Without it, keyword search (TF-IDF) is used.

**Licence note:** PyMuPDF is AGPL-3.0 licensed. That is fine for a college project; a commercial product would need a commercial licence or another PDF library.

## CareerMap AI: how it works (simple version)

1. Upload your resume. It goes through the same safety checks as DocuMind uploads.
2. The parser finds sections (Skills, Projects, Experience...) and matches skill names from
   `app/modules/careermap/data/skills.json`. No AI guessing: every skill found is a real word in your resume.
3. Each career in `careers.json` lists the skills it needs, with weights. Your score is
   skills 60% + marks in related subjects 20% + interests 10% + text similarity 10%. The page shows every part.
4. Pick a career to get a roadmap: missing skills become tasks, known skills are pre-ticked. Tick tasks to track progress.

## Intelligence engine (Phase 5)

`app/services/intelligence.py` joins the three modules. It builds one snapshot of a student
(documents, marks, ML predictions, skills, career matches, roadmaps) and turns it into
ranked "next steps". Example: if you scored 40% in Machine Learning, your best career match
is Data Scientist, and you uploaded ML notes, the top step is "Improve Machine Learning: it
matters for Data Scientist", with a link to make a quiz from those notes.
The same data makes the **Development report** page, which you can save or print as PDF.

## EduPredict: the ML model

Retrain the models (takes a few seconds; also needed if you change your scikit-learn version):
```bash
python -m ml.edupredict.train
```
This reads the real dataset in `ml/edupredict/data/`, compares several algorithms, saves the chosen models to
`ml/edupredict/models/` and writes all measured scores to `metrics.json` and `MODEL_CARD.md`.
See `ml/edupredict/MODEL_CARD.md` for the results and their limits.

## Run the tests

```bash
python -m pytest -q
```
Tests use the database in `TEST_DATABASE_URL`, or an in-memory SQLite database if it is not set. **Warning:** the tests delete and recreate all tables in that
database, so never point it at your real database.

## Changing the database

After you change a model in `app/models/`, create and apply a migration:
```bash
flask --app run db migrate -m "describe the change"
flask --app run db upgrade
```

## Admin

Create an admin account from the command line (never from the website):
```bash
flask --app run create-admin --name "Admin" --email admin@example.com --password "a-strong-password"
```
Admins see totals only. They can disable accounts and edit career descriptions, but cannot open any
student's documents, marks or reports.

## Security in Phase 1

- Passwords are hashed with scrypt (Werkzeug). Plain passwords are never stored.
- CSRF protection on every form (Flask-WTF). Logout is a POST request, so other sites cannot log you out.
- All database access goes through SQLAlchemy, which prevents SQL injection.
- Jinja2 escapes all user input in HTML, which prevents XSS.
- Login gives the same error for a wrong email or a wrong password.
- Redirects after login only go to pages on this site (no open redirects).
- A student can only view and edit their own profile (there is no profile id in the URL to change).
- Secret key and database password come from `.env`, never from code.
- Secure cookie settings, `X-Frame-Options`, `X-Content-Type-Options` and `Referrer-Policy` headers.
- Uploads: real file-type check, 10 MB limit, macro/script/zip-bomb blocking, random private file names, owner-only download and delete.
- Rate limits on login, registration, uploads and AI features.
- One student's documents are never searched for another student (tested).
