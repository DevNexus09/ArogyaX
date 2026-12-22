# Trying the app on a phone (`make share`)

`make share` gives the app running on your computer a temporary public HTTPS address, for testing on
real phones and for showing it to the doctor. Nothing is deployed. HTTPS matters: phones only allow
service workers, installing and web push on a secure address.

> **Development data only.** Anyone who has the link can open it. Never enter real patient data, and
> stop the tunnel when you are done.

## Once

Install `cloudflared` (macOS: `brew install cloudflared`; Windows: `winget install Cloudflare.cloudflared`).
Quick tunnels need no Cloudflare account.

## Each time

```bash
make dev                       # 1. API, database, mail
cd frontend && pnpm dev        # 2. in a second terminal
make share                     # 3. in a third: prints https://<random>.trycloudflare.com
```

Open the printed address on the phone. The page and the API share it: Vite forwards `/api`,
WebSockets included, to `http://localhost:8000` (change that with `API_PROXY_TARGET`).

`pnpm dev` has no service worker. To test **installing or offline use**, serve the real build in step 2:

```bash
cd frontend && pnpm build && pnpm preview --port 5173 --strictPort
```

Then on the phone: open the address, install the app (Android: menu → *Install app*; iPhone: Share →
*Add to Home Screen*), turn on flight mode, and open it from its icon.

**Emails** go to Mailpit on your computer (<http://localhost:8025>), not to a real inbox. Their links
start with `http://localhost:5173`; on the phone, replace that part with the tunnel address.

## Checking the API and WebSocket

```bash
cd backend
uv run python scripts/smoke.py http://localhost:8000
```

This checks health, CORS, a refused login and a WebSocket echo. Use the API's own port: the Vite
server answers CORS preflights itself, so that one check fails through port 5173 or the tunnel. The
echo endpoint (`/api/v1/ws/echo`) does not exist when `APP_ENV=production`; use `--no-ws` there.

## Limits

- The address changes on every run. A phone treats each one as a new site: an app installed from an
  old address no longer reaches the server, and its local data stays behind.
- Your computer must stay on, awake and online.
- Everyone behind the tunnel counts as one visitor for the rate limits (10 logins a minute).
- Quick tunnels have no uptime promise. The hosted version comes in Task 16.1.
