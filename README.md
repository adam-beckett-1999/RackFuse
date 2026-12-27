# RackFuse

![RackFuse](docs/readme-banner.svg)

RackFuse is an open-source, self-hosted infrastructure power management controller being developed for APC UPS and rack PDU fleets. Its goal is a central management experience, not just a monitoring dashboard.

## Status

This is an early Phase 1 foundation, **not production-ready**. Administrators can discover explicitly supplied hosts and separately opt saved devices into identity polling and standard SNMP measurements. The overview displays the latest sampled results, not guaranteed current device health; device inventory is administrator-only. A separate simulated inventory API remains for development. APC enterprise OID matching is not verified model detection or compatibility. APC-specific telemetry, historical metrics, and device control are not implemented. Local account authentication, server-side sessions, and basic administrator/viewer roles are implemented. The Compose setup disables the Secure cookie attribute for local HTTP only; use HTTPS and secure cookies before any non-local deployment. Do not expose this development environment to untrusted networks or connect it to real devices without first reviewing the security guidance.

## Development setup

Requirements: Docker with Compose. Copy `.env.example` to `.env` if you need optional settings; never commit `.env`. Then run:

```sh
docker compose up --build
```

Open http://localhost:5173. The development API is at http://localhost:8000, with OpenAPI documentation at http://localhost:8000/docs. Both ports bind to localhost. The backend applies Alembic migrations before starting. SQLite data persists in the `sqlite_data` volume; `docker compose down -v` deletes it. Protect database files and backups, which include account and session data. Use SQLite's backup API or stop the backend before copying the database. SQLite is intended for a single backend instance; concurrent writes are serialized.

Before the first sign-in, create the initial administrator with `docker compose exec backend python -m app.auth.cli create-admin`.

Before saving device connection credentials, generate a dedicated Fernet key and set `DEVICE_ENCRYPTION_KEY` in `.env`:

```sh
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Do not reuse `OIDC_ENCRYPTION_KEY`. Back up both keys separately from the database; losing the device key makes saved SNMP community strings unrecoverable. Device credentials are encrypted at rest but SNMPv1/v2c sends community strings in cleartext over the network. Use a read-only community on an isolated management network; do not use a write-enabled community. SNMPv3 and control operations are not implemented. When adding a discovered device, you can enter AP7920 or SMT1500RMI2U as an inventory label, but neither model has been tested for RackFuse compatibility. The UPS needs a compatible configured network-management interface.

For local development without Docker, use Python 3.12+ and Node.js 24. The backend uses a local SQLite database at `backend/rackfuse.db`, or a SQLite `DATABASE_URL` if set. Remove any exported `POSTGRES_*` settings first; they cause startup to fail rather than silently create an empty database.

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements-dev.txt
cd backend
alembic upgrade head
python -m app.auth.cli create-admin
SESSION_COOKIE_SECURE=false uvicorn app.main:app --reload --no-access-log --no-proxy-headers
```

The CLI prompts for a username and password without echoing the password. Passwords must be at least 12 characters. Authenticated administrators can create viewer accounts and reset existing local viewer passwords in the UI; resets revoke all sessions for that account. Communicate the new password securely and have the user change it after signing in; a change is not enforced automatically. Administrators must use their own password change form, and resets cannot add a password to an OIDC-only account. Users can change their own password, which revokes their other sessions. Public registration is disabled. Local non-HTTPS development must set `SESSION_COOKIE_SECURE=false` in the backend environment. The default is `true`. Docker Compose defaults to disabling Secure cookies because the development UI uses localhost HTTP.

In another terminal, run `cd frontend && npm ci && npm run dev`. The Vite server proxies `/api` to `http://localhost:8000`.

## Reverse proxy (development only)

RackFuse supports a reverse proxy at the **domain root**, not under a path prefix. This does not make the development setup production-ready; do not expose it to untrusted networks. Keep the existing backend and Vite ports bound to localhost and restrict access to the proxy. Use HTTPS and set `SESSION_COOKIE_SECURE=true` when accessing it over HTTPS. This changes the Compose default of `false`, which is only for local HTTP.

