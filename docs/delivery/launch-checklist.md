# Launch checklist (S11-07)

The gate from [security-and-privacy.md](../architecture/security-and-privacy.md) §5 plus the operational readiness items. **Code** = in this repository and tested. **Person** = in [human-tasks.md](human-tasks.md). Do not launch with any row open.

## Security and privacy gate
| Item | Code | Person | State |
|---|---|---|---|
| Independent penetration test, no open critical/high | Prep done: [pen-test-report.md](pen-test-report.md) | H-16 | **open** |
| Tenant-isolation tests green on every table | `tests/rls`, generated; schema guard | | done (CI) |
| Dependency and secret scanning clean | `pip-audit` clean; JS: 4 moderate in tooling (accepted); `secrets-scan` workflow | | done, re-run at release |
| Staff second step enforced | Enforced outside local/test; startup refuses it off | H-30 enrol everyone | code done; **open** (people) |
| Backup restore drill within 30 days | Scripts + `ops-drill` workflow; local drill logged | H-22 real drill, H-28 first CI run | **open** |
| Migration rehearsal on a production-shaped copy | `infra/scripts/migration-rehearsal.sh` rehearsed 0012→0013 and back | Repeat on the real copy before cut-over | **open** |
| NCSA registration confirmed | | H-10 | **open** |
| Messaging-vendor authorisation or legal opinion | | H-12 | **open** |
| Privacy notice and terms published and approved (rw/en/fr) | Draft pages at `/legal/privacy`, `/legal/terms` | H-11, H-40 | **open** |
| Data-subject rights work end to end | Export, delete (14-day grace), consent withdrawal; erasure covers second-step data | Spot check on production | code done |
| Breach plan rehearsed | [breach-response.md](../runbooks/breach-response.md), [templates](ncsa-breach-notification-template.md) | H-33 | **open** |

## Operations
| Item | Code | Person | State |
|---|---|---|---|
| Production hosts in Rwanda, private network, hardened | Compose, Caddy, onboarding runbook | H-20, H-23, H-24 | **open** |
| Metrics, alerts, dashboard, error reporting with scrubbing | Done and tested (`/metrics`, rules, dashboard, GlitchTip scrubber) | H-25 stand up + paging relay | code done; **open** |
| On-call rota and paging test | Runbooks written | H-31 | **open** |
| Deploy and rollback rehearsed on staging | Manual commands in [deploy.md](../runbooks/deploy.md), [rollback.md](../runbooks/rollback.md) | H-26 workflow; rehearse once | **open** |
| Support ready | [support-playbook.md](support-playbook.md) | H-32 | **open** |
| Status of messaging templates and sender ID | | H-13, H-14 | **open** |

## Quality
| Item | Code | Person | State |
|---|---|---|---|
| Public shop pages ship no client JS; shared JS and CSS under budget | `pnpm budget` in web CI (167.7 KB gz shared JS, 6.1 KB CSS) | | done |
| LCP ≤ 2.5 s, page ≤ 150 KB, a11y ≥ 95 on a throttled mobile profile | `lighthouserc.json`, `web-perf` workflow | H-27 run against staging | **open** |
| Automated accessibility rules on new screens | `axe-core` tests (second step, legal pages) | H-41 screen-reader pass on a phone | partly open |
| Low-end Android startup and memory | Mobile bundle budget in CI; deferrals from Sprint 10 | H-41 on a real 2 GB phone | **open** |
| Kinyarwanda complete | | H-40 | **open** |

## Go / no-go
All rows done, H-34 meeting held, rollback owner named, support staffed for the first two weeks, launch announcement agreed.
