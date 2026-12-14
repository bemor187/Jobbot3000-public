# Privacy Policy: DRAFT

> **STAND-IN TEMPLATE: DRAFT, NOT YET REVIEWED BY A LAWYER. Not legal advice and not in force.** It describes what the code stores and does as of December 2026 (issues #160 and #174), for a hosted server with accounts (`JOBBOT_ACCOUNTS=1`). Check it again whenever storage or settings change, and have a lawyer review it for your users' locations (for example GDPR, CCPA). Fill in every `[bracketed]` item.

Last updated: [date]

[Operator legal name] ("we") runs Jobbot3000. This policy explains what we collect, why, where it goes and how to remove it. Contact: [contact email]. The Service is offered only to people in the United States who are 18 or older.

## What we collect

| What | Why | How it is kept |
| --- | --- | --- |
| Your agreement to the terms and this policy: when, and which version of each | To show what you agreed to | Stored with your account; the time you agreed to renewal terms is stored with your Stripe subscription |
| Account email and password | To sign you in | Email encrypted, with a keyed hash to look it up; password stored only as a salted scrypt hash |
| Your profile: name, contact details, city, work history, skills, education, pay targets, work preferences, and answers to common application questions | To write resumes and letters and judge job fit | Encrypted in our database |
| Resume files you upload | To fill in your profile | Read once to extract text; the file itself is not kept. You confirm each line before anything is saved |
| Job postings you paste, and the packets written for them | To give you your documents and history | Packets encrypted; the list of matches keeps the job title, company and fit result |
| Applications (on "We apply") and the confirmation we saw | To record what was sent for you | Encrypted record and a confirmation file, emailed to you |
| Payments | To run your plan | Card details go to **Stripe** and never reach us. We keep the plan, month, amount and Stripe's reference |
| Usage counts | To apply plan limits | Number of packets per day |
| Your connection's IP address | To limit sign-ups and failed sign-ins | Only as a keyed hash, per day |
| A session cookie | To keep you signed in | One HttpOnly, Secure cookie, valid [30] days or until you sign out |

**Sensitive answers are optional.** Citizenship, work-authorization, veteran and EEO (demographic) answers are used only if you tick the optional consent on the profile screen. Then they are used only to fill in application questions, are **never sold**, and are shared only with an employer as part of an application to that employer. Without the consent they are left out of every document, and our fact check refuses a draft that states them.

The browser also keeps your profile id, plan and whether you closed the welcome guide in its local storage. We use no advertising or analytics cookies and no tracking pixels.

## How your documents are written

Drafts are written by a language model that runs on our own machine, next to the database. Your profile, uploads and the postings you paste are **not sent to any outside AI company**. We do not use your data to train models. If this ever changes (for example a hosted model provider), we will name the provider here, say what it receives, and tell you before it applies to your data.

## Who else gets your data

- **Stripe**, to take payments ([link to Stripe's privacy policy]).
- **[Email provider]**, to deliver confirmation emails.
- **[Hosting provider, if any]**, which runs our server and stores the encrypted database and backups. While the Service runs on our own hardware, no hosting company holds your data.
- People on our team who prepare and submit "We apply" applications see the profile and packets needed for that work.
- Employers receive what you, or on "We apply" our team, submit to them.

We do not sell or rent your personal information, and we do not share it for advertising.

## How long we keep it

- Your profile, packets and records: until you delete them or your account.
- Session records: until they expire or you sign out.
- Hashed connection records: [a few days].
- Backups: daily, the newest [14] kept, so deleted data leaves backups within [14] days. Backups are encrypted the same way and the key is stored separately.
- Payment records: as long as tax and accounting law requires, [period].

> **Owner decision needed:** today the app deletes its own payment records with the account, while Stripe keeps its copy. If you must keep invoices longer for tax, the deletion code has to change to keep a minimal payment record, and this section must say so.

## Your choices and rights

- **Download** everything stored for your profile with "Download my data" on the Plan screen.
- **Change** your profile at any time.
- **Delete** your profile, or your whole account with "Delete my account and all my data". This removes your account, sessions, profile, packets, applications, confirmation files, usage and payment records from the live database, and cancels any subscription.
- Depending on where you live you may have further rights (access, correction, objection, complaint to a regulator). Contact [contact email].

## Security

Data is encrypted in the database with a key kept apart from it, passwords are hashed, access to each profile is limited to its account, and the service runs behind HTTPS. No system is perfectly secure; we will tell affected users about a breach as the law requires.

## Children

The Service is only for people 18 or older. If we learn an account belongs to someone younger, we delete it.

## Changes

We will post changes here and, for material ones, email you before they take effect.
