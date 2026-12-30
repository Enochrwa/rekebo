# ADR-0044: Sauti voice requests (pilot)

Status: proposed (Sprint 24)

## Decision
- A recording fills the request form. The customer checks it and sends it; voice never submits.
- Signed-in users only, with its own consent (`voice_processing`), off by default (`SAUTI_ENABLED`).
- Rekebo stores no audio and no transcript: only language, provider, outcome, latency, which fields
  were found and which the customer changed. Rows go after 180 days, on erasure, and are exported.
- The speech provider sits behind a port (`app.core.speech`). `http` speaks the OpenAI-style
  transcription shape over TLS; `sandbox` is for local and test only.
- Fields come from a deterministic word list, not a language model: testable, and it cannot invent.
- Limits per person and per day cap abuse and the provider bill.

## Proposed pilot bar (H-99)
At least 100 recordings; device understood in 80%; 70% of sent requests unchanged; 95th percentile
under 8 s.

## Consequences
- A hosted provider receives people's voices, possibly outside Rwanda. Do not enable before H-100.
- A provider may keep what it receives: the contract must forbid it. Our code cannot.
- No quality claim is made: nothing has been tested against a real provider.
- WhatsApp voice notes are not included.
