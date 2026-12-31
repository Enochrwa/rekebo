# Sprint 26: standalone repositories and Docker (follow-up)

S26-01 to S26-04 were already merged. This pass checked S25 and S26 and fixed what CI did not cover.

## Fixed
- Production workers inherited the API's HTTP health check and could never be healthy.
- The web cache `tmpfs` pointed at `/app/.next/cache`; the monorepo image runs from `/app/frontend`,
  with a read-only root. The image now links its cache into `/tmp` in both layouts.
- `compose.prod.yml` mounted no signing keys.
- Nothing published the images that the monorepo's production compose pulls.
- The exported web repository built release images without the legal, map, store or root-domain
  settings.
- Mobile: warranty links used the API address when `EXPO_PUBLIC_WEB_URL` was unset; a production
  build without an API address was accepted and would have called the emulator host.

## Added (part of S27)
- Worker heartbeats and health checks (S27-05), secret files for both keys (S27-05).
- `release` workflow, `deploy.sh` with rollback, `python -m app.preflight`, env templates (S27-04).
- `contract-sync` workflow for the web and mobile repositories (S27-02).

## Not done
- No Docker daemon where this was written: the image and compose changes are checked by the
  `docker` workflow, which runs on the pull request.
- Nothing was deployed: no hosts yet (H-20). `release` and `contract-sync` have never run.
- S27-01 (creating the repositories), S27-03 (publishing packages), S27-06 (alert relay).
