# WhatsApp template rejected or paused

1. In Meta Business Manager read the rejection reason (wrong category, variables without samples, promotional wording in a utility template).
2. Messages that cannot go out on WhatsApp fall back to SMS through the channel registry, so people still hear from us; size the impact from `notification_log` (status and channel columns) for the affected `template_key`.
3. Fix the wording in `app/integrations/templates` (templates live with the WhatsApp integration, see `app/integrations/whatsapp/README.md`; Kinyarwanda and French need native review), resubmit, and keep the old approved version live until the new one is approved.
4. Never route around the template system with free text outside the 24-hour window. `WHATSAPP_RELAY_MESSAGE_TEXT` stays `false` unless the shop consented to relayed text.
