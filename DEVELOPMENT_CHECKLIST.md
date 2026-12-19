# EduPath AI – Development Checklist

Legend: [x] done and tested · [ ] pending

## Phase 1: Project Foundation  (status: complete, 16 automated tests passing)
- [x] Architecture and folder plan
- [x] Flask app factory, config from `.env`, blueprints per module
- [x] PostgreSQL via SQLAlchemy, Flask-Migrate set up, first migration (`users`, `student_profiles`)
- [x] Register, login, logout (Flask-Login, Flask-WTF, scrypt password hashing)
- [x] Student profile: view and edit, with validation and completeness percentage
- [x] Dashboard with profile summary and honest empty states for future modules
- [x] Placeholder pages for DocuMind AI, EduPredict, CareerMap AI (clearly marked "not built yet")
- [x] Admin role in the database + `flask create-admin` command
- [x] Security headers, CSRF, open-redirect protection, error pages (403, 404, 413, 500)
- [x] Bootstrap and icons served locally (works offline, no third-party CDN)
- [x] Tests: auth, profile, data isolation between students, XSS escaping, CSRF, security headers
- [x] Code pushed to GitHub (main branch)

### Known limits of Phase 1 (to do later)
- [x] Login rate limiting (done in Phase 2)
- [ ] Password reset by email (needs an email service)
- [ ] Admin pages (user management, analytics) – only the role and the CLI command exist now
- [ ] Settings page

## Phase 2: DocuMind AI  (status: complete, tested on PostgreSQL and SQLite)
- [x] Secure upload: extension + real file-type check (magic bytes), 10 MB limit, macro / script / zip-bomb / password-PDF blocking, UTF-8 check for TXT
- [x] Random file names, files stored in `instance/uploads/<student>/` outside `static/`, per-student quota (100 files / 200 MB)
- [x] Duplicate upload detection (SHA-256), so the same file is not processed twice
- [x] Download as attachment (owner only); delete removes file, text, chunks, embeddings and generated results
- [x] Parsers: PDF (PyMuPDF, page numbers + heading detection by font size), DOCX (heading styles, tables), PPTX (slide titles, notes), TXT
- [x] Document type detection (resume, marksheet, question paper, syllabus, slides, notes) with the reason shown
- [x] Keywords (TF-IDF), headings/topics, word count, page count
- [x] Chunking that keeps exact page/slide and section for every passage
- [x] Retrieval: TF-IDF (default) or Sentence Transformers + FAISS (optional); only the student's own documents
- [x] Q&A (RAG) with [S1] citations, source document + page, and a clear "not found in your documents"
- [x] Summaries: overview, section-wise, important points, likely exam topics; LLM version adds simple explanations of difficult concepts
- [x] Practice: MCQs with instant feedback, flashcards, short and long questions
- [x] Optional LLM: Google Gemini (GEMINI_API_KEY, free tier) or Claude (ANTHROPIC_API_KEY), chosen by LLM_PROVIDER; automatic fallback to extractive method; every result labelled with its method
- [x] Rate limits: login 10/min, register 20/hour, upload 30/hour, AI generation 10/min, questions 20/min
- [x] Animated UI: staggered card entrance, drag-and-drop upload with progress bar, loaders, flip flashcards, quiz feedback, count-up stats, respects "reduce motion"
- [x] 24 new automated tests (40 total)

### Known limits of Phase 2
- [ ] OCR for scanned PDFs (Tesseract) – scanned PDFs are detected and the student is told clearly
- [ ] The LLM path is tested with a mocked model only (no API key was available while building). Test it live once you add your key.
- [ ] Sentence Transformers path is tested with a small fake encoder (model download was not possible in the build environment)
- [ ] Files are deleted from disk with a normal delete; on SSDs no software can guarantee the old bytes are physically erased

## Phase 3: EduPredict  (status: complete, tested on PostgreSQL and SQLite)
- [x] Real public dataset: UCI Student Performance (649 students, CC BY 4.0), source and limits in `ml/edupredict/data/SOURCE.md`
- [x] Cleaning, feature creation (internal %, past failures), EDA charts and statistics
- [x] 60/20/20 stratified split, preprocessing inside pipelines (no leakage), fixed seed
- [x] Compared Logistic Regression, Decision Tree, Random Forest, Gradient Boosting (+ baselines) for risk;
      Linear Regression, Decision Tree, Random Forest, Gradient Boosting (+ baseline) for final grade
- [x] Model chosen on validation, tested once on the test set; 5-fold CV for stability; metrics saved to `metrics.json`
- [x] Auto-generated `ml/edupredict/MODEL_CARD.md` (every number measured)
- [x] Subjects + academic records (internal, external, assignments, attendance), add / edit / delete, owner only
- [x] Percentages, grades (10-point scale), SGPA, CGPA, trend between semesters, strong and weak subjects
- [x] Animated Chart.js charts (stored locally): subject-wise bars, SGPA line
- [x] Experimental predictions for subjects without final marks, with risk %, expected % and error margin
- [x] Explainable recommendations (each says why), links to matching DocuMind documents, weekly study priorities
- [x] Model page: metrics, confusion matrix, baselines, EDA charts, grade scale, ML vs LLM explanation
- [x] 10 new tests (50 total)

### Known limits of Phase 3
- [ ] Dataset is from Portuguese secondary schools, so predictions are experimental (shown in the app)
- [ ] Marks are entered by hand; reading marks automatically from a marksheet PDF is not reliable enough yet

