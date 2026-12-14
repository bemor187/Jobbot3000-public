# Agile Workflow for Jobbot3000

Simple, lightweight agile process that fits the dual-team structure and keeps both teams independent.

## Core Practices
- **Issues as the single source of work.** Every task lives as a GitHub Issue with clear acceptance criteria, labels (team-a, team-b, shared), and a link back to TEAMS.md / MILESTONES.md.
- **Short iterations.** 1-week or 2-week cycles. At the start of a cycle each team pulls the next ready issues that do not depend on the other team.
- **Shared contract first.** The [Shared] contract issue is the highest priority so both teams can proceed in parallel without blocking.
- **Definition of Done.** Code merged, documents or schema updated if needed, acceptance criteria met, and (for user-facing work) reviewable on the Pi "web" via Tailscale.
- **Labels for tracking.** team-a, team-b, shared, foundation, ai, frontend, operations, billing, contract.

## Suggested Board Structure (GitHub Projects)
Use a GitHub Project (board view) with columns:
- Backlog
- Ready (unblocked, assigned to a team)
- In Progress
- Review (on Pi via Tailscale or PR open)
- Done

Filter or group by team label so each team sees only their work, while a shared view shows overall progress.

## Milestones as Epics
The existing milestones in MILESTONES.md act as epics. Group issues under them. Close a milestone only when its acceptance criteria are met and both teams have integrated against the shared contract.

## Cadence
- **Weekly sync (async is fine):** each team posts a short status on the shared contract issue or in a status issue — what shipped, what is blocked, what is next.
- **Demo / review:** any user-facing change is deployed to the Pi "web" + Tailscale for review before it is considered done.
- **Retrospective:** after each milestone, note what slowed the independent tracks and adjust the shared contract if needed.

## How agents / teams start
1. Confirm the shared contract issue is open and claimed.
2. Team A picks the foundation + generation issues.
3. Team B picks the web interface issue (can start with mock data).
4. Both use the Resume Matcher fork and the legacy extract as reference.
5. Update issues as work progresses; open PRs against main.

## Tools already available
- Private repo with full planning docs.
- Issues (once the confirmation forms are approved).
- Labels for team ownership.
- Pi + Tailscale as the shared review environment.
- Resume Matcher fork for the generation core.

This keeps the process light while giving both teams a clear, independent path and a single place (the repo) to see progress.