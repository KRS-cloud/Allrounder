# Deploying EduPath AI on Render

You need your own free Render account (https://render.com) and this GitHub repository.
Nothing secret is stored in the repository: Render creates `SECRET_KEY` for you, and you type the
optional `GEMINI_API_KEY` (or `ANTHROPIC_API_KEY`) into the Render dashboard yourself.

## Steps

1. Push the code to GitHub (already done for this repo).
2. In Render, click **New > Blueprint** and choose this repository. Render reads `render.yaml` and creates:
   - a web service `edupath-ai` (Python 3.13, gunicorn)
   - a PostgreSQL database `edupath-db`, connected through `DATABASE_URL`
3. Optional: in the web service, open **Environment** and add `GEMINI_API_KEY` (free tier) to turn on LLM answers.
   To use Claude instead, set `LLM_PROVIDER=anthropic` and add `ANTHROPIC_API_KEY`.
   Without it, the app uses its extractive (non-LLM) methods and labels every result that way.
4. Wait for the first deploy. The start command runs `flask db upgrade` first, so all tables are created automatically.
5. Create your admin account: open the web service **Shell** and run
   ```bash
   flask --app run create-admin --name "Admin" --email you@example.com --password "a-strong-password"
   ```
6. Open the `.onrender.com` link and register a student account.

## Things to know (honest limits of the free plan)

- **Uploaded files are not permanent on the free plan.** Render's free web service has no persistent disk, so
  uploaded files and vector files in `instance/` are lost when the service restarts or redeploys
  (database rows stay). For a demo this is fine. For real use, add a Render persistent disk (paid) mounted at
  `/var/data` and set `UPLOAD_FOLDER=/var/data/uploads` and `EMBEDDINGS_FOLDER=/var/data/embeddings`.
- The free web service sleeps after inactivity; the first visit after that is slow.
- Render's free PostgreSQL database has an expiry date. Check Render's current free-plan rules.
- One gunicorn worker is used so the in-memory login rate limiter works correctly. For more workers, set
  `RATELIMIT_STORAGE_URI` to a Redis URL.
- `requirements.txt` installs scikit-learn, PyMuPDF and FAISS, so the first build takes a few minutes.

## Production settings already handled in code

| Setting | Where |
|---|---|
| `FLASK_ENV=production` turns off debug, uses secure cookies | `app/config.py` (ProductionConfig) |
| `postgres://` URLs are converted to `postgresql://` | `app/config.py` |
| Correct HTTPS and client IP behind Render's proxy (ProxyFix) | `app/__init__.py` |
| Security headers (CSP with nonce, X-Frame-Options, nosniff) | `app/__init__.py` |

## Running in production somewhere else

Any Linux host works:
```bash
pip install -r requirements.txt
export FLASK_ENV=production SECRET_KEY=... DATABASE_URL=postgresql://...
flask --app run db upgrade
gunicorn run:app --workers 1 --threads 4 --bind 0.0.0.0:8000
```
On Windows, gunicorn does not run; use `flask --app run run` for local use.
