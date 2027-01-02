# Human tasks: what only a person can do before and at launch

Everything here is outside what the repository can do for itself: contracts, regulators, vendors, real devices, real phones, money, and judgement calls. Each line says **who**, **what blocks on it**, and **how we know it is done**. Update the Status column as things close; the launch gate ([launch-checklist.md](launch-checklist.md)) refers to these ids.

Status: `open` · `in progress` · `done (date, who)`.

## A. Do first (security hygiene)

| Id | Task | Owner | Blocks | Done when | Status |
|---|---|---|---|---|---|
| H-01 | **Revoke the GitHub personal access token that was pasted into the Sprint 11 chat** (GitHub → Settings → Developer settings → Fine-grained tokens) and create a new one with repo scope only if still needed. Remove stored copies; `git remote -v` on any machine that used it should show a URL without a token. | Repo owner | Nothing technical, but the token has write access to the repo | Old token shows "revoked" in GitHub | open |
| H-02 | Turn on GitHub branch protection for `main` with required checks: backend-ci, web-ci, mobile-ci, commits, secrets-scan, ops-drill (path-filtered) | Repo owner | Safe merging | Settings screenshot or API output saved | open |

## B. Regulator, legal and vendors (long lead; see [long-lead-items.md](long-lead-items.md))

| Id | Task | Owner | Blocks | Done when | Status |
|---|---|---|---|---|---|
| H-10 | **NCSA registration** as data controller/processor and decision on a DPO (L-03). Keep the registration number and the NCSA breach-notification contact in the password manager and in [breach-response.md](../runbooks/breach-response.md) | Founder | First real customer record | Registration certificate on file | open |
| H-11 | **Lawyer review and approval** of the privacy notice and terms drafts in the app (`/legal/privacy`, `/legal/terms`; text in `packages/i18n/src/messages/*.json` under `legal`) and of [security-and-privacy.md](../architecture/security-and-privacy.md) §2 (L-02). Then set `NEXT_PUBLIC_LEGAL_REVIEWED=true`, `NEXT_PUBLIC_LEGAL_UPDATED=<date>`, `NEXT_PUBLIC_PRIVACY_EMAIL=<real mailbox>` in the web build so the draft banner disappears | Founder + counsel | Public launch; Play Store data-safety form | Written sign-off; banner gone on production | open |
| H-12 | **Authorisation or legal opinion** for processing by vendors outside Rwanda: Meta/WhatsApp, SMS aggregator, error tooling, CDN (L-04) | Founder + counsel | Real messages | Opinion or NCSA letter on file | open |
| H-13 | Meta WhatsApp Business verification, number and **template approval in rw/en/fr** incl. `rekebo_message_shop`, `rekebo_message_customer` and inbound messaging (L-05, L-17) | Founder | WhatsApp sign-in codes and relay | Templates show "approved" in Business Manager | open |
| H-14 | SMS sender-ID registration with RURA rules and the **two-way short code** pointed at `/v1/webhooks/sms-inbound` (L-06, L-18) | Founder | SMS fallback and replies | Test SMS arrives with the sender name; reply reaches the webhook | open |
| H-15 | Insurance and terms wording for warranty cards and dispute mediation (L-13); accountant opinion on receipts/VAT (L-11) | Founder | Wording in terms; fee model | Written advice | open |
| H-16 | **External penetration test** by an independent firm using [pen-test-report.md](pen-test-report.md) as the brief. Triage findings; fix critical/high before launch; retest | Founder + vendor | Launch gate (no open critical/high) | Final report with zero open critical/high | open |

## C. Infrastructure that needs contracts, accounts or physical access

