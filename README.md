# Agro Mart — farm supplies & transport MVP

## What's included
- Separate CEO, client, buyer, seller and transport-driver workspaces, with server-side role checks.
- Farm supplies marketplace: seeds and seedlings, hay and animal feed, manure and organic fertilizer, soil inputs, veterinary services, tools, raw materials, livestock supplies and other supplies. Sellers submit listings; CEO approves them. Buyers and clients can order approved stock. Sellers update order status. Veterinary listings are service advertisements, not a veterinary booking or prescribing system.
- Agro Mart Transport: buyers, clients and sellers request cargo transport. Enter pickup, destination, estimated road distance, cargo weight and vehicle. The server calculates the quote using CEO-controlled rates. CEO approves drivers and assigns requests; drivers update pickup and delivery status. Requesters see their trip status.
- CEO can set base, per-km and per-kg rates and enable/disable each vehicle class. The starting rates are illustrative, not market prices. Existing requests retain their original quote. No automatic routing, GPS tracking, payments, driver verification or vehicle capacity checks are integrated. Verify routes, driver credentials and load suitability manually before dispatch.

## Run locally
Python 3.10+; no third-party packages. On Linux/macOS:
```
cd agromart-v2
export AGROMART_CEO_EMAIL='your-email@example.com'
read -s -p 'CEO password (12+ characters): ' AGROMART_CEO_PASSWORD; echo
export AGROMART_CEO_PASSWORD
python3 app.py
```
On Windows set the same environment variables in PowerShell using `$env:AGROMART_CEO_EMAIL=...` and `$env:AGROMART_CEO_PASSWORD=...`, then `python app.py`.
Open http://127.0.0.1:8000 . First start creates the database and CEO account. Register other roles on the site. There are no default credentials. Keep the CEO password private. Existing databases from the earlier version can be copied into this folder while both apps are stopped; back up first. The CEO credentials are only used to create a new database, not reset an existing account.

## Security and deployment
This is a local working MVP, not a production-ready or hosted service. The built-in HTTP server is for local testing only; do not expose it directly to the internet. Security includes salted PBKDF2 password hashing, session cookies, CSRF checks, parameterized SQL, role checks and audit events. No payment processing, AI service, Google cloud backup, network firewall, email verification, password recovery, MFA or automated driver verification is implemented. Before launch, use a qualified developer to deploy behind a production server and HTTPS reverse proxy, set AGROMART_HTTPS=1, add rate limiting, MFA, verified accounts, monitoring, privacy terms, secure backups and security testing. Do not use real sensitive customer data or accept payments until reviewed. Back up SQLite with its backup API or while stopped; protect and encrypt backups. Never publish the database or credentials.
