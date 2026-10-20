# Before you deploy AAP: a step-by-step guide for beginners

This guide **teaches** you how to put AAP on the internet. Nothing here has been
deployed for you, and you don't need to change any code to follow the main path (a VPS
with Docker Compose). Read it once from top to bottom, then follow the path you choose
command by command.

> Conventions: lines starting with `$` or inside ```bash``` blocks are commands you
> type. Replace everything in `<angle brackets>` (`<your-domain>`, `<server-ip>`…) with
> your own values. `aap.example.com` is used as the example domain.

---

## Contents

0. [Words you will meet](#0-words-you-will-meet)
1. [What exactly gets deployed](#1-what-exactly-gets-deployed)
2. [Choose where to deploy](#2-choose-where-to-deploy)
3. [Preparation (same for every platform)](#3-preparation-same-for-every-platform)
4. [Path A: a VPS with Docker Compose (recommended first)](#4-path-a-a-vps-with-docker-compose-recommended-first)
5. [Path B: Railway](#5-path-b-railway)
6. [Path C: AWS](#6-path-c-aws)
7. [Path D: Docker Swarm](#7-path-d-docker-swarm)
8. [Path E: Kubernetes](#8-path-e-kubernetes)
9. [After the first deploy: updates, backups, monitoring](#9-after-the-first-deploy-updates-backups-monitoring)
10. [Troubleshooting](#10-troubleshooting)
11. [Final checklist](#11-final-checklist)

---

## 0. Words you will meet

| Word | Meaning |
|---|---|
| **Server / VPS** | A computer in a data centre that you rent. You control it over SSH. |
| **SSH** | A secure terminal on a remote server: `ssh user@server-ip`. |
| **Docker image** | A packaged application (code plus everything it needs). Built once, run anywhere. |
| **Container** | A running image. |
| **Docker Compose** | A YAML file (`docker-compose.yml`) that starts several containers together. |
| **Registry** | A store for images (Docker Hub, GitHub Container Registry `ghcr.io`, AWS ECR). |
| **Volume** | A disk folder that survives when a container is recreated (databases need one). |
| **Domain / DNS** | `aap.example.com`, plus the DNS record that points it to your server's IP. |
| **HTTPS / TLS certificate** | The padlock in the browser. Free from Let's Encrypt; Caddy gets it automatically. |
| **Reverse proxy** | The front door (Caddy, nginx, a load balancer) that receives HTTPS traffic and forwards it to your containers. |
| **Environment variables** | Settings passed to a container (`SECRET_KEY=...`). The backend is configured only this way. |
| **Migration** | A script that creates or updates the database tables (`alembic upgrade head`). |
| **Swarm / Kubernetes** | Tools that run containers on **several** servers, restart them and scale them. |

---

## 1. What exactly gets deployed

AAP is made of these pieces (look at `docker-compose.yml`):

| Service | Image | Needed in production? | Notes |
|---|---|---|---|
| **frontend** | built from `frontend/Dockerfile` (stage `production`) | ✅ | nginx serving the React build on port **80**. It also forwards `/api/` to `http://backend:8000` (see `frontend/nginx.conf`). |
| **backend** | built from `backend/Dockerfile` (stage `production`) | ✅ | FastAPI on port **8000**, 2 workers. Does **not** run migrations by itself. |
| **postgres** | `postgres:16-alpine` | ✅ | AAP's own database: users, companies, settings, audit log, **and the uploaded documents**. Needs a volume and backups. |
| **redis** | `redis:7-alpine` | ✅ | Rate limits and cache. Small. |
| **AI provider** | none: an **API key** (Groq, Anthropic or OpenAI) | ✅ (for Ask AI) | **The recommended setup.** The AI runs at the provider. Nothing to install and no RAM used on your server; you only set `LLM_PROVIDER` and `LLM_API_KEY`. |
| ollama | `ollama/ollama` | ❌ optional | Only for a "private mode" where the AI must run on your own server (`LLM_PROVIDER=ollama`). About **6–8 GB RAM** for `qwen2.5:7b`, ideally a GPU. |
| ollama-init | `ollama/ollama` | ❌ optional | Only downloads the Ollama model. |
| demo-db | `infra/demo-db` | ❌ | The fake customer database for demos. Don't deploy it. Real companies connect **their own** databases. |
| mailpit | `axllent/mailpit` | ❌ | A fake mailbox for development. In production you use a real email provider (SMTP). |

Two facts that matter everywhere:

1. **The frontend expects the backend to be called `backend` on port `8000`.** In Docker
   Compose, Swarm and Kubernetes you just name the service `backend` and it works. On
   platforms where it can't be named like that (Railway), you need the small nginx
   change described in [Path B](#5-path-b-railway).
2. **The backend refuses to start in production with unsafe settings.** If
   `ENVIRONMENT=production` and `SECRET_KEY` or `CREDENTIALS_ENCRYPTION_KEYS` are the
   development defaults, `COOKIE_SECURE` is not `true`, or a hosted AI provider has no
   `LLM_API_KEY`, it stops with a clear error.
   This is on purpose.

Also good to know:
- The demo seed **never runs in production**, so there are no demo accounts. You create
  the first super admin yourself ([step 7](#step-7-create-the-first-super-admin)).
- In production, AAP refuses customer connections to its own `localhost` (SSRF
  protection). Customers connect databases by public hostname or IP address.
- The interactive API docs (`/api/docs`) are turned off in production.

---

## 2. Choose where to deploy

| | Railway | VPS (Hetzner, OVH, DigitalOcean, Contabo…) | AWS | Docker Swarm | Kubernetes |
|---|---|---|---|---|---|
| Difficulty | ⭐ easiest UI | ⭐⭐ | ⭐⭐⭐⭐ | ⭐⭐⭐ | ⭐⭐⭐⭐⭐ |
| You manage the server | No | Yes | Partly | Yes | Yes (or EKS) |
| With a hosted AI key (recommended) | ✅ | ✅ 4 GB RAM is enough | ✅ | ✅ | ✅ |
| With Ollama (private mode) | ❌ no GPU, RAM is expensive | ✅ with 16 GB RAM or a GPU server | ✅ GPU instances (expensive) | ✅ | ✅ |
| Rough monthly cost* | $20–$100+ (AI makes it climb) | €15–€40 CPU only; GPU servers from about €100–€200 | $70–$500+ | the cost of its servers | the cost of its servers + more |
| When | quick demo without AI, or AI hosted elsewhere | **your first real deployment** | when a client requires AWS, or to scale | 2–5 servers, simple scaling | many services, big teams, auto-scaling |

\* Rough orders of magnitude in late 2026; always check the current prices.

**My recommendation for a first deployment:**
1. **One VPS with 4–8 GB RAM** (in Morocco, for example; or Hetzner, OVH…) running
   **Docker Compose plus Caddy**, with the AI from **Groq or Anthropic** through an API
   key. Everything on one machine, cheap, and you learn the real thing.
2. Later, when you have customers: managed PostgreSQL (backups done for you), then
   Swarm or Kubernetes if you need several servers. Ollama only if a client demands
   that the AI runs on your own servers.

Kubernetes is powerful but it is not where to start. Learn Path A first: Paths D and E
reuse everything from it.

---

## 3. Preparation (same for every platform)

### Step 1: Buy a domain and know DNS

Buy a domain (Namecheap, OVH, Cloudflare, Porkbun…). Later you add an **A record**:

```
Type: A    Name: aap (or @ for the root)    Value: <server-ip>    TTL: 300
```

Check that it works (it can take from a few minutes to a few hours):

```bash
nslookup aap.example.com
# or
dig +short aap.example.com
```

### Step 2: Get an email provider (SMTP)

AAP sends verification emails, password resets, alerts and replies. Create an account at
an email service: **Brevo**, **Mailgun**, **Resend**, **Postmark** or **Amazon SES**. You
get:

```
SMTP_HOST=smtp-relay.brevo.com   SMTP_PORT=587   SMTP_USERNAME=...   SMTP_PASSWORD=...
```

Also verify your domain in their dashboard (they give you DNS records: SPF, DKIM).
Otherwise your emails go to spam.

### Step 2b: Get an AI API key

Pick **one** provider (you can switch later by changing two lines):

| Provider | Where | Why | `LLM_PROVIDER` |
|---|---|---|---|
| **Groq** | https://console.groq.com → API Keys | Free tier, very fast. Best to start. | `groq` |
| **Anthropic (Claude)** | https://console.anthropic.com → API Keys | Very reliable answers, pay as you go | `anthropic` |
| **OpenAI** | https://platform.openai.com → API keys | Pay as you go | `openai` |

1. Create the account and an API key. Copy it once: it is shown only once.
2. **Set a monthly spending limit** in the provider's billing settings (for example $10).
   Over the limit, the AI stops instead of charging you more.
3. Keep the key in your password manager. You will paste it into `.env.prod` (step 4).
   Never put it in Git, in frontend code or in a chat.

If a key ever leaks: delete it on the provider's site, create a new one, update
`.env.prod` and restart the backend (`dc up -d backend`).

### Step 3: Generate the secrets

Run these on your own computer (Python 3 needed; the second one needs
`pip install cryptography`, or run it inside the backend container):

```bash
# SECRET_KEY: signs the login tokens
python3 -c "import secrets; print(secrets.token_urlsafe(48))"

# CREDENTIALS_ENCRYPTION_KEYS: encrypts customers' database passwords
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

# A strong password for PostgreSQL
python3 -c "import secrets; print(secrets.token_urlsafe(24))"
```

> ⚠️ **Keep `CREDENTIALS_ENCRYPTION_KEYS` in a password manager.** If you lose it, every
> saved customer connection becomes unreadable and all companies must re-enter their
> database passwords. To rotate it later, put the new key **first** and keep the old one
> after a comma: `NEW_KEY,OLD_KEY`.

### Step 4: Write the production environment file

Create a file called `.env.prod`. **Never commit it to Git.** The repository's
`.gitignore` already ignores `.env.*` files; `git status` should not list it.

```dotenv
# ---------- General ----------
ENVIRONMENT=production
LOG_LEVEL=INFO

# ---------- Secrets (from step 3) ----------
SECRET_KEY=<paste the 64-character secret>
CREDENTIALS_ENCRYPTION_KEYS=<paste the Fernet key>
COOKIE_SECURE=true

# ---------- Your public address ----------
FRONTEND_URL=https://aap.example.com
CORS_ORIGINS=https://aap.example.com

# ---------- AAP's own database ----------
POSTGRES_USER=aap
POSTGRES_PASSWORD=<strong password from step 3>
POSTGRES_DB=aap
# The scheme MUST be postgresql+asyncpg://
DATABASE_URL=postgresql+asyncpg://aap:<strong password>@postgres:5432/aap

# ---------- Redis ----------
REDIS_URL=redis://redis:6379/0

# ---------- Email (from step 2) ----------
EMAIL_BACKEND=smtp
SMTP_HOST=<smtp host>
SMTP_PORT=587
SMTP_USERNAME=<smtp user>
SMTP_PASSWORD=<smtp password>
SMTP_USE_TLS=true
EMAIL_FROM=AAP <no-reply@aap.example.com>
REQUIRE_VERIFIED_EMAIL=true
CONTACT_EMAIL=contact@aap.example.com
SAFETY_ALERT_EMAIL=safety@aap.example.com
BILLING_EMAIL=billing@aap.example.com

# ---------- AI ----------
LLM_PROVIDER=groq                # or anthropic, or openai
LLM_API_KEY=<your API key from step 2b>
LLM_MODEL=                       # empty = the provider's default model
LLM_TIMEOUT_SECONDS=30
# Private mode only (LLM_PROVIDER=ollama, plus an ollama service):
# OLLAMA_BASE_URL=http://ollama:11434
# OLLAMA_MODEL=qwen2.5:7b

# ---------- Data ----------
AI_HISTORY_RETENTION_DAYS=90
DOCUMENT_MAX_BYTES=10485760
SEED_DEMO_DATA=false

# ---------- Behind a reverse proxy: trust X-Forwarded-For so audit logs show real IPs ----------
FORWARDED_ALLOW_IPS=*
```

About `FORWARDED_ALLOW_IPS=*`: uvicorn only trusts proxy headers from these addresses.
`*` is fine **only** because the backend is never exposed directly to the internet (only
nginx can reach it, on the private Docker network). Never publish port 8000.

### Step 5: Understand the images

Both Dockerfiles end with the `production` stage, so a plain build produces the
production image:

```bash
docker build -t aap-backend:1.0.0  --target production ./backend
docker build -t aap-frontend:1.0.0 --target production ./frontend
```

On a single VPS, Compose builds them for you. For Swarm, Kubernetes, AWS ECS or Railway
images, you push them to a **registry** so every server can download them. Example with
GitHub Container Registry:

```bash
# Create a GitHub token with the "write:packages" scope, then:
echo <github-token> | docker login ghcr.io -u <github-user> --password-stdin

docker tag aap-backend:1.0.0  ghcr.io/<github-user>/aap-backend:1.0.0
docker tag aap-frontend:1.0.0 ghcr.io/<github-user>/aap-frontend:1.0.0
docker push ghcr.io/<github-user>/aap-backend:1.0.0
docker push ghcr.io/<github-user>/aap-frontend:1.0.0
```

> Use a version tag (`1.0.0`, or the Git commit hash) instead of `latest`. Then you
> always know what is running, and you can roll back.

### Step 6: Migrations, every time you deploy

The production backend does not create tables by itself. After the database is up, and
**on every new version**, run:

```bash
alembic upgrade head        # inside the backend container
```

Each platform section shows exactly how. Migrations are safe to run again: if nothing
changed, they do nothing.

### Step 7: Create the first super admin

1. Open `https://aap.example.com/auth/register` and create your own account.
2. Promote it in the database (the exact command to open `psql` depends on the
   platform; each section shows it):

```sql
UPDATE users
SET platform_role = 'super_admin', email_verified_at = now()
WHERE email = 'you@yourcompany.com';
```

3. Sign out, sign in again, then open `/admin`. For a read-only operator, use
   `'platform_developer'` instead.

### Step 8: Check the AI

Once you are super admin: **Back office → System → AI model**. You should see
"Connected to Groq: API key accepted" and "Model … available". Press **Run a test
question**: it asks the AI a question about a made-up table (no customer data) and shows
the answer and how long it took. If something is wrong, it says exactly what (missing or
rejected key, unknown model, rate limit…) and what to do.

(Private mode with Ollama only: download the model first, with
`ollama pull qwen2.5:7b` inside the ollama container, or the **Download** button on the
same page.)

### Step 9: Health checks

| URL | Meaning |
|---|---|
| `https://aap.example.com/api/v1/health/live` | The backend process is running |
| `https://aap.example.com/api/v1/health/ready` | The database and Redis are reachable (returns 503 if not) and the AI status is reported |

```bash
curl -s https://aap.example.com/api/v1/health/ready
```

---

## 4. Path A: a VPS with Docker Compose (recommended first)

Target: one Ubuntu 24.04 server with **2–4 vCPU / 4–8 GB RAM / 40+ GB disk**. With a
hosted AI provider, AAP itself uses about 1.5–2 GB of RAM.

```
Internet ──443──▶ Caddy (HTTPS) ──▶ frontend (nginx :80) ──/api──▶ backend :8000
                                                                    ├──▶ postgres
                                                                    ├──▶ redis
                                                                    └──▶ AI provider API (HTTPS, outbound)
```

### A1. Rent the server and connect

1. Create a server at your provider (Ubuntu 24.04). Add your **SSH key** when asked.
   If you don't have one, create it on your computer:
   ```bash
   ssh-keygen -t ed25519 -C "you@example.com"
   cat ~/.ssh/id_ed25519.pub        # paste this into the provider's "SSH keys" form
   ```
2. Connect:
   ```bash
   ssh root@<server-ip>
   ```

### A2. Secure the server (5 minutes, do not skip)

```bash
# Update the system
apt update && apt upgrade -y

# Create your own user and give it sudo
adduser deploy
usermod -aG sudo deploy
mkdir -p /home/deploy/.ssh && cp ~/.ssh/authorized_keys /home/deploy/.ssh/
chown -R deploy:deploy /home/deploy/.ssh && chmod 700 /home/deploy/.ssh

# Firewall: only SSH, HTTP and HTTPS
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw allow 443/udp
ufw enable
ufw status

# Automatic security updates
apt install -y unattended-upgrades fail2ban
dpkg-reconfigure -plow unattended-upgrades
```

Open a **second terminal** and check that `ssh deploy@<server-ip>` works. Then disable
root and password logins:

```bash
sudo nano /etc/ssh/sshd_config
#   PermitRootLogin no
#   PasswordAuthentication no
sudo systemctl restart ssh
```

> ⚠️ Docker can open ports that bypass `ufw`. That is why the production compose file
> below publishes **only** Caddy's ports 80 and 443, and nothing else.

### A3. Install Docker

```bash
ssh deploy@<server-ip>
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker deploy
exit                     # log out and back in so the group applies
ssh deploy@<server-ip>
docker run --rm hello-world
docker compose version
```

### A4. Point your domain to the server

Add the DNS **A record** `aap.example.com → <server-ip>` (step 1) and wait until
`dig +short aap.example.com` shows your IP. Caddy needs this to get the certificate.

### A5. Get the code and the configuration

```bash
sudo mkdir -p /opt/aap && sudo chown deploy:deploy /opt/aap
cd /opt/aap
git clone https://github.com/<you>/<repository>.git app
cd app
git checkout <the branch or tag to deploy>

nano .env.prod           # paste the file from step 4 of the preparation, with real values
chmod 600 .env.prod
```

For a private repository, use a GitHub **deploy key** (read-only):
`ssh-keygen -t ed25519 -f ~/.ssh/aap_deploy`, then add the `.pub` file in GitHub →
Settings → Deploy keys.

### A6. Create the production Compose file and the Caddyfile

The repository's `docker-compose.yml` is for **development** (hot reload, demo data,
Mailpit, every port open). Create two new files next to it. They are examples written for
this guide, not files that exist in the repository yet.

**`docker-compose.prod.yml`**

```yaml
name: aap

services:
  caddy:
    image: caddy:2
    restart: unless-stopped
    ports:
      - "80:80"
      - "443:443"
      - "443:443/udp"
    volumes:
      - ./Caddyfile:/etc/caddy/Caddyfile:ro
      - caddy-data:/data
      - caddy-config:/config
    depends_on:
      - frontend

  frontend:
    build:
      context: ./frontend
      target: production
    restart: unless-stopped
    depends_on:
      backend:
        condition: service_healthy

  backend:                       # this name matters: nginx calls http://backend:8000
    build:
      context: ./backend
      target: production
    restart: unless-stopped
    env_file: .env.prod
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/v1/health/live')"]
      interval: 15s
      timeout: 5s
      retries: 10

  postgres:
    image: postgres:16-alpine
    restart: unless-stopped
    env_file: .env.prod          # uses POSTGRES_USER / POSTGRES_PASSWORD / POSTGRES_DB
    volumes:
      - postgres-data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $${POSTGRES_USER} -d $${POSTGRES_DB}"]
      interval: 10s
      retries: 10

  redis:
    image: redis:7-alpine
    restart: unless-stopped
    command: ["redis-server", "--appendonly", "yes"]
    volumes:
      - redis-data:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 10s
      retries: 10

  # Private mode only (LLM_PROVIDER=ollama): uncomment, and add "ollama-data:" below.
  # ollama:
  #   image: ollama/ollama:latest
  #   restart: unless-stopped
  #   volumes:
  #     - ollama-data:/root/.ollama

volumes:
  caddy-data:
  caddy-config:
  postgres-data:
  redis-data:
```

Note what is missing on purpose: no `ports:` on postgres, redis or backend (they are
only reachable inside Docker), no demo-db, no Mailpit and no Ollama (the AI comes from
the provider's API).

**`Caddyfile`**

```
aap.example.com {
    encode zstd gzip
    reverse_proxy frontend:80
}
```

That's all Caddy needs: it requests and renews the Let's Encrypt certificate
automatically.

### A7. Start everything

```bash
cd /opt/aap/app
docker compose -f docker-compose.prod.yml build
docker compose -f docker-compose.prod.yml up -d postgres redis
docker compose -f docker-compose.prod.yml ps        # wait until postgres and redis are "healthy"

# Create the tables (preparation step 6)
docker compose -f docker-compose.prod.yml run --rm backend alembic upgrade head

# Start the rest
docker compose -f docker-compose.prod.yml up -d
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f backend     # Ctrl+C to stop following
```

Tip, so you type less:

```bash
echo "alias dc='docker compose -f /opt/aap/app/docker-compose.prod.yml'" >> ~/.bashrc
source ~/.bashrc
dc ps
```

### A8. Check that the backend sees the AI key

```bash
dc exec backend python -c "from app.core.config import get_settings as g; s=g(); print(s.llm_provider, s.ai_model, 'key set:', bool(s.llm_api_key))"
```

It prints the provider, the model and `key set: True` (never the key itself). The full
check comes after the super admin exists: **System → AI model → Run a test question**.

### A9. Check, then create the super admin

```bash
curl -s https://aap.example.com/api/v1/health/ready
```

Open `https://aap.example.com`, register your account, confirm the email, then:

```bash
dc exec postgres psql -U aap -d aap -c \
  "UPDATE users SET platform_role='super_admin', email_verified_at=now() WHERE email='you@yourcompany.com';"
```

Sign in again, then go to `/admin` → **System** → **AI model** → **Run a test question**.

🎉 You have deployed AAP. Now set up backups ([section 9](#9-after-the-first-deploy-updates-backups-monitoring)).

### A10. (Optional) Private mode: run the AI on your own GPU server

Only if a client requires that nothing leaves your servers. Set `LLM_PROVIDER=ollama`,
then:

On a server with an NVIDIA GPU:

```bash
# 1. The driver
sudo apt install -y ubuntu-drivers-common && sudo ubuntu-drivers install && sudo reboot
nvidia-smi                                          # should list the GPU

# 2. The NVIDIA Container Toolkit (follow NVIDIA's current install page), then:
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
docker run --rm --gpus all nvidia/cuda:12.4.1-base-ubuntu22.04 nvidia-smi
```

Uncomment the `deploy:` GPU block under `ollama`, then run `dc up -d ollama`.

You can also run **only Ollama** on a separate GPU server and set
`OLLAMA_BASE_URL=http://<gpu-server-private-ip>:11434` on the main server. Never expose
port 11434 to the internet: Ollama has no authentication. Use a private network or a
firewall rule that only allows the AAP server's IP.

---

## 5. Path B: Railway

> **With a hosted AI key (recommended), skip every Ollama part below**: no ollama
> service, volume, GPU or model download. Just set `LLM_PROVIDER` and `LLM_API_KEY`
> like the other backend variables. The Ollama parts are for private mode only.

Railway builds and runs containers from your GitHub repository, with a nice dashboard.
It's the fastest way to get the **web app** online. Its weak point is the AI: no GPUs,
and an 8 GB RAM container running all the time is expensive. A common setup is AAP on
Railway, with Ollama on a cheap VPS or GPU server ([A10](#a10-optional-a-gpu-server-for-faster-ai)).

### B0. The one change you will need: nginx's backend address

On Railway, services talk to each other at `<service-name>.railway.internal`, not at
`backend`. Today `frontend/nginx.conf` hard-codes `proxy_pass http://backend:8000;`.
Before deploying on Railway, you (or I, when you ask) would change it to read the address
from a variable. The official nginx image supports this out of the box:

1. Move `frontend/nginx.conf` to `frontend/templates/default.conf.template`.
2. In it, replace `proxy_pass http://backend:8000;` with
   `proxy_pass http://${BACKEND_UPSTREAM};`.
3. In `frontend/Dockerfile`, change the copy line to
   `COPY templates /etc/nginx/templates` and add `ENV BACKEND_UPSTREAM=backend:8000` so
   Compose, Swarm and Kubernetes keep working.
4. On Railway, set `BACKEND_UPSTREAM=backend.railway.internal:8000` on the frontend
   service.

> On some Railway environments, internal networking is IPv6-only. If the frontend gets
> "connection refused" from the backend, set the backend's **Custom Start Command** to
> `uvicorn app.main:app --host :: --port 8000 --proxy-headers --workers 2`.

### B1. Create the project

```bash
npm install -g @railway/cli     # or: brew install railway
railway login
```

In the Railway dashboard: **New Project → Deploy from GitHub repo**, then choose your
repository. Railway creates a service from it. You'll create four services in total:

| Service | How to create it | Settings |
|---|---|---|
| **Postgres** | **+ New → Database → PostgreSQL** | nothing to do |
| **Redis** | **+ New → Database → Redis** | nothing to do |
| **backend** | **+ New → GitHub Repo** (your repository) | Root directory `backend`; builder Dockerfile (detected automatically); port `8000` |
| **frontend** | **+ New → GitHub Repo** (same repository) | Root directory `frontend`; Dockerfile; port `80`; **Generate domain** (or a custom domain) |

Name the services exactly `backend` and `frontend` (Settings → Service name). The
internal address depends on the name.

### B2. Backend variables

On the **backend** service → **Variables → Raw editor**, paste your `.env.prod` (step 4),
but replace the database and Redis lines with Railway **references**:

```dotenv
DATABASE_URL=postgresql+asyncpg://${{Postgres.PGUSER}}:${{Postgres.PGPASSWORD}}@${{Postgres.PGHOST}}:${{Postgres.PGPORT}}/${{Postgres.PGDATABASE}}
REDIS_URL=${{Redis.REDIS_URL}}
FRONTEND_URL=https://${{frontend.RAILWAY_PUBLIC_DOMAIN}}
CORS_ORIGINS=https://${{frontend.RAILWAY_PUBLIC_DOMAIN}}
OLLAMA_BASE_URL=http://<your-ollama-server>:11434
FORWARDED_ALLOW_IPS=*
```

Don't copy the `POSTGRES_*` lines: Railway's PostgreSQL service has its own.

### B3. Migrations: the pre-deploy command

Backend service → **Settings → Deploy → Pre-deploy command**:

```
alembic upgrade head
```

Railway runs it before each new version starts. If it fails, the old version keeps
running.

Also set **Settings → Healthcheck path** to `/api/v1/health/ready`.

### B4. Deploy and check

Every `git push` to the connected branch redeploys. To deploy from your computer
instead:

```bash
railway link                 # choose the project
railway up --service backend
railway logs --service backend
```

### B5. Super admin and database access

```bash
railway connect Postgres     # opens psql (needs psql installed locally)
```

```sql
UPDATE users SET platform_role='super_admin', email_verified_at=now() WHERE email='you@yourcompany.com';
```

### B6. Ollama on Railway (if you really want it there)

**+ New → Docker Image → `ollama/ollama`**, name it `ollama`, add a **Volume** mounted at
`/root/.ollama`, give it at least 8 GB of RAM, and use
`OLLAMA_BASE_URL=http://ollama.railway.internal:11434` on the backend. Then download the
model from **Back office → System → AI model → Download model**. Expect slow CPU answers
and a significant monthly bill. `qwen2.5:3b` is more realistic here.

### B7. Custom domain

Frontend service → **Settings → Networking → Custom domain** → `aap.example.com`. Add
the CNAME record Railway shows at your DNS provider, then update `FRONTEND_URL` and
`CORS_ORIGINS` on the backend.

---

## 6. Path C: AWS

> **With a hosted AI key (recommended), skip every Ollama part below**: no ollama
> service, volume, GPU or model download. Just set `LLM_PROVIDER` and `LLM_API_KEY`
> like the other backend variables. The Ollama parts are for private mode only.

AWS is powerful, but billing surprises are common. **Before anything else:**

```bash
# Install the AWS CLI: https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html
aws configure                    # access key of an IAM user (not the root account!), region e.g. eu-west-3

# A budget alert at $50/month, sent to your email
aws budgets create-budget --account-id <account-id> \
  --budget '{"BudgetName":"aap-monthly","BudgetLimit":{"Amount":"50","Unit":"USD"},"TimeUnit":"MONTHLY","BudgetType":"COST"}' \
  --notifications-with-subscribers '[{"Notification":{"NotificationType":"ACTUAL","ComparisonOperator":"GREATER_THAN","Threshold":80},"Subscribers":[{"SubscriptionType":"EMAIL","Address":"you@example.com"}]}]'
```

Turn on MFA for the root account and never use root for daily work.

### C1. The simple way: EC2, which is just a VPS on AWS

This is **exactly Path A** on an AWS machine.

```bash
# 1. Key pair to SSH in
aws ec2 create-key-pair --key-name aap-key --query KeyMaterial --output text > aap-key.pem
chmod 400 aap-key.pem

# 2. Firewall (security group): SSH from your IP only, HTTP/HTTPS from everyone
aws ec2 create-security-group --group-name aap-sg --description "AAP web"
aws ec2 authorize-security-group-ingress --group-name aap-sg --protocol tcp --port 22  --cidr <your-ip>/32
aws ec2 authorize-security-group-ingress --group-name aap-sg --protocol tcp --port 80  --cidr 0.0.0.0/0
aws ec2 authorize-security-group-ingress --group-name aap-sg --protocol tcp --port 443 --cidr 0.0.0.0/0

# 3. Find the latest Ubuntu 24.04 image for your region
aws ssm get-parameters --names /aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id \
  --query 'Parameters[0].Value' --output text

# 4. Start the server: m7i.xlarge = 4 vCPU / 16 GB (CPU only), 100 GB disk
aws ec2 run-instances --image-id <ami-id> --instance-type m7i.xlarge --key-name aap-key \
  --security-groups aap-sg \
  --block-device-mappings '[{"DeviceName":"/dev/sda1","Ebs":{"VolumeSize":100,"VolumeType":"gp3"}}]' \
  --tag-specifications 'ResourceType=instance,Tags=[{Key=Name,Value=aap}]'

# 5. A fixed public IP (Elastic IP)
aws ec2 allocate-address
aws ec2 associate-address --instance-id <instance-id> --allocation-id <eipalloc-id>

# 6. Connect, then follow Path A from step A2
ssh -i aap-key.pem ubuntu@<elastic-ip>
```

Sizes to consider (prices vary by region; check the
[EC2 pricing page](https://aws.amazon.com/ec2/pricing/on-demand/)):

| Instance | Resources | For |
|---|---|---|
| `t3.large` | 2 vCPU, 8 GB | AAP with `qwen2.5:3b`, light use |
| `m7i.xlarge` | 4 vCPU, 16 GB | AAP with `qwen2.5:7b` on CPU (slow answers) |
| `g4dn.xlarge` | 4 vCPU, 16 GB, NVIDIA T4 GPU | fast AI; several hundred dollars a month if always on |

For the GPU instance, use an AWS "Deep Learning Base GPU AMI (Ubuntu)", which already
includes the NVIDIA drivers, then follow A10.

### C2. The managed way, once you have paying customers

| Piece | AWS service | Why |
|---|---|---|
| Images | **ECR** | private registry |
| frontend + backend | **ECS on Fargate** | containers without managing servers |
| HTTPS and routing | **Application Load Balancer** + **ACM** certificate (free) | |
| PostgreSQL | **RDS for PostgreSQL 16** | automatic backups, patches, Multi-AZ |
| Redis | **ElastiCache (Redis/Valkey)** | managed |
| Ollama | **EC2 GPU** in a private subnet (Fargate has no GPU) | |
| Secrets | **Secrets Manager** | injected into ECS tasks as environment variables |
| Logs | **CloudWatch Logs** | |

The main steps with the CLI:

```bash
REGION=eu-west-3
ACCOUNT=<account-id>

# 1. Registry and images
aws ecr create-repository --repository-name aap-backend
aws ecr create-repository --repository-name aap-frontend
aws ecr get-login-password --region $REGION | docker login --username AWS --password-stdin $ACCOUNT.dkr.ecr.$REGION.amazonaws.com
docker build -t $ACCOUNT.dkr.ecr.$REGION.amazonaws.com/aap-backend:1.0.0  --target production ./backend
docker build -t $ACCOUNT.dkr.ecr.$REGION.amazonaws.com/aap-frontend:1.0.0 --target production ./frontend
docker push $ACCOUNT.dkr.ecr.$REGION.amazonaws.com/aap-backend:1.0.0
docker push $ACCOUNT.dkr.ecr.$REGION.amazonaws.com/aap-frontend:1.0.0

# 2. PostgreSQL (private: not publicly accessible)
aws rds create-db-instance --db-instance-identifier aap-db --engine postgres --engine-version 16 \
  --db-instance-class db.t4g.small --allocated-storage 20 --storage-type gp3 \
  --master-username aap --master-user-password '<strong password>' \
  --backup-retention-period 7 --no-publicly-accessible

# 3. A secret holding the backend environment
aws secretsmanager create-secret --name aap/backend --secret-string file://backend-env.json
```

Then, in the console (easier than the CLI the first time):
1. **ECS → Create cluster** (Fargate).
2. **Task definition "backend"**: image from ECR, port 8000, environment variables from
   the `aap/backend` secret, health check `/api/v1/health/live`.
3. **Task definition "frontend"**: port 80.
   - Because frontend and backend run as separate services, nginx can't find `backend`.
     Either use the `BACKEND_UPSTREAM` change from [B0](#b0-the-one-change-you-will-need-nginxs-backend-address)
     with ECS **Service Connect** (name the backend `backend`), or let the load balancer
     send `/api/*` straight to the backend target group and everything else to the
     frontend.
4. **Migrations**: run a one-off task with the backend image and the command override
   `alembic upgrade head` (**Run task** in the console, or `aws ecs run-task`) before
   updating the backend service.
5. **ALB**: an HTTPS listener with the ACM certificate for `aap.example.com`, and a
   Route 53 (or your DNS) record pointing to the ALB.
6. Security groups: ALB → frontend/backend only; backend → RDS 5432, ElastiCache 6379,
   Ollama 11434; nothing else open.

This setup costs noticeably more than one EC2 instance (load balancer, NAT gateway, RDS…).
Start with C1 unless you need it.

---

## 7. Path D: Docker Swarm

> **With a hosted AI key (recommended), skip every Ollama part below**: no ollama
> service, volume, GPU or model download. Just set `LLM_PROVIDER` and `LLM_API_KEY`
> like the other backend variables. The Ollama parts are for private mode only.

Swarm is Docker's built-in way to run the same Compose-style file on **several servers**.
It's much simpler than Kubernetes. Use it when one server is no longer enough.

### D1. Create the cluster

Prepare 2–3 servers as in Path A (steps A1–A3). They must reach each other on a private
network (open TCP 2377 and 7946, UDP 7946 and 4789 between them only).

```bash
# On the first server (manager)
docker swarm init --advertise-addr <manager-private-ip>
# It prints a "docker swarm join --token ..." command: run it on each other server.

docker node ls                                    # on the manager: every node listed
docker node update --label-add ai=true <node-with-most-ram-or-gpu>
docker node update --label-add db=true <node-that-keeps-the-database>
```

### D2. Images must come from a registry

`docker stack deploy` **does not build** images. Push them first (preparation step 5),
then log in on the manager so the nodes can pull them:

```bash
docker login ghcr.io
```

### D3. The stack file

Create **`stack.yml`** (an example for this guide):

```yaml
services:
  caddy:
    image: caddy:2
    ports:
      - target: 80
        published: 80
        mode: host
      - target: 443
        published: 443
        mode: host
    configs:
      - source: caddyfile
        target: /etc/caddy/Caddyfile
    volumes: [caddy-data:/data]
    networks: [web]
    deploy:
      placement: { constraints: [node.role == manager] }

  frontend:
    image: ghcr.io/<you>/aap-frontend:1.0.0
    networks: [web, internal]
    deploy: { replicas: 2 }

  backend:                       # nginx calls http://backend:8000 — keep this name
    image: ghcr.io/<you>/aap-backend:1.0.0
    env_file: .env.prod          # read when you run "docker stack deploy"
    networks: [internal]
    deploy:
      replicas: 2
      update_config: { order: start-first, failure_action: rollback }

  postgres:
    image: postgres:16-alpine
    env_file: .env.prod
    volumes: [postgres-data:/var/lib/postgresql/data]
    networks: [internal]
    deploy:
      placement: { constraints: [node.labels.db == true] }   # a volume lives on ONE node

  redis:
    image: redis:7-alpine
    command: ["redis-server", "--appendonly", "yes"]
    volumes: [redis-data:/data]
    networks: [internal]
    deploy:
      placement: { constraints: [node.labels.db == true] }

  ollama:
    image: ollama/ollama:latest
    volumes: [ollama-data:/root/.ollama]
    networks: [internal]
    deploy:
      placement: { constraints: [node.labels.ai == true] }

configs:
  caddyfile:
    file: ./Caddyfile

networks:
  web:
  internal:
    driver: overlay
    attachable: true            # lets one-off containers (migrations) join it

volumes:
  caddy-data:
  postgres-data:
  redis-data:
```

> **About secrets:** Swarm has `docker secret create`, but secrets arrive as **files** in
> `/run/secrets/`, while AAP reads **environment variables**. With `env_file`, the values
> are stored in the service definition (visible to anyone with `docker service inspect`
> on the manager). That's acceptable on a manager only you can access. Reading secrets
> from files would need a small entrypoint change (a future improvement).

### D4. Deploy

```bash
docker stack deploy -c stack.yml --with-registry-auth aap
docker stack services aap            # REPLICAS should become 2/2, 1/1…
docker service logs -f aap_backend

# Migrations: a one-off container on the overlay network
docker run --rm --network aap_internal --env-file .env.prod \
  ghcr.io/<you>/aap-backend:1.0.0 alembic upgrade head

# The model
docker exec -it $(docker ps -q -f name=aap_ollama) ollama pull qwen2.5:7b
# (run this on the node where ollama runs: "docker service ps aap_ollama" tells you which)

# Super admin (on the db node)
docker exec -it $(docker ps -q -f name=aap_postgres) psql -U aap -d aap
```

### D5. Update to a new version

```bash
# Build and push 1.0.1, run the migration command above with 1.0.1, then:
docker service update --image ghcr.io/<you>/aap-backend:1.0.1  --with-registry-auth aap_backend
docker service update --image ghcr.io/<you>/aap-frontend:1.0.1 --with-registry-auth aap_frontend
# If something breaks:
docker service rollback aap_backend
```

---

## 8. Path E: Kubernetes

> **With a hosted AI key (recommended), skip every Ollama part below**: no ollama
> service, volume, GPU or model download. Just set `LLM_PROVIDER` and `LLM_API_KEY`
> like the other backend variables. The Ollama parts are for private mode only.

Kubernetes (k8s) is the industry standard for running many containers on many servers.
It's also the most complex. To **learn** it cheaply, install **k3s** (a light
Kubernetes) on one VPS. For production at scale, use a managed cluster: AWS EKS, Google
GKE, DigitalOcean DOKS, Scaleway Kapsule, OVH…

### E1. Get a cluster and the tools

```bash
# On a fresh Ubuntu VPS (16 GB RAM): a one-node k3s cluster with Traefik as ingress
curl -sfL https://get.k3s.io | sh -
sudo k3s kubectl get nodes

# On your computer: install kubectl and helm (see their install pages), then copy the
# config: /etc/rancher/k3s/k3s.yaml -> ~/.kube/config (replace 127.0.0.1 with the server IP)
kubectl get nodes
```

On a managed cluster, the provider gives you the kubeconfig instead (for AWS:
`aws eks update-kubeconfig --name <cluster>`).

### E2. The objects you need

| Kubernetes object | For AAP |
|---|---|
| `Namespace` | `aap`, a folder for everything |
| `Secret` | the content of `.env.prod` |
| `StatefulSet` + `PersistentVolumeClaim` | postgres (or use a managed database instead: recommended) |
| `Deployment` + `Service` | redis, ollama, backend, frontend |
| `PersistentVolumeClaim` | ollama models (~10 GB), postgres data |
| `Job` | `alembic upgrade head`, once per release |
| `Ingress` + **cert-manager** | HTTPS for `aap.example.com` |

The frontend's nginx calls `http://backend:8000`. Inside the same namespace, a Service
named `backend` answers to exactly that name, so **no change is needed**.

### E3. Namespace, secret and registry access

```bash
kubectl create namespace aap
kubectl -n aap create secret generic aap-env --from-env-file=.env.prod
# Private images on GHCR:
kubectl -n aap create secret docker-registry ghcr \
  --docker-server=ghcr.io --docker-username=<you> --docker-password=<github-token>
```

### E4. Example manifests

Save as **`k8s/aap.yaml`** (an example for this guide; adjust image names and sizes):

```yaml
# ---------- PostgreSQL ----------
apiVersion: apps/v1
kind: StatefulSet
metadata: { name: postgres, namespace: aap }
spec:
  serviceName: postgres
  replicas: 1
  selector: { matchLabels: { app: postgres } }
  template:
    metadata: { labels: { app: postgres } }
    spec:
      containers:
        - name: postgres
          image: postgres:16-alpine
          envFrom: [{ secretRef: { name: aap-env } }]
          env: [{ name: PGDATA, value: /var/lib/postgresql/data/pgdata }]
          ports: [{ containerPort: 5432 }]
          volumeMounts: [{ name: data, mountPath: /var/lib/postgresql/data }]
  volumeClaimTemplates:
    - metadata: { name: data }
      spec:
        accessModes: [ReadWriteOnce]
        resources: { requests: { storage: 20Gi } }
---
apiVersion: v1
kind: Service
metadata: { name: postgres, namespace: aap }
spec: { selector: { app: postgres }, ports: [{ port: 5432 }] }
---
# ---------- Redis ----------
apiVersion: apps/v1
kind: Deployment
metadata: { name: redis, namespace: aap }
spec:
  replicas: 1
  selector: { matchLabels: { app: redis } }
  template:
    metadata: { labels: { app: redis } }
    spec:
      containers:
        - name: redis
          image: redis:7-alpine
          ports: [{ containerPort: 6379 }]
---
apiVersion: v1
kind: Service
metadata: { name: redis, namespace: aap }
spec: { selector: { app: redis }, ports: [{ port: 6379 }] }
---
# ---------- Ollama ----------
apiVersion: v1
kind: PersistentVolumeClaim
metadata: { name: ollama-models, namespace: aap }
spec:
  accessModes: [ReadWriteOnce]
  resources: { requests: { storage: 15Gi } }
---
apiVersion: apps/v1
kind: Deployment
metadata: { name: ollama, namespace: aap }
spec:
  replicas: 1
  strategy: { type: Recreate }          # the volume can only be mounted once
  selector: { matchLabels: { app: ollama } }
  template:
    metadata: { labels: { app: ollama } }
    spec:
      containers:
        - name: ollama
          image: ollama/ollama:latest
          ports: [{ containerPort: 11434 }]
          resources:
            requests: { memory: 8Gi, cpu: "2" }
            limits: { memory: 12Gi }
            # With a GPU node and the NVIDIA device plugin installed:
            # limits: { memory: 12Gi, nvidia.com/gpu: 1 }
          volumeMounts: [{ name: models, mountPath: /root/.ollama }]
      volumes:
        - name: models
          persistentVolumeClaim: { claimName: ollama-models }
---
apiVersion: v1
kind: Service
metadata: { name: ollama, namespace: aap }
spec: { selector: { app: ollama }, ports: [{ port: 11434 }] }
---
# ---------- Backend ----------
apiVersion: apps/v1
kind: Deployment
metadata: { name: backend, namespace: aap }
spec:
  replicas: 2
  selector: { matchLabels: { app: backend } }
  template:
    metadata: { labels: { app: backend } }
    spec:
      imagePullSecrets: [{ name: ghcr }]
      containers:
        - name: backend
          image: ghcr.io/<you>/aap-backend:1.0.0
          envFrom: [{ secretRef: { name: aap-env } }]
          ports: [{ containerPort: 8000 }]
          readinessProbe:
            httpGet: { path: /api/v1/health/ready, port: 8000 }
            periodSeconds: 10
          livenessProbe:
            httpGet: { path: /api/v1/health/live, port: 8000 }
            periodSeconds: 20
          resources:
            requests: { memory: 512Mi, cpu: 250m }
            limits: { memory: 1Gi }
---
apiVersion: v1
kind: Service
metadata: { name: backend, namespace: aap }    # nginx calls http://backend:8000
spec: { selector: { app: backend }, ports: [{ port: 8000 }] }
---
# ---------- Frontend ----------
apiVersion: apps/v1
kind: Deployment
metadata: { name: frontend, namespace: aap }
spec:
  replicas: 2
  selector: { matchLabels: { app: frontend } }
  template:
    metadata: { labels: { app: frontend } }
    spec:
      imagePullSecrets: [{ name: ghcr }]
      containers:
        - name: frontend
          image: ghcr.io/<you>/aap-frontend:1.0.0
          ports: [{ containerPort: 80 }]
---
apiVersion: v1
kind: Service
metadata: { name: frontend, namespace: aap }
spec: { selector: { app: frontend }, ports: [{ port: 80 }] }
---
# ---------- HTTPS entry ----------
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: aap
  namespace: aap
  annotations:
    cert-manager.io/cluster-issuer: letsencrypt
spec:
  tls: [{ hosts: [aap.example.com], secretName: aap-tls }]
  rules:
    - host: aap.example.com
      http:
        paths:
          - path: /
            pathType: Prefix
            backend: { service: { name: frontend, port: { number: 80 } } }
```

And the migration job, **`k8s/migrate-job.yaml`**:

```yaml
apiVersion: batch/v1
kind: Job
metadata: { name: migrate-1-0-0, namespace: aap }   # a new name for each release
spec:
  backoffLimit: 2
  template:
    spec:
      restartPolicy: Never
      imagePullSecrets: [{ name: ghcr }]
      containers:
        - name: migrate
          image: ghcr.io/<you>/aap-backend:1.0.0
          command: ["alembic", "upgrade", "head"]
          envFrom: [{ secretRef: { name: aap-env } }]
```

### E5. HTTPS with cert-manager

```bash
helm repo add jetstack https://charts.jetstack.io && helm repo update
helm install cert-manager jetstack/cert-manager -n cert-manager --create-namespace --set crds.enabled=true

cat <<'EOF' | kubectl apply -f -
apiVersion: cert-manager.io/v1
kind: ClusterIssuer
metadata: { name: letsencrypt }
spec:
  acme:
    server: https://acme-v02.api.letsencrypt.org/directory
    email: you@example.com
    privateKeySecretRef: { name: letsencrypt-key }
    solvers:
      - http01: { ingress: { ingressClassName: traefik } }   # "nginx" if you use ingress-nginx
EOF
```

### E6. Deploy

```bash
kubectl apply -f k8s/aap.yaml
kubectl -n aap get pods -w                       # wait until postgres and redis are Running

kubectl apply -f k8s/migrate-job.yaml
kubectl -n aap logs job/migrate-1-0-0 -f

kubectl -n aap exec deploy/ollama -- ollama pull qwen2.5:7b
kubectl -n aap get ingress,certificate           # the certificate should become READY=True

# Super admin
kubectl -n aap exec -it statefulset/postgres -- psql -U aap -d aap
```

Useful everyday commands:

```bash
kubectl -n aap get pods
kubectl -n aap logs deploy/backend -f
kubectl -n aap describe pod <pod-name>           # why a pod doesn't start
kubectl -n aap rollout restart deploy/backend
# New version: run a new migrate job, then
kubectl -n aap set image deploy/backend backend=ghcr.io/<you>/aap-backend:1.0.1
kubectl -n aap rollout status deploy/backend
kubectl -n aap rollout undo deploy/backend       # roll back
```

Once this works, the next steps are: **Helm** or **Kustomize** to template the files, a
managed database instead of the StatefulSet, and **GitOps** (Argo CD) to deploy from Git
automatically.

---

## 9. After the first deploy: updates, backups, monitoring

### Updating to a new version (Path A)

```bash
cd /opt/aap/app
git pull
dc build
dc run --rm backend alembic upgrade head     # always BEFORE starting the new version
dc up -d
dc ps
curl -s https://aap.example.com/api/v1/health/ready
docker image prune -f                        # free disk space from old images
```

Before an update with migrations, **take a backup** (below).

### Backups: the most important habit

Everything that matters is in PostgreSQL: accounts, companies, settings, audit logs,
encrypted connection passwords and **uploaded documents**. Redis and the Ollama models
can be recreated.

```bash
# Manual backup
mkdir -p /opt/aap/backups
dc exec -T postgres pg_dump -U aap -d aap -Fc > /opt/aap/backups/aap-$(date +%F-%H%M).dump

# Automatic: every night at 03:00, keep 14 days
crontab -e
# add this line:
0 3 * * * docker compose -f /opt/aap/app/docker-compose.prod.yml exec -T postgres pg_dump -U aap -d aap -Fc > /opt/aap/backups/aap-$(date +\%F).dump && find /opt/aap/backups -name '*.dump' -mtime +14 -delete
```

**Copy the backups off the server** (a backup on the same disk dies with the disk), for
example to S3-compatible storage (Backblaze B2, Scaleway, AWS S3) with `rclone` or
`aws s3 cp`. Also keep `.env.prod` (especially `CREDENTIALS_ENCRYPTION_KEYS`) in your
password manager. Without it, a restored database can't decrypt customer connections.

**Test a restore** once, on another machine:

```bash
dc exec -T postgres pg_restore -U aap -d aap --clean --if-exists < aap-2026-10-19.dump
```

With RDS or a managed database, automatic backups and point-in-time recovery are
included: just set the retention.

### Monitoring

- **Uptime:** a free external check (UptimeRobot, Better Stack, Healthchecks.io) on
  `https://aap.example.com/api/v1/health/ready`, which alerts you by email.
- **Inside AAP:** Back office → Overview (failed or denied events) and System (database,
  Redis, AI).
- **Logs:** `dc logs --since 1h backend`. To keep logs from filling the disk, add this to
  `/etc/docker/daemon.json`, then run `sudo systemctl restart docker`:
  ```json
  { "log-driver": "json-file", "log-opts": { "max-size": "20m", "max-file": "5" } }
  ```
- **Resources:** `docker stats` (live CPU and RAM per container), `df -h` (disk).

### Security checklist

- [ ] Only ports 22, 80 and 443 are open (`sudo ufw status`, and your provider's
  firewall).
- [ ] SSH accepts keys only, and root login is disabled.
- [ ] `.env.prod` has `chmod 600` and is not in Git.
- [ ] `ENVIRONMENT=production`, `COOKIE_SECURE=true`, unique secrets.
- [ ] PostgreSQL (5432), Redis (6379) and Ollama (11434, if used) are **not** reachable from the
  internet. Test from your own computer: `nc -zv <server-ip> 5432` should fail.
- [ ] Backups run every night, are copied off the server, and a restore was tested.
- [ ] Email domain verified (SPF/DKIM), and a test email doesn't land in spam.
- [ ] Super admin account protected by a long, unique password.

---

## 10. Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| Backend exits at once with "Insecure production configuration" | dev default secrets, `COOKIE_SECURE` is not `true`, or no `LLM_API_KEY` | Fix `.env.prod` (step 3–4), then `dc up -d backend` |
| `relation "users" does not exist` | migrations not run | `dc run --rm backend alembic upgrade head` |
| Website loads but every action fails with **502** | nginx can't reach `backend:8000` | `dc ps` (is the backend healthy?), `dc logs backend`; on Railway or ECS see [B0](#b0-the-one-change-you-will-need-nginxs-backend-address) |
| Sign-in works, then you're logged out at once | cookies need HTTPS when `COOKIE_SECURE=true`, or `FRONTEND_URL`/`CORS_ORIGINS` don't match the address you use | Use `https://`, and check both variables match the domain exactly (no trailing slash) |
| Caddy: "certificate obtain failed" | DNS doesn't point to the server yet, or port 80 is closed | `dig +short <domain>`, `sudo ufw status`, then `dc restart caddy` |
| No emails | wrong SMTP settings, or domain not verified | `dc logs backend | grep -i smtp`; check the provider's dashboard |
| Backend exits with "LLM_API_KEY is required" | hosted provider without a key | add `LLM_API_KEY` to `.env.prod`, then `dc up -d backend` |
| Ask AI: "API key missing or rejected" | wrong, revoked or missing key | create a new key at the provider, update `.env.prod`, `dc up -d backend` |
| Ask AI: "rate limit or quota reached" | free-tier limit or spending limit hit | wait a minute, or raise the plan or limit on the provider's dashboard |
| Ask AI: "model not found" | the provider renamed or retired the model | set `LLM_MODEL` to a model from the provider's list |
| Ask AI: "cannot be reached" | the server can't reach the internet, or the provider is down | `dc exec backend python -c "import urllib.request; print(urllib.request.urlopen('https://api.groq.com').status)"`, then check the provider's status page |
| (Private mode) Ollama killed or too slow | not enough RAM, or CPU too slow | a bigger server or GPU, or `OLLAMA_MODEL=qwen2.5:3b` |
| A company can't connect its database | their firewall blocks the AAP server, or they used `localhost` | they must allow your server's public IP and use a public hostname |
| Disk full | Docker images and logs | `docker system df`, `docker image prune -a`, log limits above |
| Audit logs show the proxy's IP instead of the user's | proxy headers not trusted | `FORWARDED_ALLOW_IPS=*` (only if port 8000 is private) |

---

## 11. Final checklist

1. [ ] Domain bought, DNS A record pointing to the server
2. [ ] SMTP provider ready, domain verified; AI API key created (step 2b)
3. [ ] Secrets generated and saved in a password manager
4. [ ] `.env.prod` written (`ENVIRONMENT=production`, `COOKIE_SECURE=true`, `postgresql+asyncpg://`)
5. [ ] Server secured (user, SSH keys, firewall, updates)
6. [ ] Docker installed
7. [ ] `docker-compose.prod.yml` and `Caddyfile` created (or the platform's equivalent)
8. [ ] Images built, database started, `alembic upgrade head` done
9. [ ] Everything started, `/api/v1/health/ready` returns OK over HTTPS
10. [ ] AI API key set (with a spending limit), test question OK in Back office → System
11. [ ] First account registered and promoted to `super_admin`
12. [ ] Nightly backups copied off the server, restore tested
13. [ ] Uptime monitor on the health URL

When you're ready to go further, I can turn the examples in this guide into real files in
the repository (`docker-compose.prod.yml`, `Caddyfile`, the nginx template for Railway,
Kubernetes manifests, and a GitHub Actions workflow that builds and pushes the images on
each release).