Configure the proxy to reject unexpected `Host` headers, send `/api` and `/api/*` directly to the backend at `127.0.0.1:8000`, and send all other paths to Vite at `127.0.0.1:5173`. Preserve the public `Host` header for Vite, and proxy WebSocket upgrades for Vite's development client. Set `RACKFUSE_ALLOWED_HOSTS` to a comma-separated list of exact public DNS hostnames, without schemes or ports, for example `rackfuse.example.test`. Restart the frontend after changing it. Localhost remains available. Do not use wildcard hosts or Vite's `allowedHosts: true`.

By default, the backend ignores forwarded headers. In **Settings → Reverse proxy**, administrators can enter a comma-separated list of exact trusted proxy IP addresses and restart the backend to apply it. Alternatively, set `TRUSTED_PROXY_IPS` in the backend environment or Compose `.env`; a nonempty value overrides and locks the UI setting. Use `TRUSTED_PROXY_IPS=none` to explicitly disable trust even when a UI setting exists. Invalid addresses prevent startup. IP ranges, hostnames, and wildcards are not supported. The UI displays active and saved settings separately. After changing Compose environment values, run `docker compose up -d` to recreate affected containers; `docker compose restart` alone does not apply changed environment values.

The trusted address must be the immediate peer address **as seen by the backend**, which can differ from the proxy's host address because of Docker networking. Trust only addresses exclusively controlled by your proxy; in particular, trusting loopback or a shared Docker gateway can also trust other local processes or containers. Prevent direct backend access by untrusted clients. The proxy must discard client-supplied `X-Forwarded-For` and `X-Forwarded-Proto` and set them itself; otherwise clients can spoof their address and bypass per-client login limits. Only `X-Forwarded-For` and `X-Forwarded-Proto` are processed, not `Forwarded` or `X-Forwarded-Host`. For chained proxies, all trusted hops must be controlled and correctly sanitize these headers. The local rate limiter remains in-process; use proxy-side rate limiting too.

Uvicorn's own proxy-header handling must remain disabled with `--no-proxy-headers`; RackFuse applies its own trusted-IP configuration instead. Keep access logging disabled or configure logs to exclude OIDC callback query strings, cookies, tokens, and secrets. If OIDC is enabled, register the public HTTPS callback `https://your-host/api/auth/oidc/callback` and configure the same URI in RackFuse.

## Optional OIDC sign-in

