# Deploying AAP: the big picture

This page is the overview: what runs where, why Docker, what Caddy is, the order of
the steps, and how to connect your domain. For every command in detail, follow
[`beforeDeploy.md`](beforeDeploy.md), **Path A** (sections A1 to A9).

---

## 1. Where everything goes: one server

Put **everything on one VPS** (for example the heberdomaine Cloud VPS: 4 cores, 8 GB
RAM, Ubuntu 24.04) with Docker Compose. You don't need separate hosting for the
frontend, backend, database or Redis. One server is simpler, cheaper and fast enough
for your first clients. Without Ollama, AAP uses about 2 GB of RAM.

```
                        your-domain.ma (DNS points to the VPS IP)
                                      │
                                   HTTPS 443
                                      ▼
┌──────────────────────── your VPS (Ubuntu + Docker) ───────────────────────┐
│                                                                           │
│   Caddy  ──▶  frontend (nginx: the React app)                             │
│  (HTTPS)          │                                                       │
│                   └── /api/... ──▶ backend (FastAPI)                      │
│                                       ├──▶ postgres  (AAP's data, private)│
│                                       └──▶ redis     (private)            │
│                                                                           │
└───────────────────────────────────────┬───────────────────────────────────┘
                                        │ outbound HTTPS
                                        ▼
                         Groq or Anthropic API (the AI)
                         Mailgun (emails)
```

| Piece | Where it runs | Visible from the internet? |
|---|---|---|
| **Caddy** | VPS, Docker | ✅ ports 80/443 only. It's the front door and gets the free HTTPS certificate automatically |
| **frontend** | VPS, Docker | ❌ only through Caddy |
| **backend** | VPS, Docker | ❌ only through the frontend's `/api` |
| **postgres** | VPS, Docker, with a volume | ❌ never |
| **redis** | VPS, Docker | ❌ never |
| **AI** | Groq or Anthropic (their servers) | not applicable: only your backend calls it |
| **Emails** | Mailgun (their servers) | not applicable: only your backend calls it |

**The frontend is already connected to the backend.** The frontend's nginx
(`frontend/nginx.conf`) sends every `/api/...` request to the backend inside Docker, so
the browser only ever talks to one address: your domain. There is no API URL to
configure in the frontend.

---

## 2. Docker or not?

**With Docker. It's the better choice for AAP, and it costs nothing extra.**

Docker packages each part of the app (frontend, backend, database, Redis) with
everything it needs, in a "container". The server only needs Docker installed; the rest
comes from the project files.

| | With Docker | Without Docker |
|---|---|---|
| What to install on the server | Docker only | Python 3.12, uv, Node 22, PostgreSQL 16, Redis 7, nginx, Caddy, each configured by hand |
| Same as on your PC? | ✅ exactly the same containers as `docker compose up` | ❌ different versions and settings, "works on my PC" problems |
| Start everything | one command | start and configure 5–6 services one by one |
| Update to a new version | `git pull` + one command | update each piece by hand, risk of breaking something |
| Roll back | start the previous image | hard |
| Move to another server | copy the files and the database backup, run one command | redo the whole installation |
| Isolation | each part in its own box; the database isn't exposed | everything mixed on the same system |
| Cost | **free**: Docker Engine and Compose are open source on Linux | free |
| Performance | practically the same | practically the same |

The only paid Docker product is Docker Desktop, and only for large companies using it
on their own computers. On a Linux server you use the free Docker Engine.

---

## 3. What is Caddy?

**Caddy is a web server that sits in front of your app and handles HTTPS for you.**

When someone opens `https://your-domain.ma`:

1. The browser connects to your server on port 443 (HTTPS). **Caddy** answers.
2. Caddy decrypts the request and forwards it to the **frontend** container.
3. The frontend serves the React app, or forwards `/api/...` to the **backend**.
4. The answer goes back the same way, and Caddy encrypts it.

Why Caddy?

- **Automatic, free HTTPS.** On first start, Caddy asks Let's Encrypt for a certificate
  for your domain, installs it, and renews it before it expires, forever. You get the
  padlock without doing anything.
- **Redirects HTTP to HTTPS** automatically (port 80 → 443).
- **Tiny configuration.** The whole config for AAP is 4 lines:

  ```
  your-domain.ma, www.your-domain.ma {
      encode zstd gzip
      reverse_proxy frontend:80
  }
  ```

  Line 1 is your domain, `encode` compresses pages so they load faster, and
  `reverse_proxy` forwards everything to the frontend container.
- **Free and open source**, and it runs as one more Docker container.

The alternative is nginx + Certbot. That works too, but you configure and renew the
certificates yourself. Caddy does it alone, which is why it's the recommended choice for
a first deployment.

---

## 4. Now: keep developing locally with Ollama

Add these lines to your local `.env`:

