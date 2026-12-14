# Confirmation email from Gmail

The confirmation email goes out from the owner's Gmail address, set in `JOBBOT_SMTP_FROM` (chosen 2026-12-13; the address is kept out of the repository). It goes to the email address on the person's profile.

## What the owner does once

1. Turn on 2-Step Verification on the Google account. Google offers app passwords only on accounts that have it.
2. Create an app password at myaccount.google.com/apppasswords. It is a 16-character code. Keep it out of chat, issues and the repository.

Google's help page: https://support.google.com/accounts/answer/185833

## On the machine that runs Jobbot3000

1. Copy `ops/jobbot-email.env.example` to a file outside the repository, such as `/etc/jobbot/email.env`, and make it readable by the service user only (`chmod 600`).
2. Put the app password after `JOBBOT_SMTP_PASSWORD=` in that copy.
3. Load the file with `EnvironmentFile=/etc/jobbot/email.env` in the service unit, or export the variables in the shell that runs `python -m jobbot serve`.
4. Check the settings: `python -m jobbot mail-check`. It prints the server, sender and login, never the password.
5. Send one test message: `python -m jobbot mail-check --to you@gmail.com`. It reports `sent to ...` or the reason it was not sent.

Issue #3 closes after one real confirmation arrives.
