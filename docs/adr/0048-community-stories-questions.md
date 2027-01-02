# ADR-0048: Community features, consent for repair stories, and how Ubudozi grows

Status: accepted (Sprint 31)

## Decisions

1. **A repair story needs the customer's consent.** A shop picks two evidence photos from a finished
   repair. The customer sees exactly those photos and words, and the consent records a hash of them,
   the wording version and a hashed address. Guests without an account cannot consent.
2. **Publishing copies the photos.** The private evidence stays private. Public copies are re-encoded
   (no metadata) and are deleted at once on withdrawal or account erasure. Copies already saved or
   shared by others cannot be recalled, and the consent text says so.
3. **One request per repair.** A refusal or withdrawal is not asked again.
4. **Questions and answers are public and unnamed.** Phone numbers, long numbers and e-mails are
   refused. One shop answer per question. People can hide an asker; shops can stop one asking.
5. **Reports are acknowledged when filed** (within the 24 h target). Staff see those unresolved after
   24 h marked overdue, and the sweep logs a warning. One queue, web only.
6. **View counts** use a 1x1 image, so the public shop page still runs no JavaScript. A daily hash of
   address and browser counts a reader once and is deleted after two days. Public counts below 5 are
   not shown.
7. **Same switch as the feed** (`SOCIAL_ENABLED`). Withdrawing, deleting and unblocking work when off.
8. **Ubudozi stays and grows.** An earlier Imigongo replacement was dropped at the owner's request.
   New elements extend the stitches and hills; see `docs/architecture/design-system.md`.

## Consequences

- Kinyarwanda consent wording is not written yet, so a Kinyarwanda reader is shown the English text
  (never a placeholder). A native writer is needed before launch (H-40).
- Views can be inflated by a determined person changing address or browser. They are a hint only.
