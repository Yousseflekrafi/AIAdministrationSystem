# Embedding AAP in your own application

Companies can show their AAP tables inside their own product (a customer portal, a
support tool) for their own users — with the same permission engine, masking, limits
and audit trail as inside AAP.

## Flow

```
Your server                         Your page (https://app.example.com)        AAP
-----------                         -----------------------------------        ---
1. POST /api/v1/embed/tokens  ───────────────────────────────────────────────▶ checks key secret
   Authorization: Bearer aapk_…                                               returns one-time token
   { external_user: {id, name} }                                              (≤ 10 min, single use)
          │ token
          ▼
2. your page gets the token ─▶ <script src="AAP/embed.js"> AAP.mount(el, {getToken})
                               iframe → AAP /embed  ──── "aap:ready" ────▶
                               postMessage({type:"aap:init", token}, AAP origin)
3.                                                       POST /embed/session { token,
                                                         parent_origin = event.origin } ─▶ origin ∈ key's allowed sites?
                                                                                         token unused? key not revoked?
                                                                                         → embed session (60 min, memory only)
4.                                                       /api/v1/embed/resources/{id}/records … ─▶ same records/AI code,
                                                                                         role = key's role, tables = key's tables
```

## Setting it up

1. **Settings → Embed in your app → New embed key** (owners and admins). Choose:
   - a **role** for embedded visitors (viewer, analyst, developer or admin; never above
     your own) — masking, read-only, export and delete rules follow that role;
   - the **tables** they may see;
   - the **allowed sites** (`https://app.example.com`, scheme + host only).
2. Copy the secret (`aapk_…`) once and store it on your server, e.g. `AAP_EMBED_KEY`.
3. Add a server route that mints a token for the signed-in user (Node example):

   ```js
   app.get('/aap-token', requireLogin, async (req, res) => {
     const r = await fetch('https://aap.example.com/api/v1/embed/tokens', {
       method: 'POST',
       headers: { Authorization: `Bearer ${process.env.AAP_EMBED_KEY}`, 'Content-Type': 'application/json' },
       body: JSON.stringify({ external_user: { id: String(req.user.id), name: req.user.name } }),
     })
     res.json(await r.json())
   })
   ```

4. Mount the panel on your page:

   ```html
   <div id="aap"></div>
   <script src="https://aap.example.com/embed.js"></script>
   <script>
     AAP.mount(document.getElementById('aap'), {
       getToken: () => fetch('/aap-token').then((r) => r.json()).then((j) => j.token),
       resource: 'orders', // optional: id or slug to open first
       lang: 'fr',         // optional: en | fr | ar
       theme: 'light',     // optional
     })
   </script>
   ```

Use **Preview** next to a key to see exactly what embedded visitors get, inside AAP.

## Security model

- **The key secret never reaches a browser.** Only its SHA-256 is stored; it can be
  revoked at any time and every embedded request re-checks it (revocation is immediate).
- **Tokens are one-time and short-lived.** The init token is signed with a key derived
  from `SECRET_KEY` (different from user tokens), expires within minutes and can be
  exchanged once (Redis `SET NX`; the exchange fails closed if Redis is down).
- **Origin binding.** The iframe reports the parent origin from the browser's
  `postMessage` event (`event.origin`, which page scripts cannot forge) and the server
  requires it to be one of the key's allowed sites. This prevents a leaked token from
  being used to frame AAP on another site. It is defense in depth: the primary control is
  that only your server can mint tokens.
- **Same permission path.** Embedded requests resolve to the same `DataContext` as
  members and run through the permission engine → planner → validator → executor with
  the key's role, limited to the key's tables. Hidden columns stay hidden, masked
  columns stay masked, an embedded viewer cannot export or write.
- **Accountability.** Every action is audited as `actor_type = api_key` with the embed key
  id and your external user's id and name; it shows up in Monitoring, Audit logs and the
  "last change" of each table card ("Nadia (embedded)").
- **Isolation.** An embed session is not a member session (and vice versa): user tokens
  are refused by `/embed/*`, embed tokens by everything else. The embed page never reads
  the browser's AAP member session.
- **Clickjacking.** Only `/embed` may be framed. Every other page sends
  `X-Frame-Options: DENY` and `Content-Security-Policy: frame-ancestors 'none'`.

## Production web server

The Vite dev server sets the frame headers (see `frontend/vite.config.ts`). In
production, the server that serves the built frontend must do the same, e.g. nginx:

```nginx
location = /embed { add_header Content-Security-Policy "frame-ancestors *" always; try_files $uri /index.html; }
location = /embed.js { add_header Cache-Control "public, max-age=300"; }
location / {
  add_header X-Frame-Options "DENY" always;
  add_header Content-Security-Policy "frame-ancestors 'none'" always;
  try_files $uri /index.html;
}
```

## API reference

| Endpoint | Auth | Purpose |
|---|---|---|
| `GET/POST /api/v1/organizations/{org}/embed-keys` | member (owner/admin) | list / create keys |
| `DELETE /api/v1/organizations/{org}/embed-keys/{id}` | member (owner/admin) | revoke |
| `POST /api/v1/organizations/{org}/embed-keys/{id}/preview` | member (owner/admin) | preview token (AAP's own origin only) |
| `POST /api/v1/embed/tokens` | `Bearer aapk_…` (server-side) | mint a one-time token |
| `POST /api/v1/embed/session` | one-time token + parent origin | open an embed session |
| `GET /api/v1/embed/resources[/{id}]` | embed session | allowed tables |
| `/api/v1/embed/resources/{id}/records…` | embed session | list, filter, aggregate, CRUD, export (role permitting) |
| `POST /api/v1/embed/resources/{id}/ai/ask` | embed session | Ask AI inside the embed |

## Not included yet

Single sign-on (OIDC/SAML) instead of minted tokens, white-label theming beyond
light/dark, and per-key rate limits configurable in the UI.
