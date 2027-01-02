# Sprint 31 report: community

Branch: `feat/S31-community`, on `main` after Sprint 35.

## Sprint 30 check

Endpoints, workers, push routes and notices were connected and its tests passed. No break found.

## Delivered

| Story | What |
|---|---|
| S31-01 | Before-and-after stories with customer consent, metadata-free public copies, withdrawal |
| S31-02 | Public questions and answers on posts, arrivals and stories; report, block, staff queue, overdue flag |
| S31-03 | Saves, helpful marks, 1080x1920 WhatsApp status card, share links |
| S31-04 | Shop and Posts tabs on the no-JavaScript shop page, with view counts |

Beyond the plan:

- A shop overview: unanswered questions, consents waiting, published stories, views and helpful
  marks (`GET /v1/businesses/{id}/community-summary`), on web and mobile.
- Stories filtered by kind of repair (`GET /v1/public/story-categories`, `?category_id=`).
- A draggable before-and-after comparison on a story, web and mobile.
- Each shop's own hills and stitched path on the share picture.
- Ubudozi kept and extended (the mending path and patches). The Imigongo layer was removed.
- A fix for the Sprint 35 `.rk-steps` name clash that broke the home page steps.

## Not done or not checked

- Story share cards and the whole mobile app have not been looked at on a device.
- Staff moderation is web only.
- The drag gesture has not been tried on a physical phone.
- Kinyarwanda strings are mostly `[rw-todo]`; the consent text falls back to English.
- Browser end-to-end journeys and the Android bundle budget were not run.
- The remaining work of Sprint 35 and Sprint 36 design integration is not part of this sprint.
