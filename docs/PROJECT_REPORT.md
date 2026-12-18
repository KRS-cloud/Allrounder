# EduPath AI: An Integrated AI Platform for Document Intelligence, Academic Performance Analysis and Career Guidance

*B.Tech CSE (AI & ML) minor project report. Every number in this report was measured from the code in this repository.
Diagrams are in [DIAGRAMS.md](DIAGRAMS.md) (PNG copies in `docs/diagrams/`), test results in [TEST_RESULTS.md](TEST_RESULTS.md).*

**Tagline:** Learn Smarter. Understand Better. Build Your Future.

---

## Abstract

Students keep their study notes, marks and career plans in separate places, so no tool sees the whole picture.
EduPath AI is a web platform that joins three modules. **DocuMind AI** turns a student's own notes into summaries,
quizzes and cited answers using retrieval-augmented generation (RAG). **EduPredict** analyses marks, computes SGPA/CGPA and
uses machine-learning models trained on a public dataset to flag subjects at risk. **CareerMap AI** reads a resume,
matches the student to career profiles with a transparent score, finds skill gaps and builds a learning roadmap.
A central **intelligence engine** combines all three, so advice such as "Improve Machine Learning: it matters for your best
career match, and your uploaded notes cover it" becomes possible. The system is built with Flask, SQLAlchemy and
PostgreSQL (SQLite for local use), scikit-learn, TF-IDF / Sentence-Transformer embeddings with FAISS, and an optional
Claude LLM. It is tested with 75 automated tests that pass on both PostgreSQL and SQLite.

## 1. Introduction

### 1.1 Problem
- Notes are long and students do not know what to revise first.
- Marks are seen one subject at a time; trends and risks are not visible early.
- Career advice is generic and not linked to the student's real skills or marks.

### 1.2 Objectives
1. Let students upload notes safely and get summaries, quizzes and answers that come only from their own documents.
2. Analyse marks (SGPA/CGPA, strengths, weaknesses) and predict risk with an honestly evaluated ML model.
3. Extract skills from a resume, match careers with an explainable score, show the skill gap and a roadmap.
4. Combine all modules into one dashboard and one development report.
5. Keep every student's data private and secure.

### 1.3 Scope
Web application for students, with an admin role that sees only totals. Runs on Windows/macOS/Linux, deployable to Render.

## 2. Technology used

| Layer | Technology | Why |
|---|---|---|
| Backend | Python 3.13, Flask 3 (app factory + blueprints) | Simple, modular, well known in colleges |
| Database | PostgreSQL 16 (production), SQLite (local) via SQLAlchemy 2.1 + Alembic | Same code on both |
| Auth & security | Flask-Login, Flask-WTF (CSRF), Flask-Limiter, scrypt password hashing, CSP | Standard, tested |
| Documents | PyMuPDF, python-docx, python-pptx | Read PDF, DOCX, PPTX, TXT |
| Retrieval | TF-IDF (default) or Sentence-Transformers + FAISS | Works offline; dense search optional |
| ML | scikit-learn, pandas, joblib | Classic, explainable models |
| LLM (optional) | Claude API (`claude-opus-5-5`) | Better answers when a key is set |
| Frontend | Bootstrap 5.3, Bootstrap Icons, Chart.js 4 (all served locally), custom motion CSS | Responsive, animated, no CDN |
| Deployment | gunicorn, Render Blueprint (`render.yaml`) | One-click deploy |

## 3. System design

The architecture diagram (DIAGRAMS.md §1) shows the browser talking to one Flask app. Each module is a blueprint.
All modules write to one database; uploaded files live in a private folder per student, outside the web root.
The intelligence engine (`app/services/intelligence.py`) reads every module's data for one student and produces
the dashboard's next steps and the development report. The ER diagram (§3) shows 14 tables; every student-owned table
has a `student_id` foreign key with `ON DELETE CASCADE`.

### ML vs LLM in this project (simple explanation)
- **Machine learning (EduPredict):** a small model learns patterns from past students' numbers (internal marks,
  past failures) and outputs a probability. It is fast, cheap, runs offline and can be measured with accuracy, F1 etc.
- **LLM (DocuMind, optional):** a large language model writes fluent text. It is only given the student's own
  document passages and must cite them ([S1], [S2]). If no key is set, or the call fails, the app uses
  extractive methods (it picks real sentences from the notes). Every result is labelled with the method used.

## 4. Modules

### 4.1 DocuMind AI
1. **Safe upload:** extension allow-list, file-signature (magic bytes) check, 10 MB limit, PDF JavaScript/launch
   actions and encryption blocked, DOCX/PPTX zip-bomb and macro checks, UTF-8 check for TXT, SHA-256 duplicate detection,
   random stored file names, per-student quota. Downloads are owner-only and sent as attachments.
2. **Processing:** text and headings extracted per page/slide/section; document type detected with reasons;
   keywords by TF-IDF; text split into overlapping chunks.
3. **Search and Q&A (RAG):** question compared with chunks (TF-IDF cosine, or dense vectors + FAISS). Below a
   relevance threshold the answer is "Not found in your documents", which prevents made-up answers.
4. **Summary:** extractive (TF-IDF centroid) or LLM. **Quiz:** MCQs, short questions and flashcards generated by
   rules from key terms, with an interactive practice mode.

### 4.2 EduPredict
- Marks per subject (internal, external, assignment, attendance) → percentage, grade on a 10-point scale, SGPA, CGPA, trend.
- **Dataset:** UCI Student Performance (Portuguese course), 649 students, CC BY 4.0. Features: internal marks %, past failures.
  Risk = final grade below 50% (100 students, 15.4%).
