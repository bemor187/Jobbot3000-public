# Jobbot3000

Privacy-first resumes and cover letters from a profile that stays on our machine, plus a manual "we apply for you" queue that never clicks Indeed or LinkedIn for the user.

## 2026-12-12 — The review page comes back after a crash

**What's new:** The page on the Pi is a systemd service. Killing the process brought it back, and health still answered.

**How we got here:** The first copy was `nohup`, which dies on reboot. The unit `jobbot-review.service` is enabled and uses `Restart=always`. nginx was left alone. A watchdog on the owner's network was later set to restart it too; its setup is kept outside the repository.

**Interesting facts:** After `kill -9` of pid 6749, the new pid was 6769 and `/api/v1/health` returned contract 1.0.0. The first unit file lost a trailing letter during install and failed with status 217. The corrected file is active.

**Hook:** The review page gets back up by itself when the process dies.

## 2026-12-12 — Review page is on the Pi

**What's new:** The same phone page is reachable on the tailnet at http://<pi-tailnet-ip>:8765 . The existing site on port 80 was left alone.

**How we got here:** A source tarball went to `~/review/Jobbot3000` on the Pi named web. A venv was built there from `requirements.txt`. The server is a `nohup` process on port 8765. From this PC, health, the HTML page, the favicon, and the sample jobs all answered.

**Interesting facts:** Health reports contract 1.0.0, encrypted SQLite, and Ollama off. The process stops if the Pi reboots. Restart steps are in `ops/REVIEW.md`.

**Hook:** The review page is on our own Pi, and the model host is still the one in the house.

## 2026-12-12 — The first loop works without a paid model

**What's new:** A phone-friendly page can load the sanitized sample profile, score a pasted job, and download a resume and cover letter. The facts have to be on the profile. A banned claim or a wrong year blocks the packet.

**How we got here:** The repo started as planning docs plus the legacy extract. The shared contract went in first so the engine and the page share one schema. Resume Matcher stayed a reference for the anti-fabrication rule instead of being vendored. Generation is a template that selects real bullets. Ollama can rewrite that draft only if the same checker passes. On this machine Ollama was not running, so the tests use the template.

**Interesting facts:** Over 400 automated tests pass, including a browser click-through. The CNC sample scores high enough to prepare a packet. A Miami nurse posting and an active-clearance posting are skipped. The refund is due only when both the qualifying-job count and the submitted count are zero. Premium capacity defaults to 20 packets a month.

**Hook:** Your resume is never sent to an outside AI company (self-hosted copies keep it on your own computer), and the bot is not allowed to invent a degree.
