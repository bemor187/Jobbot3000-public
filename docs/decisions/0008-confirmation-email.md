# 0008 — Confirmation email

Date: 2026-12-12
Status: proposed

## Context

Decision 0005 writes `data/outbox/{id}.md` when a person records a confirmation. Nothing sends it. Issue #3 asks that the user receive that file as an email. The mailbox credential lives on the host and must not be committed.

## Decision

1. `engine/jobbot/mailer.py` sends with the Python standard library (`smtplib`, `email`, `ssl`). No new dependency.
2. Settings come only from environment variables. `JOBBOT_SMTP_HOST` and `JOBBOT_SMTP_FROM` turn sending on. `JOBBOT_SMTP_PORT` defaults to 587. `JOBBOT_SMTP_USER` and `JOBBOT_SMTP_PASSWORD` are used for login when set. `JOBBOT_SMTP_SECURITY` is `starttls` by default, `ssl`, or `none`. `none` is allowed only for localhost.
3. With sending off, confirm behaves as before. The file is written and the row is not changed further.
4. The recipient is the profile's `identity.email`. A missing, placeholder, or malformed address is not sent. The engine does not guess one.
5. Subject is the file's `Subject:` line. Body is the rest of the file as UTF-8 plain text. No attachments yet.
6. The send happens after the file is written and the row is `applied`. A failure does not undo either. The outcome goes in `email_sent_at` or `email_error` and in `email_status` on the response.
7. `POST /api/v1/applications/{id}/send-email` lets the operator retry. It needs the operator token when one is set. It refuses a row that is not `applied`, has no outbox file, or was already sent.
8. Health reports `email` as true or false. Host, user, and password are never returned. Error text has them masked.
9. `store.connect()` adds the two new columns to an existing database when they are missing.

## Consequences

The owner must put a mailbox credential on the host before any email goes out. Until then every confirmation is a file, as before. A send blocks the confirm call for up to 30 seconds when the server is slow. A profile with a placeholder email gets no message, and the reason is on the row.
