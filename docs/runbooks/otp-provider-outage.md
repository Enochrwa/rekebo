# Sign-in codes not arriving / message failures / cost spike

Symptoms: `MessagesFailing`, `OtpSpendAboveBudget`, support reports "no code".

1. Check the provider status page and the dashboard panels *Messages sent vs failed* and *Sign-in codes requested*.
2. **Provider down** → switch the channel: set `OTP_CHANNEL=sms` (or `whatsapp`), `docker compose ... up -d api`. Send a code to a test phone. Everything else (quotes, updates) goes through the outbox and is retried; nothing is lost.
3. **Cost spike / pumping** (codes requested far above normal, many numbers from one range or one IP block): lower `OTP_IP_LIMIT` and `OTP_DAILY_BUDGET_PER_CHANNEL`, redeploy, and block the offending ranges at Caddy. The daily budget stops the bleeding by itself: after it is spent, new requests answer `otp.budget_exhausted` until midnight (Africa/Kigali) — tell support so they can walk people through it.
4. **WhatsApp template problems**: [whatsapp-template-rejected.md](whatsapp-template-rejected.md).
5. When resolved, switch back, note the cost impact in the post-mortem.