- **Method:** 60/20/20 stratified split (seed 42). Several models compared on the validation set, the best refit on
  train+validation, then tested **once** on the test set.

| At-risk classifier (validation) | Accuracy | Precision | Recall | F1 |
|---|---|---|---|---|
| Baseline (always "not at risk") | 0.846 | 0.000 | 0.000 | 0.000 |
| Logistic Regression | 0.923 | 0.679 | 0.950 | 0.792 |
| Decision Tree (selected) | 0.931 | 0.720 | 0.900 | 0.800 |
| Random Forest | 0.931 | 0.720 | 0.900 | 0.800 |
| Gradient Boosting | 0.931 | 0.720 | 0.900 | 0.800 |

**Test set (Decision Tree):** accuracy 0.877, precision 0.562, recall 0.900, F1 0.692, ROC-AUC 0.933;
confusion matrix TN 96, FP 14, FN 2, TP 18. 5-fold CV F1 0.758 ± 0.061.

| Final-score regressor (validation) | MAE | RMSE | R² |
|---|---|---|---|
| Baseline (average) | 12.78 | 16.63 | -0.003 |
| Linear Regression | 4.31 | 6.55 | 0.845 |
| Gradient Boosting (selected) | 4.30 | 6.37 | 0.853 |

**Test set (Gradient Boosting):** MAE 5.07 points, RMSE 8.47, R² 0.774 (baseline MAE 13.00).

Because the dataset is not from Indian engineering colleges, predictions are shown as **experimental**.

### 4.3 CareerMap AI
- **Resume parser (rule based):** finds sections, contact details and skills from a 63-skill list with aliases.
  Level: listed = Beginner, used in a project/job = Intermediate, used 3+ times or certified = Advanced.
  Skills a student sets by hand are never overwritten.
- **Matching score (0–100):** skills 60% (weighted by importance and level), marks in related subjects 20%,
  interests 10%, TF-IDF text similarity 10%. Parts with no data are left out and the rest re-weighted.
  Every score shows its parts and reasons.
- **Skill gap and roadmap:** missing skills sorted by stage and priority, turned into tasks with free official
  learning links; known skills are pre-ticked; weak related subjects are added. Progress is saved per task.

### 4.4 Intelligence engine and dashboard
`snapshot()` gathers one student's documents, marks, predictions, skills, career matches and roadmaps.
`suggestions()` turns them into ranked next steps using fixed, documented priority rules
(e.g. 100 = weak subject that the best-match career needs; 90 = weak subject with your own notes to revise from).
Each step shows the modules it used and why. The dashboard shows next steps, an academic overview with an SGPA chart,
career direction and roadmap progress. The development report can be saved to history and printed as PDF.

### 4.5 Admin and privacy
Admins (created only from the command line) see platform totals, can disable accounts and edit or hide careers.
They cannot open any student's documents, marks, answers or reports (tested). Students can change their password,
download all their data as JSON, and delete their account with all files.

## 5. Security summary
Password hashing (scrypt), CSRF tokens on every form, login rate limiting, generic login errors, safe redirects,
SQLAlchemy (no SQL injection), Jinja2 auto-escaping (no XSS), Content-Security-Policy with a per-request nonce,
X-Frame-Options DENY, nosniff, secure cookies in production, logout clears the session, every query filtered by the
logged-in student's id, file checks listed in 4.1, secrets only in `.env` (git-ignored) or the host's dashboard.

## 6. Testing
75 automated tests (pytest) cover login, CSRF, every DocuMind format and every rejected file type, duplicate and
scanned PDFs, RAG answers and "not found", LLM path with a fake LLM and its fallback, FAISS search, rate limiting,
SGPA/CGPA maths, predictions, resume parsing, career scores, roadmaps, the intelligence engine, admin limits,
cross-student access on every URL with an id, security headers, data export and account deletion.
**Result: 75 passed on PostgreSQL 16 and 75 passed on SQLite.** Full list: [TEST_RESULTS.md](TEST_RESULTS.md).

## 7. Limitations
- EduPredict's dataset is from Portuguese schools; predictions are experimental.
- The resume parser is rule based; unusual layouts can miss skills (students can add them by hand).
- Scanned (image-only) PDFs are detected but not read (no OCR yet).
- The live LLM was not tested with a real key during development; it was tested with a fake LLM.
- On Render's free plan, uploaded files are lost on restart (see DEPLOYMENT.md).

## 8. Future scope
OCR for scanned notes; training EduPredict on real (anonymised, consented) data from our own college; spaCy-based
resume parsing; email reminders for roadmap tasks; a mobile app; teacher dashboards with consent.

## 9. Conclusion
EduPath AI shows that documents, marks and career data become much more useful together. All three modules work,
are tested, explain their results, and keep each student's data private. The ML results are measured honestly
against baselines, and the system works without any paid service, with an optional LLM for better text.

## References
1. P. Cortez and A. Silva, "Using Data Mining to Predict Secondary School Student Performance", 2008. UCI Machine
   Learning Repository: Student Performance dataset (CC BY 4.0).
2. P. Lewis et al., "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks", NeurIPS 2020.
3. N. Reimers and I. Gurevych, "Sentence-BERT", EMNLP 2019.
4. J. Johnson, M. Douze and H. Jégou, "Billion-scale similarity search with GPUs" (FAISS), 2017.
5. F. Pedregosa et al., "Scikit-learn: Machine Learning in Python", JMLR 2011.
6. Flask, SQLAlchemy, Bootstrap and Chart.js official documentation.
7. OWASP Top 10 and OWASP File Upload Cheat Sheet.