| Id | Task | Owner | Blocks | Done when | Status |
|---|---|---|---|---|---|
| H-20 | Rwanda hosting contract and provisioning: app host, data host, small observability host, private network ([onboard-new-vps.md](../runbooks/onboard-new-vps.md)) (L-07) | Founder + engineer | Production | Hosts reachable; `docker compose` runs | open |
| H-21 | Second backup provider contract and bucket; copy `/etc/rekebo/backup.key` passphrase to the password manager **and** a sealed offline copy | Founder | Backups | `infra/backup/backup.sh` prints `backup ok` with both targets | open |
| H-22 | **Real restore drill** against the secondary provider on an isolated VM; paste the JSON into [drill-log.md](../runbooks/drill-log.md). The launch gate needs one inside the last 30 days | Engineer | Launch gate | Drill log line dated within 30 days | open |
| H-23 | DNS: `api`, apex, wildcard to the app host; DNS-01 credentials for Caddy wildcard certificates; build Caddy with your DNS provider module | Engineer | HTTPS | `curl -I https://api.<domain>/v1/meta/ready` returns 200 | open |
| H-24 | Generate and store production secrets (JWT signing key, `AUTH_HMAC_KEY_BASE64`, `FIELD_ENCRYPTION_KEK_BASE64`, `BLIND_INDEX_PEPPER_BASE64`, `METRICS_TOKEN`) in the password manager; write `/etc/rekebo/*.env` (mode 600). **Never lose the blind-index pepper** | Founder | Production start | App starts; `MFA_ENFORCE_STAFF=false` is rejected | open |
| H-25 | Stand up the observability host (`infra/docker/compose.observability.yml`); set `SENTRY_DSN`; fill `/etc/rekebo/alert-relay.env` and get the `rekebo_alert` WhatsApp template (one body parameter) approved | Engineer | Paging | A test alert reaches a phone within a minute | open |
| H-26 | Configure the `deploy` workflow: `staging` and `production` environments (required reviewers on production), secrets `DEPLOY_SSH_KEY` and `DEPLOY_KNOWN_HOSTS`, variables `DEPLOY_HOST`, `DEPLOY_PATH`, `SMOKE_URL` | Engineer | Push-button releases | A tagged release deploys to staging then production | open |
| H-27 | Set repository variables `STAGING_URL` and `STAGING_SHOP_SLUG` so the nightly `web-perf` Lighthouse job runs | Engineer | Perf monitoring | First green run uploaded | open |
| H-28 | Run the `ops-drill` workflow once on GitHub (it has only been exercised through the same scripts locally) | Engineer | Trust in the monthly drill | Green run with `drill-results` artifact | open |

## D. People and process

| Id | Task | Owner | Blocks | Done when | Status |
|---|---|---|---|---|---|
| H-30 | **Every staff member enrols their authenticator** and stores their recovery codes before production (staff routes are closed until they do). Decide who holds the break-glass admin ([lost-mfa-device.md](../runbooks/lost-mfa-device.md)) | Founder | Staff access | Each staff account shows "Second step on" | open |
| H-31 | Name the **on-call rota** and run one paging test; agree severities and who can approve a rollback ([incident-triage.md](../runbooks/incident-triage.md)) | Founder | Launch gate | Rota published; test page acknowledged | open |
| H-32 | **Support**: staff the support phone/WhatsApp line, adopt [support-playbook.md](support-playbook.md), agree escalation to engineering | Founder / ops lead | Launch | Support rota and a test ticket through the playbook | open |
| H-33 | Breach drill: tabletop the [breach-response.md](../runbooks/breach-response.md) steps with [ncsa-breach-notification-template.md](ncsa-breach-notification-template.md) once | Founder + engineer | Confidence under pressure | Notes saved | open |
| H-34 | **Pilot go/no-go** meeting against the launch checklist; choose the launch date and the communication plan | Founder | Public launch | Decision recorded | open |

## E. Language, devices and stores

| Id | Task | Owner | Blocks | Done when | Status |
|---|---|---|---|---|---|
| H-40 | **Native Kinyarwanda copywriter** replaces every `[rw-todo]` string (about 2,150 today: the app, the second-step screens, the legal drafts, the Play listing) and a French reviewer checks the French (L-09) | Founder | Kinyarwanda launch | `pnpm --filter @rekebo/i18n check` reports 0 awaiting | open |
| H-41 | Real-device checks the sandbox cannot do: TalkBack and VoiceOver passes on sign-in, second step, request and quote flows; a 2 GB low-end Android phone for startup time and memory (R8); push on a physical phone; Maestro flows | QA / engineer | Accessibility and performance sign-off | Checklist filled in with device models | open |
| H-42 | Apple/Google developer accounts, EAS credentials (`EXPO_TOKEN`), Play service-account key and Console app, store data-safety and privacy-policy URL (L-12) | Founder | Store release | Internal-track build installed from Play | open |
| H-43 | Raise `MIN_SUPPORTED_MOBILE_VERSION` only after the new store build has rolled out | Engineer | Forcing updates | Old app shows the update screen; new app does not | open |
| H-44 | **Curate the first device model pages** from real sources (`/admin/models`); start with the models pilot shops see most | Founder / agent | Know Your Device is empty without them | 20 published pages with sources | open |
| H-45 | Source and approve the impact mass factors, then bump the method version | Founder | Quoting impact figures externally | Sources recorded in ADR-0031 | open |
| H-46 | WhatsApp template approval for `rekebo_reminder_warranty` and `rekebo_reminder_battery`; review the Kinyarwanda reminder push text | Founder | Reminder messages | Templates approved | open |
| H-47 | **Revoke the GitHub token pasted into the Sprint 12 chat** | Repo owner | Nothing technical; it has write access | Token shows revoked | open |