```dotenv
LLM_PROVIDER=ollama
COMPOSE_PROFILES=ollama
```

`COMPOSE_PROFILES=ollama` makes a plain `docker compose up` start Ollama again, exactly
like before. At deployment you only switch to `LLM_PROVIDER=groq` (or `anthropic`) with
`LLM_API_KEY`; nothing else changes.

---

## 5. The deployment plan, in order

| # | Step | Where | Time |
|---|---|---|---|
| 1 | Buy a domain (heberdomaine sells `.ma` and `.com`) | heberdomaine | 10 min |
| 2 | Order the VPS with **Ubuntu 24.04**, and note its **IP address** and root password or SSH key | heberdomaine | 10 min, plus their setup time |
| 3 | Point the domain to the VPS ([section 6](#6-connecting-your-domain)) | heberdomaine DNS zone | 5 min, plus up to a few hours to take effect |
| 4 | Create a Mailgun account and verify your domain | Mailgun + DNS | 20 min |
| 5 | Create the Groq or Anthropic key with a spending limit | provider console | 5 min |
| 6 | Secure the server and install Docker | VPS over SSH | 20 min |
| 7 | Copy the code, create `.env.prod`, the production compose file and the Caddyfile | VPS | 20 min |
| 8 | Start it, run the migrations, create your super admin | VPS | 10 min |
| 9 | Set up nightly backups | VPS | 10 min |

Steps 6–9 are written command by command in [`beforeDeploy.md`](beforeDeploy.md),
Path A. The production compose file and the Caddyfile are given there in full (A6).
The short version, on the server:

```bash
ssh root@<VPS-IP>
curl -fsSL https://get.docker.com | sh                    # install Docker
git clone https://github.com/yousseflekrafi/ai-administration-system.git /opt/aap/app
cd /opt/aap/app
nano .env.prod                                            # your secrets + LLM_PROVIDER=groq + LLM_API_KEY
nano docker-compose.prod.yml                              # from beforeDeploy.md, A6
nano Caddyfile                                            # section 3 above, with your domain
docker compose -f docker-compose.prod.yml up -d postgres redis
docker compose -f docker-compose.prod.yml run --rm backend alembic upgrade head
docker compose -f docker-compose.prod.yml up -d
```

Then create your account on the website and promote it to super admin
([`beforeDeploy.md`](beforeDeploy.md#step-7-create-the-first-super-admin)).

---

## 6. Connecting your domain

This is two things: **DNS**, which sends the name to your server, and **Caddy**, which
answers on that name with HTTPS.

### A. DNS, in heberdomaine's panel

Open the domain, then "Zone DNS" (or DNS management), and add:

| Type | Name | Value | TTL |
|---|---|---|---|
| A | `@` (the bare domain) | `<VPS IP>` | 300 |
| A | `www` | `<VPS IP>` | 300 |

If you'd rather use a subdomain like `app.your-domain.ma`, use `app` as the name
instead.

Check from your PC until it shows your VPS IP:

```bash
nslookup your-domain.ma
```

### B. Caddy, on the server

The `Caddyfile` (next to `docker-compose.prod.yml`) contains only:

```
your-domain.ma, www.your-domain.ma {
    encode zstd gzip
    reverse_proxy frontend:80
}
```

On first start, Caddy gets a free Let's Encrypt certificate by itself and renews it
forever. Ports 80 and 443 must be open in the firewall:

```bash
ufw allow 80/tcp
ufw allow 443/tcp
```

### C. Tell the backend its address, in `.env.prod`

```dotenv
FRONTEND_URL=https://your-domain.ma
CORS_ORIGINS=https://your-domain.ma
COOKIE_SECURE=true
```

`FRONTEND_URL` is used for the links in emails (verify account, reset password).

Then open `https://your-domain.ma`: you should see the padlock and the AAP home page.

### D. Email (Mailgun)

Mailgun shows you some DNS records (TXT for SPF and DKIM, sometimes MX and CNAME). Add
them in the same heberdomaine DNS zone. Then put the SMTP values Mailgun gives you into
`.env.prod`:

```dotenv
EMAIL_BACKEND=smtp
SMTP_HOST=smtp.mailgun.org
SMTP_PORT=587
SMTP_USERNAME=<from Mailgun>
SMTP_PASSWORD=<from Mailgun>
SMTP_USE_TLS=true
EMAIL_FROM=AAP <no-reply@your-domain.ma>
```

---

## 7. Next steps

- Every command in detail, backups, updates and troubleshooting:
  [`beforeDeploy.md`](beforeDeploy.md).
- Possible next addition to the repository: ready-made production files
  (`docker-compose.prod.yml`, `Caddyfile`, `.env.prod.example`, `scripts/deploy.sh`,
  `scripts/backup.sh`), so that deploying becomes "fill in one file, run one command".
