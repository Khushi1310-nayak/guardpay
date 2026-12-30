# Deploying GuardPay live

Two ways to run it: **locally on your laptop** (best for Round 1 / final demo - instant, no cold starts) and **hosted on Render/Railway** (best for a shareable public link). Both run from the same public repo; no API keys are ever committed.

## Option A - Local (recommended for the live judge demo)

```bash
cd C:\Users\DELL\Desktop\guardpay
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Edit `.env` and set:
```
LLM_PROVIDER=groq
GROQ_API_KEY=<your-groq-key>
GROQ_MODEL=openai/gpt-oss-120b
FI_API_KEY=<your-futureagi-key>
FI_SECRET_KEY=<your-futureagi-secret>
FI_PROJECT_NAME=guardpay
```

Start:
```bash
uvicorn server.app:app --app-dir src --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. Check `http://127.0.0.1:8000/api/health` → `{"ok": true, "llm": true, "tracing": true}`.

Reset demo data anytime with the **Reset demo** button in the header.

## Option B - Hosted on Render (public link)

1. Push the repo to GitHub (already done: `https://github.com/Khushi1310-nayak/guardpay`).
2. Go to **https://render.com** → sign in with GitHub → **New + → Web Service**.
3. Connect the `guardpay` repository. Render detects the `Dockerfile` automatically.
4. Settings:
   - **Runtime:** Docker
   - **Build Command / Start Command:** leave blank (Dockerfile's `CMD` is used)
   - **Health Check Path:** `/api/health`
   - **Instance Type:** Starter ($7/mo) for demos - Free tier spins down after 15 min idle and takes ~40s to wake, which looks bad live.
5. Under **Environment**, add:
   | Key | Value |
   |---|---|
   | `LLM_PROVIDER` | `groq` |
   | `GROQ_API_KEY` | your Groq key |
   | `GROQ_MODEL` | `openai/gpt-oss-120b` |
   | `FI_API_KEY` | your Future AGI API key |
   | `FI_SECRET_KEY` | your Future AGI secret key |
   | `FI_PROJECT_NAME` | `guardpay` |
6. Click **Create Web Service**. Wait for the build log to show `Uvicorn running on http://0.0.0.0:8000`.
7. Open `https://guardpay.onrender.com` (or the assigned URL). Confirm `/api/health` returns `llm: true`.

## Option C - Railway (alternative)

1. **https://railway.app** → **New Project → Deploy from GitHub repo → guardpay**.
2. Railway detects the `Dockerfile`.
3. **Variables** tab → add the same keys as Option B.
4. **Settings → Networking → Generate Domain** to get a public HTTPS URL.

## Dockerfile notes

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY data ./data
COPY src ./src
COPY evals/scenarios.jsonl ./evals/scenarios.jsonl
ENV PYTHONPATH=/app/src
EXPOSE 8000
CMD ["uvicorn", "server.app:app", "--host", "0.0.0.0", "--port", "8000"]
```

- Port is `8000`; the app binds `0.0.0.0` for container hosting.
- `PYTHONPATH=/app/src` makes `server.app` and `agent.*` importable.
- No `.env` is baked in; the host injects env vars at runtime.

## Without any keys (judge fallback)

If `LLM_PROVIDER` and all API keys are absent, the app starts in **offline mode** with the deterministic policy planner - every guard, policy decision and UI panel still works. So a judge cloning the repo can run it with zero keys.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `/api/health` shows `llm: false` | `GROQ_API_KEY` (or `LLM_API_KEY`) missing in Environment; for Groq, `LLM_PROVIDER=groq` must also be set |
| 429 on chat | Free-tier quota exhausted; switch `GROQ_MODEL` to the other Groq model or set `LLM_PROVIDER=gemini` with `LLM_API_KEY` |
| `tracing: false` | `FI_API_KEY` / `FI_SECRET_KEY` missing; tracing packages are installed from `requirements.txt` |
| Build fails on `pip install` | Check the build log; Render/Railway use Python 3.11 in the image so wheels are available |
| Cold start slow on free tier | Use a paid Starter instance, or demo locally |
