# Test results

Run on 16 Dec 2026 with `python -m pytest -v`. These are the real results of the automated tests in `tests/`.

- PostgreSQL 16: **75 passed, 0 failed**
- SQLite (in memory): **75 passed, 0 failed**

| # | Area | Test case | Result |
|---|------|-----------|--------|
| 1 | Login & registration | register creates user with hashed password and profile | Passed |
| 2 | Login & registration | register rejects duplicate email case insensitive | Passed |
| 3 | Login & registration | register rejects weak password | Passed |
| 4 | Login & registration | login wrong password shows generic error | Passed |
| 5 | Login & registration | login and logout | Passed |
| 6 | Login & registration | logout requires post | Passed |
| 7 | Login & registration | login blocks open redirect | Passed |
| 8 | Login & registration | protected pages need login | Passed |
| 9 | CareerMap AI | seed is idempotent | Passed |
| 10 | CareerMap AI | resume parser sections and skills | Passed |
| 11 | CareerMap AI | resume upload adds skills and respects manual edits | Passed |
| 12 | CareerMap AI | resume rejects other file types | Passed |
| 13 | CareerMap AI | recommendations are explained and ranked | Passed |
| 14 | CareerMap AI | skill gap and roadmap | Passed |
| 15 | CareerMap AI | roadmap adapts to student | Passed |
| 16 | CareerMap AI | academic marks feed career matching | Passed |
| 17 | CareerMap AI | careermap data is private | Passed |
| 18 | CSRF protection | forms reject posts without csrf token | Passed |
| 19 | DocuMind AI | upload and process each format[make pdf-notes.pdf-True] | Passed |
| 20 | DocuMind AI | upload and process each format[make docx-notes.docx-False] | Passed |
| 21 | DocuMind AI | upload and process each format[make pptx-slides.pptx-True] | Passed |
| 22 | DocuMind AI | upload and process each format[make txt-notes.txt-False] | Passed |
| 23 | DocuMind AI | dangerous or invalid uploads are rejected[MZ\x90\x00fake | Passed |
| 24 | DocuMind AI | dangerous or invalid uploads are rejected[MZ\x90\x00fake | Passed |
| 25 | DocuMind AI | dangerous or invalid uploads are rejected[%PDF-1.4 | Passed |
| 26 | DocuMind AI | dangerous or invalid uploads are rejected[data3-macro.docx-macros | Passed |
| 27 | DocuMind AI | dangerous or invalid uploads are rejected[PK\x03\x04 | Passed |
| 28 | DocuMind AI | dangerous or invalid uploads are rejected[hello\x00world | Passed |
| 29 | DocuMind AI | dangerous or invalid uploads are rejected[-empty.txt-empty] | Passed |
| 30 | DocuMind AI | file over 10mb is rejected | Passed |
| 31 | DocuMind AI | duplicate upload is not processed twice | Passed |
| 32 | DocuMind AI | scanned pdf gives clear message | Passed |
| 33 | DocuMind AI | download and delete | Passed |
| 34 | DocuMind AI | students cannot access each others documents | Passed |
| 35 | DocuMind AI | question answering with sources | Passed |
| 36 | DocuMind AI | question not in documents says so | Passed |
| 37 | DocuMind AI | extractive summary and quiz | Passed |
| 38 | DocuMind AI | llm answer path uses only sources | Passed |
| 39 | DocuMind AI | llm failure falls back to extractive | Passed |
| 40 | DocuMind AI | llm summary json is parsed | Passed |
| 41 | DocuMind AI | dense search with faiss | Passed |
| 42 | DocuMind AI | rate limit on login | Passed |
| 43 | EduPredict | grade scale | Passed |
| 44 | EduPredict | add record and sgpa cgpa | Passed |
| 45 | EduPredict | validation rejects marks above maximum | Passed |
| 46 | EduPredict | duplicate subject same semester rejected | Passed |
| 47 | EduPredict | prediction for pending subject | Passed |
| 48 | EduPredict | low attendance recommendation | Passed |
| 49 | EduPredict | recommendation links matching documents | Passed |
| 50 | EduPredict | edit and delete record | Passed |
| 51 | EduPredict | records are private | Passed |
| 52 | EduPredict | model card shows measured metrics | Passed |
| 53 | Intelligence engine | empty dashboard asks for missing inputs | Passed |
| 54 | Intelligence engine | cross module suggestions | Passed |
| 55 | Intelligence engine | report page and save | Passed |
| 56 | Intelligence engine | reports and dashboard are private | Passed |
| 57 | Intelligence engine | report requires login | Passed |
| 58 | Profile & dashboard | edit profile saves and cleans data | Passed |
| 59 | Profile & dashboard | edit profile rejects bad semester | Passed |
| 60 | Profile & dashboard | html is escaped | Passed |
| 61 | Profile & dashboard | students only see their own data | Passed |
| 62 | Profile & dashboard | dashboard shows completeness and empty states | Passed |
| 63 | Profile & dashboard | security headers and 404 | Passed |
| 64 | Security & privacy | every private page needs login | Passed |
| 65 | Security & privacy | other student cannot reach any private item | Passed |
| 66 | Security & privacy | security headers | Passed |
| 67 | Security & privacy | download is attachment and not sniffable | Passed |
| 68 | Security & privacy | student cannot open admin pages | Passed |
| 69 | Security & privacy | admin sees totals but no private content | Passed |
| 70 | Security & privacy | admin can disable and enable a student | Passed |
| 71 | Security & privacy | disabled user is logged out on next request | Passed |
| 72 | Security & privacy | admin can edit and hide a career | Passed |
| 73 | Security & privacy | change password | Passed |
| 74 | Security & privacy | export contains own data | Passed |
| 75 | Security & privacy | delete account removes rows and files | Passed |

How to run them yourself:

```bash
python -m pytest -q
```

Not covered by automated tests (checked by hand or not yet possible):
- Live LLM calls (no API key during development; the LLM code path is tested with a fake LLM).
- Sentence-Transformers model download (tested with a small fake encoder; FAISS search itself is tested).
- Visual look and animations (checked with screenshots in a real browser).
