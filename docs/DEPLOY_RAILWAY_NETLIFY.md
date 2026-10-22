# Deploy AAP for free: backend on Railway, frontend on Netlify

```
browser ──▶ your-site.netlify.app ──(/api/* proxied)──▶ backend on Railway ──▶ Postgres + Redis (Railway)
```

The browser only talks to the Netlify address. Netlify forwards every `/api/...` call to
Railway, so the login cookie (SameSite=strict) keeps working with no code change.

Files used: `backend/railway.json` (web), `backend/railway.worker.json` (optional
worker), `netlify.toml` and `frontend/netlify/edge-functions/frame-headers.ts`.

> **Free limits.** Railway gives a one-time $5 trial for 30 days, then $1 of credit per
> month, which is not enough to keep backend + Postgres + Redis running all month.
> Railway deletes trial volumes (your database) 30 days after the credit runs out unless
> you upgrade. Good for a demo; plan on Railway Hobby ($5/month) for real use.
> Netlify's free plan has 300 credits/month (about 20 production deploys, ~15 GB traffic).

---

## 1. Railway: backend, Postgres, Redis

1. Sign in at <https://railway.com> with GitHub. **New Project → Deploy from GitHub repo
   → `ai-administration-system`.**
2. Open the new service → **Settings**:
   - **Root Directory:** `/backend`
   - **Config-as-code → Railway Config File:** `/backend/railway.json`
3. In the project, **+ Create → Database → PostgreSQL**, then again for **Redis**.
4. Backend service → **Variables** → add (Raw Editor):

   ```dotenv
   ENVIRONMENT=production
   DATABASE_URL=${{Postgres.DATABASE_URL}}
   REDIS_URL=${{Redis.REDIS_URL}}
   SECRET_KEY=<64 random characters>
   CREDENTIALS_ENCRYPTION_KEYS=<Fernet key>
   COOKIE_SECURE=true
   FRONTEND_URL=https://<your-site>.netlify.app
   CORS_ORIGINS=https://<your-site>.netlify.app
   LLM_PROVIDER=groq
   LLM_API_KEY=<key from console.groq.com>
   # No email provider yet? Use these two lines, add SMTP_* later (see .env.prod.example).
   EMAIL_BACKEND=disabled
   REQUIRE_VERIFIED_EMAIL=false
   SEED_DEMO_DATA=false
   ```

   Generate the two secrets on your computer:

   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"
   python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

   Keep the Fernet key in a password manager. Without it, saved database passwords
   can't be decrypted.
5. **Settings → Networking → Generate Domain.** Copy the address, e.g.
   `https://aap-backend-production.up.railway.app`.
6. Deploy. Migrations run automatically before each deploy (`alembic upgrade head`).
   Check: open `https://<railway-domain>/api/v1/health/live`.

**Worker (optional).** Data alerts and scheduled email reports need a second service:
**+ Create → GitHub Repo → same repo**, Root Directory `/backend`, Config File
`/backend/railway.worker.json`, same variables (copy them). It uses extra credit, so
skip it on the free plan if you don't use those features.

## 2. Netlify: frontend

1. Sign in at <https://app.netlify.com> with GitHub. **Add new project → Import an
   existing project → GitHub → `ai-administration-system`.** Netlify reads
   `netlify.toml`; leave the build fields as they are.
2. Before deploying, add an environment variable:
   `BACKEND_URL = https://<railway-domain>` (no trailing `/api`).
3. Deploy. Note the site address (rename it in **Site configuration → Change site
   name** if you like).
4. Go back to Railway and make sure `FRONTEND_URL` and `CORS_ORIGINS` are exactly that
   Netlify address. Railway redeploys by itself.

## 3. Create your super admin

1. Open `https://<your-site>.netlify.app/auth/register` and create your account.
2. Railway → Postgres → **Data → Query** (or **Connect** for a `psql` command) and run:

   ```sql
   UPDATE users
   SET platform_role = 'super_admin', email_verified_at = now()
   WHERE email = 'you@example.com';
   ```

3. Sign out and back in, then open `/admin`.

## Updates

Push to the branch you deployed from: Railway and Netlify both rebuild on their own.
If you change the Railway domain, update `BACKEND_URL` in Netlify and redeploy.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Netlify build: "Set BACKEND_URL" | Add the variable in Netlify, then **Retry deploy**. |
| Railway crash: "Insecure production configuration" | `SECRET_KEY`, `CREDENTIALS_ENCRYPTION_KEYS`, `COOKIE_SECURE=true` or `LLM_API_KEY` is missing. |
| Login works then you're logged out at once | `FRONTEND_URL`/`CORS_ORIGINS` don't match the Netlify address, or `COOKIE_SECURE` isn't `true`. |
| Pages load but every call fails | Open `https://<railway-domain>/api/v1/health/live`; if it fails, read the Railway deploy logs. |
