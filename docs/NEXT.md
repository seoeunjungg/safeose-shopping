# App handoff

The tested local app is complete: 13,341 sourced listings across 14 categories; durable clarification and revision; explicit alternatives; real Keycloak login; NLIP; two replicas and HAProxy; PostgreSQL state; exact-offer approval; ownership/payment/$50 checks; concurrent retry prevention. Checkout is mocked and source prices are historical.

Start Docker Desktop and run `docker compose up -d --build`. Open http://localhost:8000 and sign in as `alice` / `alice-demo-password`. First launch downloads Qwen2.5:3B. Follow README.md, DEMO.md, and VALIDATION.md.

Final checks: 123 tests on each database engine, 14/14 conversational language cases, live failure/retry evaluation, and browser flow passed. Reproducible source package: `release/orchard-app.zip`.

The user handles report, video, and submission separately. Professor email remains draft-only. Cloud deployment and live retail/payment integrations are not implemented. Future professor feedback can guide further work without changing what these local results establish.