## G. Before charging anyone (Sprint 13)

| Id | Task | Owner | Blocks | Done when | Status |
|---|---|---|---|---|---|
| H-48 | **Revoke the GitHub token pasted into the Sprint 13 chat**, and check H-01 and H-47 while there | Repo owner | Nothing technical; it has write access | Token shows revoked | open |
| H-50 | Decide the `plus` price; set it in `/admin/billing` | Founder | Any invoice | Plan is on sale | open |
| H-51 | Register a MoMo merchant code; enter code and account name in `/admin/billing` | Founder | Payments | A test payment appears on the statement | open |
| H-52 | Lawyer and accountant: guarantee wording, subscription terms, receipts, VAT | Founder + counsel | Charging | Written sign-off; terms updated | open |
| H-53 | Set `unlock_enquiries` and `monthly_guarantee` from pilot data (both default to 3, a placeholder) | Founder | The promise made to shops | Values recorded | open |
| H-54 | Set `REKEBO_ROOT_DOMAIN` for the web **build** and runtime; confirm the wildcard certificate (H-23) | Engineer | Shop subdomains | `https://<shop>.<domain>` loads | open |
| H-55 | Read Google Play and Apple billing policy before setting `MOBILE_BILLING_PAYMENTS_ENABLED=true` | Founder | Paying inside the app | Decision recorded in ADR-0032 | open |
| H-56 | Write the web `Dockerfile` for `rekebo-web` (referenced by `compose.prod.yml`, not in the repo) | Engineer | Production web | Image builds and runs | open |
| H-57 | WhatsApp or SMS billing reminders: decide and get templates approved (today: in-app and push only) | Founder | Off-app reminders | Decision recorded | open |
| H-58 | Recruit and vet the first parts suppliers (Stage 5 gate: 50); decide what a moderator checks before approving | Founder | Parts Radar being useful | First suppliers approved, criteria written down | open |
| H-59 | **Revoke the GitHub token pasted into the Sprint 14 chat** (and any still open from H-01, H-47, H-48) | Repo owner | Nothing technical; it has write access | Token shows revoked | open |
| H-60 | Translate the Sprint 15 strings into Kinyarwanda and check the French | Founder + copywriter | rw users of part requests and advice | No `[rw-todo]` in `partOrders`, `recommend`, `advisor` | open |
| H-61 | Check the recommendation weights and advisor thresholds with technicians and customers | Founder | Trust in the advice | Feedback recorded, ADR-0034 updated | open |
| H-62 | **Revoke the GitHub token pasted into the Sprint 15 chat** | Repo owner | Nothing technical; it has write access | Token shows revoked | open |
| H-63 | **Revoke the GitHub token pasted into the Sprint 16 chat** | Repo owner | Nothing technical; it has write access | Token shows revoked | open |
| H-64 | Choose a BNR-licensed aggregator, finish KYC, get sandbox keys (L-08); then write its adapter and run `tests/payments` against it | Founder + engineer | Real online payment | A sandbox charge with the chosen provider succeeds | open |
| H-65 | Confirm with counsel the collection of Rekebo's own fees through the aggregator, and add it to the privacy notice (payer number goes to the provider) | Founder + counsel | Switching payment on in production | Advice recorded, notice updated | open |
| H-66 | Translate the Sprint 16 strings into Kinyarwanda and check the French | Founder + copywriter | rw users of online payment | No `[rw-todo]` under `billing.online`, `billing.receipt` | open |
| H-67 | Name who works the payment review queue and compares `psp_clearing` with provider settlements | Founder | Unapplied money being returned | Owner named in the payments runbook | open |
| H-68 | **Revoke the GitHub token pasted into the Sprint 17 chat** | Repo owner | Nothing technical; it has write access | Token shows revoked | open |
| H-69 | Confirm the chosen aggregator can hold, release and refund, honours our reference as an idempotency key, and pays shops directly (L-08) | Founder + engineer | Deposits in production | Written confirmation, adapter passes `tests/payments` | open |
| H-70 | Counsel: deposits and dispute splits under BNR rules; terms for the 48-hour release, cancellation refunds and who pays fees | Founder + counsel | Deposits in production | Advice recorded, terms published | open |
| H-71 | Decide with shops: parts cap (70%), grace period (48 h), refund of all held money on any cancellation | Founder | Fair deposits | Decision recorded in ADR-0036 | open |
| H-72 | Translate the Sprint 17 strings into Kinyarwanda and check the French | Founder + copywriter | rw users of deposits | No `[rw-todo]` under `deposits` and the new notices and errors | open |
| H-73 | Name who works the staff money queue and daily reconciliation | Founder | Stuck money | Owner named in the payments runbook | open |