Administrators can configure one trusted provider in **Settings → OIDC provider configuration**. Before doing so, generate a Fernet key with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` and set `OIDC_ENCRYPTION_KEY` in the backend environment (or local `.env` for Compose). Keep the key outside the database, restrict access to it and back it up separately: losing or changing it makes the stored client secret unreadable until the provider is reconfigured. The client secret is encrypted in the database and is never returned by the settings API. Enter it again when saving changes. Protect the environment, database backups and transport as well; encryption at rest does not protect a compromised running server.

Environment variables and Compose `.env` files are not encrypted by RackFuse; protect them with operating-system permissions or an external secret manager. The database also temporarily stores OIDC PKCE verifiers and nonces for in-progress flows; expired flows are removed when another flow starts.
Device SNMP credentials are encrypted using the separate `DEVICE_ENCRYPTION_KEY`; never log or expose them through the API. Only administrators can discover or manage devices. Discovery requires confirmation and accepts at most 16 individually specified hosts, with one read-only identity GET per host; attempts and outcomes are audited. It does not scan subnets or save discovered devices or credentials. To adopt a successful result, select **Add device** in discovery, enter its details and re-enter the read-only community; then explicitly save the connection. Edit existing connections under **Connected devices**.

Administrators may explicitly enable identity polling per saved connection, with an interval of 30–3600 seconds (default 60). Polling is disabled by default, survives backend restarts when enabled, and uses the saved read-only credentials. Editing a device disables polling and requires re-enabling it. Disabling polling prevents future scheduled requests, but an in-flight request may finish; stale results are discarded. One single-process backend worker polls devices sequentially, so the interval is a minimum and checks may be delayed by other devices or timeouts. Do not run multiple backend instances or workers against the same database. The UI refreshes stored results every 10 seconds; a failed check is not a diagnosis of the device. Manual tests and discovery require explicit confirmation. Both manual checks and polling send a bounded, single read-only SNMP GET for `sysDescr` and `sysObjectID`, without retries.

Standard measurements require a **separate opt-in** in the device polling controls and are disabled for existing devices after migration. Confirmation and audit records cover this choice. When enabled, each poll also reads the [RFC 3418](https://www.rfc-editor.org/rfc/rfc3418) SNMP management-agent uptime counter; UPS-labelled devices are probed for supported [RFC 1628](https://www.rfc-editor.org/rfc/rfc1628) battery, output source and output-line measurements. The uptime is not necessarily device uptime and wraps after approximately 497 days. Battery voltage and current are DC; output voltage and current are RMS. Runtime is an estimate, and output load may exceed 100%. Unsupported or invalid values are unavailable, never zero. SNMPv1 unsupported-object responses and SNMPv2c exception values are handled individually. Output tables are limited to eight rows per metric and indicate truncation. Measurements use bounded read-only GET/GETNEXT requests without retries; stopping measurement polling prevents subsequent requests, although one already sent may finish.

The dashboard timestamps the start of the most recent measurement poll, marks it stale after twice the configured interval, and clears readings when a measurement or identity request fails or the setting is disabled. Readings are collected sequentially, not simultaneously. A stale sample can also reflect a delayed or stopped worker; it is not proof of device failure. Only the latest result is stored. The configured type determines whether UPS standard objects are probed; it does not verify the actual device or its SNMP capabilities. The AP7920 and SMT1500RMI2U, their network-management cards, and firmware have not been tested with these readings. The AP7920's per-outlet state and power readings are not implemented or assumed available.

An APC enterprise OID match only indicates that `sysObjectID` falls under APC's enterprise subtree in the PowerNet MIB; it does not verify a device model, supported capabilities, firmware, or telemetry. SNMPv1/v2c is not encrypted in transit; keep it on a trusted management network and use a read-only community. SNMPv3, APC-specific telemetry, outlet control, and UPS operations are not implemented.

Alternatively, configure `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`, and `OIDC_REDIRECT_URI` in the backend environment. If any of these are set, the environment takes precedence and UI changes are blocked; remove all four to use UI-managed settings. Register the exact redirect URI with the provider; for the local Vite UI use `http://localhost:5173/api/auth/oidc/callback`. The issuer and provider endpoints must use HTTPS. The callback must use HTTPS except on loopback. The provider must advertise PKCE S256 and RS256 ID tokens and support client-secret basic authentication. Only configure providers trusted by the administrator; the server contacts the configured provider and its advertised endpoints.

Changing or disabling the provider invalidates outstanding sign-in flows and can lock out OIDC-only accounts. Their links are retained; restoring the same provider allows them to sign in again. Keep a working local administrator account before making changes.

Sign in locally and use **Settings → OIDC sign-in** to connect an identity to an existing account. Accounts are never associated by email. A first-time unlinked OIDC sign-in creates a viewer with a generated username and no local password; it cannot administer users or disconnect its only sign-in method. The provider controls who can authenticate, so restrict access there before enabling automatic provisioning. Administrators continue to be bootstrapped locally.

Authorization codes appear in the callback URL. The development server disables access logs; configure any reverse proxy and application server not to log callback query strings, cookies, tokens, or client secrets. Use HTTPS and secure cookies outside loopback, and do not expose this development environment publicly.

## Checks

```sh
(cd backend && python -m pytest && ruff check .)
(cd frontend && npm ci && npm run lint && npm test && npm run build)
docker compose config --quiet
```

Avoid printing resolved Compose configuration when it contains secrets. Tests do not require hardware.

## Design and plans

See [architecture](docs/architecture.md), [roadmap](docs/roadmap.md), and [development conventions](AGENTS.md). Future work includes administrator account recovery and lifecycle management, SNMPv3, verified APC capability profiles and telemetry, and audited and confirmed device operations. No model-specific hardware capabilities are assumed.
