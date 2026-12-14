# Manual apply

Premium applications are submitted by a person. Jobbot3000 prepares the packet and records what was sent. It does not open Indeed, LinkedIn, or any other apply form.

## Before the month starts

1. The profile is saved in the app (encrypted SQLite on this machine).
2. The tier is `premium`. When `JOBBOT_OPERATOR_TOKEN` is set, a user cannot pick a paid tier themselves. The person sends their access code from the Setup screen with the payment; that code is the profile ID. After payment is confirmed, the operator sets it with `PATCH /api/v1/profiles/{id}/tier`, body `{"tier": "premium"}` and header `x-jobbot-token`.
3. Capacity defaults to 20 packets in status `package_ready` or `applied` per calendar month. Raise `JOBBOT_PREMIUM_MONTHLY_CAPACITY` only when a person can actually do the work. A packet takes about 5 to 15 minutes once the materials exist.

## Finding jobs

Look for postings yourself, on job boards or company sites, and keep the title, company, location, link and description. On the operator page, paste them into **Jobs** as CSV (a header row with `title` and `description`, plus any of `company`, `location`, `url`, `pay_text`) or as a JSON list, or pick the file, then press **Add the jobs**. The same posting is only stored once, and rows without a title or description are listed and skipped.

Press **Show matches for premium profiles**. Each premium profile gets its best loaded postings by match score, leaving out hard stops and jobs already queued for it. Showing matches records nothing, so it doesn't count as a job found for the refund check. **Queue this job** queues it for that person, which does count, then carry on below from step 6.

## For each job

1. Paste the job into the Job screen. Read the decision.
2. `skipped` means do not queue it. The usual reasons are out of area, excluded title, relocation, an active clearance requirement, or pay under the floor.
3. `manual_review` means a person decides. Queue it only if the gaps in the notes are acceptable.
4. `to_apply` means the score cleared 7 and no hard stop fired. It still means "prepare," not "submit."
5. Choose **Queue for a person to submit**. The row is `package_ready`.
6. Read the resume, the letter, and the notes. Do not send a packet that claims something the notes mark as a gap.
7. Sign in on the employer site yourself. Jobbot does not store those passwords.
8. Submit the application by hand. Upload the PDF or paste the letter.
9. When the site shows a confirmation, copy what you saw into **Confirmation you saw** and press **Record confirmation**.
10. The row becomes `applied`. The exact Markdown is always written to `data/outbox/{id}.md`. When the `JOBBOT_SMTP_*` variables are set on the host, that file is emailed to the address on the profile. The response shows `email_status`. If it says not sent, read the reason. Fix the profile email or the mailbox setting, then retry with `POST /api/v1/applications/{id}/send-email`. The row stays `applied` either way.

Do not mark `applied` because you intend to submit later. The legacy rule stands: log it only after a confirmation is on screen.

## Seeing the whole queue

`GET /api/v1/operator/queue` lists every row waiting in `package_ready` across all premium profiles, oldest first, with the person's name, the job, and the match status. It also shows this month's capacity and how much is used. Work from the top. Open a packet with its `document_id` on the document routes. When `JOBBOT_OPERATOR_TOKEN` is set, send it as the `x-jobbot-token` header.

## Refunds

Open Plan and check the month for one person. At month end, `GET /api/v1/operator/refunds/{YYYY-MM}` lists every premium profile with its refund status, the ones due first. When `JOBBOT_OPERATOR_TOKEN` is set, send it as the `x-jobbot-token` header.

A refund is due only when both counts are zero: qualifying jobs (`to_apply` or `manual_review`) and rows in `applied`. The app does not send money. If a refund is due, send it from the payment account you used and record that with the billing endpoint once a provider exists. Until then, write the date and amount in the operator note after you send it. Payments taken by hand can be noted in **Payments** on the operator page, so the month shows as paid.

Finding jobs and submitting none is not a refund.

## What this process refuses

- Browser automation on Indeed or LinkedIn.
- Invented employers, dates, degrees, licenses, or metrics.
- A start year on independent AI work while `omit_dates` is true.
- Storing SSNs, birthdates, or employer-site passwords.
