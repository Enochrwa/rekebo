# Sprint 24: voice and companion spike

## Delivered
- Sauti pilot (ADR-0044): consent, quota, parser (rw, en, fr), provider port, metrics, web and
  mobile recording, staff view on both.
- `backend/scripts/evaluate_asr.py`: word error rate and field accuracy on your own clips.
- Companion probe screen on mobile (ADR-0045).
- [Stage 8 plan](stage-8-plan.md) with live data gates, and a [regional review](regional-readiness.md).
- Upgrade slot: patch releases at least 14 days old. React and React Native were left alone.
- Android bundle: zod now ships English messages only (4,855 KB back to about 4,620 KB).
- Mobile tests end with `forceExit`; the suite already hung on `main`. The leak is not fixed.

## Sprint 23 gaps closed
- Agent earnings and payouts are in the data export; unpaid payouts block account deletion.

## Not done
- No real speech provider, browser recording or Android device test. Voice is off by default.
- Kinyarwanda strings are `[rw-todo]`; the parser's words need a native speaker.
- Audit findings remain (H-102).