## F. Not a task, a reminder
Passkeys (second factor on the device itself) were left out of Sprint 11 on purpose ([ADR-0029](../adr/0029-staff-second-step.md)). Revisit after launch when more staff are on modern phones.
| H-74 | Revoke the GitHub token pasted in chat for Sprint 19 | Founder | Repository safety | Token deleted in GitHub settings | open |
| H-75 | Review ADR-0038, above all shops-only selling and self-inspection | Founder | Second-Life rules | ADR marked accepted or changed | open |
| H-76 | Translate the Sprint 19 strings into Kinyarwanda and check the French | Founder + copywriter | rw buyers and sellers | No `[rw-todo]` under `market`, `problems.listing`, listing notices and push copy | open |
| H-77 | Walk listing, photo upload, sale and hand-over on a real phone | Founder | Release confidence | Steps pass on Android | open |
| H-78 | Revoke the GitHub token pasted in chat for Sprint 20 | Founder | Repository safety | Token deleted in GitHub settings | open |
| H-79 | Review ADR-0039, above all verified-shops-only offers and the value thresholds | Founder | Trade-in and value rules | ADR marked accepted or changed | open |
| H-80 | Translate the Sprint 20 strings into Kinyarwanda and check the French | Founder + copywriter | rw owners and shops | No `[rw-todo]` under `tradeIn`, `value`, trade-in notices and push copy | open |
| H-81 | Walk a trade-in from request to hand-over on a real phone with a test shop | Founder | Release confidence | Steps pass on Android | open |
| H-82 | Revoke the GitHub token pasted in chat for Sprint 21 | Founder | Repository safety | Token deleted in GitHub settings | open |
| H-83 | Review ADR-0040, above all the limits, automatic confirmation and what shops see | Founder | Fleet rules | ADR marked accepted or changed | open |
| H-84 | Decide who verifies organisations and what proof is needed | Founder | Fleet trust | Written rule used by staff | open |
| H-85 | Translate the Sprint 21 strings into Kinyarwanda and check the French | Founder + copywriter | rw organisations and shops | No `[rw-todo]` under `fleet`, its notices and push copy | open |
| H-86 | Walk an import, a group quote and a report with one institution on real devices | Founder | Release confidence | Steps pass on web and Android | open |
| H-87 | Revoke the GitHub token pasted in chat for Sprint 22 | Founder | Repository safety | Token deleted in GitHub settings | open |
| H-88 | Review ADR-0041; set `CHEKI_FEE_RWF`, `CHEKI_PLATFORM_BPS`, `CHEKI_MAX_OWED_RWF` (current values are placeholders) and decide `CHEKI_ENABLED` | Founder | Cheki launch (it is on by default) | Values set in production | open |
| H-89 | Counsel: liability for a wrong report, terms for inspectors, and collecting the share | Founder + counsel | Cheki launch | Advice recorded | open |
| H-90 | Decide what proof an inspector must show, and who approves and audits | Founder | Trust in reports | Written rule used by staff | open |
| H-91 | Translate the Sprint 22 strings and the seeded checklists into Kinyarwanda; check the French | Founder + copywriter | rw buyers and inspectors | No `[rw-todo]` under `cheki` or in checklist labels | open |
| H-92 | Walk a booking, inspection, report and payment with one inspector on a real phone | Founder | Release confidence | Steps pass on web and Android | open |
| H-93 | Set the agent payout amount and minimum, confirm tax treatment with an accountant, then set `AGENT_PAYOUTS_ENABLED` | Founder + accountant | Paying agents | Values set in production | open |
| H-94 | Provision the standby database and set `DATABASE_READ_URL` in staging, then production | Founder | Replica in use | Dashboard reads served by the standby | open |
| H-95 | Translate Sprint 23 strings to Kinyarwanda; commission Kiswahili using `pnpm --filter @rekebo/i18n sw` | Founder + copywriter | rw users, Kiswahili launch | No new `[rw-todo]`; `sw` reviewed | open |
| H-96 | Revoke the GitHub token pasted in chat for Sprint 23 | Founder | Repository safety | Token deleted in GitHub settings | open |
| H-97 | Revoke the GitHub token pasted in chat for Sprint 24 | Founder | Repository safety | Token deleted in GitHub settings | open |
| H-98 | Review the Kinyarwanda words in `voice/service/parser.py`; translate the Sprint 24 strings | Founder + copywriter | Voice pilot in rw | Words confirmed; no `[rw-todo]` under `voice` or `companion` | open |
| H-99 | Review ADR-0044 and ADR-0045, and confirm or change the voice pilot bar | Founder | Pilot verdict | ADRs marked accepted or changed | open |
| H-100 | Choose a speech provider (contract, data location, price), then record consented noisy clips and run `scripts/evaluate_asr.py` | Founder + counsel | Turning on `SAUTI_ENABLED` | Scores recorded; privacy notice updated | open |
| H-101 | Test recording on a low-end Android phone; add the microphone to the Play data-safety form | Founder | Release with voice | Steps pass; form saved | open |
| H-107 | Revoke the GitHub token pasted in chat for the Sprint 26 follow-up (and every earlier one still open, see H-103) | Founder | Repository safety | Token deleted in GitHub settings | open |
| H-108 | Set the repository variables `NEXT_PUBLIC_API_URL` and `NEXT_PUBLIC_SITE_URL`; create the host secrets and env files (runbooks/deploy.md) | Founder + engineer | First tagged release | `deploy.sh` releases a tag | open |
| H-109 | After the repository split, add the `CONTRACT_SYNC_TOKEN` secret to the web and mobile repositories | Founder | Automatic contract updates | `contract-sync` opens or skips cleanly | open |
| H-110 | Put `EXPO_PUBLIC_API_URL` in the EAS `production` environment | Founder | Store builds | A production build succeeds | open |
| H-102 | Recheck Pillow, `node-forge` and `parse5` advisories and take fixes once two weeks old | Founder | Clean audit | `pip-audit` passes; no high `pnpm audit` findings | open |
| H-111 | Revoke the GitHub token pasted in chat for Sprint 29 (and every earlier one still open, see H-103) | Founder | Repository safety | Token deleted in GitHub settings | open |
| H-112 | Counsel (with H-104): confirm the send window, stop words, confirmation, caps and consent wording of ADR-0046, then set `MARKETING_LEGAL_REFERENCE` | Founder + counsel | Setting `MARKETING_SENDS_ENABLED` | Written opinion on file | open |
| H-113 | Approve the WhatsApp templates `rekebo_shop_offer` (marketing) and `rekebo_offers_stopped` (with H-106); confirm replies to the SMS sender reach `sms-inbound` free of charge | Founder | Offers by WhatsApp or SMS | Templates approved; a test STOP arrives | open |
| H-114 | Translate the Sprint 29 strings, the consent wording and the two templates into Kinyarwanda; check the French | Founder + copywriter | rw users | No `[rw-todo]` under `social`; `rw` wording added | open |
| H-115 | Walk follow, post, feed, consent and stop on a real Android phone, then decide when to set `SOCIAL_ENABLED` | Founder | Release confidence | Steps pass; flag decided | open |
| H-116 | Check the Ubudozi name and sewn-crack mark for existing trademarks, and commission a final logo | Founder | Public brand claims | Search recorded; logo delivered | open |
| H-117 | Test the design on real low-end Android phones with shop owners and customers in Kigali | Founder | S36 exit | Findings written down and fixed or scheduled | open |
| H-118 | Revoke the GitHub token pasted in chat for Sprint 30 (and every earlier one still open, see H-103 and H-111) | Founder | Repository safety | Token deleted in GitHub settings | open |
| H-119 | Translate the Sprint 30 strings and category names into Kinyarwanda; check the French | Founder + copywriter | rw users | No `[rw-todo]` under `arrivals` | open |
| H-120 | Walk publish, drop, notify, save, price drop and suggestion on a real Android phone, with photos | Founder | Setting `SOCIAL_ENABLED` | Steps pass; push received | open |
| H-121 | Curate release years on published device model profiles | Founder + curator | Upgrade suggestions | Pilot models have a year | open |
