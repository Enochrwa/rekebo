# Rekebo documentation index

| # | Document | Purpose |
|---|---|---|
| 00 | [Document review](00-document-review.md) | Gaps, contradictions and open questions in the business document, and the decision taken for each |
| 01 | [Product requirements](01-product-requirements.md) | Epics, user stories (MoSCoW), non-functional requirements, stage map |
| A1 | [Architecture overview](architecture/overview.md) | System context, modules, topology, request lifecycle |
| A2 | [Technology stack](architecture/tech-stack.md) | Every technology choice, alternatives rejected, free-tier and cost reality |
| A3 | [Data model](architecture/data-model.md) | Conventions, entities, RLS, Passport hash chain, ledger, erasure strategy |
| A4 | [API design](architecture/api-design.md) | REST conventions, auth flows, endpoint inventory, webhooks |
| A5 | [Security and privacy](architecture/security-and-privacy.md) | Data classification, threat model, controls, Law 058/2021 mapping |
| A6 | [Infrastructure and DevOps](architecture/infrastructure-and-devops.md) | Environments, hosting, CI/CD, backups, observability |
| A7 | [Frontend and mobile](architecture/frontend-and-mobile.md) | Web/mobile architecture, routing, design system, i18n, offline, budgets |
| A8 | [Repository structure](architecture/repository-structure.md) | Folder-by-folder layout and the rules that keep it stable |
| A9 | [Design system](architecture/design-system.md) | Ubudozi: tokens, line language, rules |
| ADR | [Decision records](adr/README.md) | One file per hard-to-reverse decision |
| D1 | [Sprint plan](delivery/sprint-plan.md) | Calendar, capacity, Sprint 0–12 in detail, Sprints 13–24 as epics |
| D2 | [Working agreements](delivery/working-agreements.md) | Branching, review, Definition of Ready/Done, testing pyramid |
| D3 | [Long-lead items](delivery/long-lead-items.md) | Non-code work with waiting time (legal, registrations, partners) |
| D4 | [Risk register](delivery/risk-register.md) | Engineering and delivery risks with owners and triggers |
| D5 | [Shop features backlog and early SEO](delivery/shop-features-backlog.md) | Candidate shop features, the proposed Conversations sprint rationale, SEO plan |

**Rule of thumb:** if a decision would force a data migration, a mobile-app forced upgrade, a URL change or a rewrite of more than one module, it is a one-way door and must have an ADR.
