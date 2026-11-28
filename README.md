# Daily Brief public news feed

Static read-only editions for the Daily Brief Android app. Published data contains only date, introduction, coverage, categories, article summaries, takeaways and publisher links. No app signing keys, user account metadata, access tokens, or mobile credentials belong here.

The source site remains private. GitHub Actions retrieves its existing GET-only edition endpoints using a repository secret named `SITES_READ_ACCESS`, then publishes sanitized files from `public/` to GitHub Pages. The credential never appears in the feed or APK. The workflow runs about every 15 minutes and can be run manually; GitHub can delay scheduled Actions. It copies existing editions, not generate news. The daily briefing source still needs to produce and save its daily edition.

Endpoints:

- `/feed/index.json` — newest-first archive list.
- `/feed/editions/YYYY-MM-DD.json` — one dated edition.
- `/feed/status.json` — latest date and last changed publication time.

If the latest source edition cannot be fetched or validated, the workflow fails and preserves the last published feed. An older edition may fall back to its already validated cached copy. The Android app independently validates payloads, caches editions offline, and only announces a briefing as today's news if its edition date matches today in India.

Pages is public: readers of the app do not need a GitHub or ChatGPT login. Updates require this repository's write access; no write credential is bundled into the Android client. The original publisher articles remain on their source websites.

If SITES_READ_ACCESS has not been approved/configured, the workflow publishes the existing approved snapshot without contacting the private source. Automatic source copying remains disabled until that separate secret configuration is authorized.

## Charon audio

`feed/audio/charon/{sha256(exact text)}.mp3` contains reusable Indian English Charon clips. `latest.json` identifies the edition with available clips. The generator covers all daily headlines and each saved card's metadata/title, summary and takeaway; it generates only missing text. `usage.json` conservatively reserves characters before requests and stops this publisher above 850,000 characters per UTC month. This does not include other Google usage or guarantee a billing-account-wide spending cap.

Automatic generation is enabled through GCP_VOICE_PROVIDER after the user approved the restricted keyless Google grant on 28 November 2026. GitHub run 46118505810 verified real synthesis using that identity. The workflow restricts identity to this repository's main publishing workflow. No permanent API key is used. Generation/authentication failures do not block news publication. Current 27 November audio is already available.

Run publisher regression checks with `python3 -m unittest discover -s scripts -p test_generate_charon.py`.
