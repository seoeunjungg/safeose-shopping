# SafeOSE submission packet

Title: Secure Task Continuity for Load-Balanced NLIP Shopping Agents

Author: Seoeun Jung; University of Illinois Urbana-Champaign; seoeunj2@illinois.edu. No coauthors.

Primary proposed focus: Area 06, single-agent access control. The prototype does not implement all possible Area 06 extensions; ordinary logs are not tamper-evident and delegation chains are outside scope.

Repository: https://github.com/seoeunjungg/safeose-shopping

Report: `output/pdf/report.pdf`; editable ACM two-column source: `submission/report/report.tex`.

Video: NOT YET RECORDED. Follow `submission/DEMO_SCRIPT.md`, then provide a 3–5-minute author-presented recording and reviewer-accessible link/file as the actual portal requests. Do not submit the script in place of a recording.

Submission site: https://safeose27-hackathon.hotcrp.com/ . Existing portal sign-in is required. Do not invent account credentials. The public portal currently displays a December 5, 2026 06:59:59 EST deadline (05:59:59 Chicago), matching December 4 AoE.

## Abstract for the form

A shopping task may begin on one agent replica and finish on another. Orchard implements an authenticated NLIP shopping workflow with a buyer client, one load-balanced endpoint, two interchangeable replicas, and shared PostgreSQL state. Durable task revisions preserve the basket across clarification, refresh, and process failure. OAuth authentication travels inside NLIP; explicit approval sends a versioned structured JSON placeOrder operation for the current authoritative offer. The server enforces task and payment-reference ownership, an independent $50 ceiling, offer validity, and transactional mock-order deduplication. A browser failover test completed the same $8.87 basket on the surviving replica and recovered a deliberately lost purchase response without reapproval; PostgreSQL contained one order. Sixteen concurrent purchase submissions also produced one order. The final suite passed 137 tests on each database plus two frontend regressions. A fresh-volume Docker Compose installation, OAuth login, and purchase passed. The artifact includes 13,341 historical catalog listings across fourteen categories, source provenance, evaluation records, and reproduction commands. Purchases are mocked; production hosting and complete ECMA security-profile certification are not claimed.

## Before final submission

- [x] Public repository URL opens without account-specific access; source/license/data attribution/setup/evidence present.
- [ ] Read the full report and confirm authorship, claims and selected area.
- [x] Report verified: four pages total, ACM double column; every page rendered and visually inspected.
- [ ] Record/watch 3–5-minute author-narrated demo; verify reviewer access to its link.
- [ ] Sign in to HotCRP; inspect actual required fields, conflicts and attestations.
- [ ] Upload final PDF and supply repository/video fields or links as requested.
- [ ] Do not infer legal/ethics declarations or conflicts; author answers them.
- [ ] Complete final submission and retain confirmation/submission ID.

Current status must not be described as submitted until HotCRP confirms it. Public app hosting is not required by the published rules.