## Phase 4: CareerMap AI  (status: complete, tested on PostgreSQL and SQLite)
- [x] Resume upload (PDF/DOCX/TXT) through the same safe upload checks as DocuMind
- [x] Rule-based resume parser: sections, contact details, skills from a 63-skill list with aliases
- [x] Skill level rule: listed = Beginner, used in a project/job = Intermediate, used 3+ times or certified = Advanced
- [x] Manual skill editing; skills you add by hand are never overwritten by a resume
- [x] 9 career profiles with weighted required skills grouped into stages
- [x] Transparent match score: skills 60%, related subject marks 20%, interests 10%, text similarity 10%
- [x] Skill gap list and personalised roadmap with tasks, free official learning links and progress tracking
- [x] 9 new tests (58 total)

### Known limits of Phase 4
- [ ] Parser is rule based, so unusual resume layouts may miss some skills (you can add them by hand)
- [ ] Optional LLM roadmap tips tested with a mock only (no API key during development)
- [ ] Match score shows similarity to a career profile, not a guarantee of a job

## Phase 5: Intelligence engine  (status: complete, tested on PostgreSQL and SQLite)
- [x] One service (`app/services/intelligence.py`) that reads a student's documents, marks, skills, careers and roadmaps
- [x] Cross-module "next steps": e.g. a weak subject that your best career needs, with your own notes to revise from
- [x] Every step shows which modules it used (DocuMind / EduPredict / CareerMap) and why; priority rules are listed in the code
- [x] New dashboard: next steps, academic overview with SGPA chart, career direction, roadmap progress, weekly activity
- [x] Student development report page, save to history, print / save as PDF
- [x] 5 new tests (63 total), including privacy: one student cannot see another's report or data

### Known limits of Phase 5
- [ ] Suggestions are rule based (no LLM), so wording is fixed; this keeps them explainable and free to run

## Phase 6: Admin, privacy and security testing  (status: complete, tested on PostgreSQL and SQLite)
- [x] Admin pages (`/admin`): totals and charts only, user list with enable/disable, edit or hide career profiles
- [x] Admins cannot open any student's documents, marks, answers or reports (tested)
- [x] Admin accounts are created only from the command line: `flask --app run create-admin`
- [x] Account & privacy page: change password, download all my data (JSON), delete my account and all files
- [x] Disabled accounts cannot log in and are logged out on their next request
- [x] Content-Security-Policy header with a per-request nonce; no inline JavaScript handlers left
- [x] Logout clears the whole session, so the next person on a shared computer sees no private messages
- [x] 12 new security tests (75 total): login on every private URL, cross-student access on every ID URL, headers, admin limits

## Phase 7: Deployment and documentation  (status: complete)
- [x] `render.yaml` (web service + PostgreSQL), `Procfile`, gunicorn, `.python-version`
- [x] Production fixes: `postgres://` URL support, ProxyFix behind Render, secure cookies (tested locally with gunicorn + PostgreSQL)
- [x] `docs/DEPLOYMENT.md` with honest free-plan limits
- [x] `docs/PROJECT_REPORT.md`, `docs/DIAGRAMS.md` (+ PNGs in `docs/diagrams/`), `docs/TEST_RESULTS.md` (real results)
- [ ] Deploying to Render needs your own Render account (steps in docs/DEPLOYMENT.md)

## Phase 8: All-in-one learning (Class 1 to university)  (status: complete, tested on SQLite)
- [x] Profile: school or college; board, class and stream for school students; "My syllabus" choice
- [x] Syllabus browser: 22 tracks (CBSE Class 1-12, B.Tech CSE/Mech/Civil/ECE, BCA, B.Sc PCM/Bio, B.Com, BA, MBA), 169 subjects, 1,249 chapters/units
- [x] Per-chapter AI study tools: summary, important questions with hints, MCQs + flashcards, mind map, flowchart
- [x] Chapter AI results are validated, escaped and saved once (shared cache, no personal data), so the same chapter is not paid for twice
- [x] AI doubt solver at the student's level, optionally grounded in their own notes (notes are treated as data, not instructions); notes-only fallback without an AI key
- [x] Mind maps for uploaded notes (rule-based from headings and key terms, or AI)
- [x] Study planner: chapters spread over days, subjects mixed each day, weekly catch-up day, last 15% of days for revision and tests, progress ticks
- [x] 17 new careers across streams (Doctor, Nurse, Pharmacist, CA, Financial Analyst, Bank PO, IAS/IPS, Lawyer, Teacher, Psychologist, Journalist, Graphic and UI/UX Designer, Digital Marketer, Entrepreneur, Mechanical and Civil Engineer) with free official learning links
- [x] Forgot password: signed one-hour, single-use reset links by email; same message whether or not the email exists
- [x] Study plans included in "download my data" and removed with the account
- [x] 20 new tests (95 total)

### Known limits of Phase 8
- [ ] Syllabus data is a starter set: school topics follow NCERT/CBSE; ICSE and State Boards use the closest NCERT-pattern class
- [ ] Chapter AI tools need GEMINI_API_KEY or ANTHROPIC_API_KEY; without it, only saved material and your own uploaded notes work
- [ ] The live LLM path is tested with a mocked model only
- [ ] Email sending is tested with the development log only (no real mail server in the build environment)
