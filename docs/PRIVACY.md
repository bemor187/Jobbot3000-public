# Privacy draft

This is a plain-language draft for the operator. It is not a lawyer's review.

Jobbot3000 keeps profiles, resumes, and generated packets on the machine that runs it. The app does not send them to a paid model API. The local model, when used, is Ollama at `127.0.0.1:11434` or an OpenAI-style local server such as llama.cpp at `127.0.0.1:8080`, unless an operator points it at another machine they control with `JOBBOT_ALLOW_REMOTE_OLLAMA=1`. Known paid hosts are refused.

Profile JSON and packets are encrypted in SQLite with a key that stays in `data/.key` or `JOBBOT_DATA_KEY`. "Download my data" in the app saves everything stored for the profile, decrypted, as one JSON file: the profile, packets, matches, applications, daily counts and refund notes. Deleting a profile in the app deletes its rows and the confirmation files it wrote to `data/outbox/`. That does not shred old backups of the disk.

Do not put an SSN, a birthdate, or an employer-site password in the profile. The manual process says the operator signs in themselves.

The sample profile in the repo is a fictional person, Jordan Rivera. Street, ZIP, phone, and email are placeholders. Real profiles and personal files are never committed; see `docs/KEEP_PRIVATE.md`.

## Sensitive answers

Citizenship, work-authorization, veteran and EEO answers are optional. They are used only when the person ticks the consent box on the profile screen, only to fill in application questions, and never sold. Without that consent they are left out of every resume, letter and notes file, and the honesty check refuses a draft that states them (issue #172). Nothing sends text messages; the old `sms_consent` field is unused.
