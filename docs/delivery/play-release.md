# Releasing the Android app to Google Play (internal track)

One-time setup (an owner does this):
1. Create the app in Play Console with package `com.rekebo.app`; fill the data-safety and content forms (declare the microphone: audio is processed for spoken requests and not stored by Rekebo).
2. Create a service account with release permission in Play Console, download its JSON key and upload it to EAS (`eas credentials`, Android, Google Service Account Key). Never commit the key.
3. Add the repository secret `EXPO_TOKEN`.
4. Take the SHA-256 fingerprint of the Play app-signing key and set `ANDROID_APP_SHA256_CERT_FINGERPRINTS` on the web host so `/.well-known/assetlinks.json` verifies the links.
5. Set `MOBILE_STORE_URL` (API) and `NEXT_PUBLIC_PLAY_STORE_URL` (web) to the listing URL; optionally `LATEST_MOBILE_VERSION` to nudge people to update.

Each release:
1. `pnpm --filter mobile store:check` (listing complete in en, rw, fr) and `pnpm --filter mobile bundle:budget`.
2. Tag `mobile-vX.Y.Z` (runs the `mobile-build` workflow) or run it by hand with profile `production`.
3. Run `mobile-submit` (empty build id = latest production build). It goes to the **internal testing** track only.
4. Add testers by email list in Play Console, install from the opt-in link, then run the Maestro flows in `mobile/.maestro/`.
5. Promote to closed/open testing only after the pilot checklist in the sprint report is green.

Listing text: `mobile/store/{en-US,rw-RW,fr-FR}/` (title ≤ 30, short ≤ 80, full ≤ 4000 characters). Screenshots are added in Play Console from a real device. The Kinyarwanda text is a placeholder until a native copywriter replaces it.
