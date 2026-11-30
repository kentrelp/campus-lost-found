# Campus Lost and Found MVP

## Selected scope

On November 29, 2026, the user accepted Campus Lost and Found as a simple replacement project. Core features: post lost/found items, browse/search reports, and mark owned reports returned. Account registration/login supports ownership. The full Resource 1 document has not been supplied; this scope follows the assignment steps available in the chat. Instructor approval is not claimed.

## Design decisions

- One Flask service renders HTML and handles forms; no JavaScript build step is required.
- Public browsing requires no account. Posting and status changes require sign-in.
- Accounts are separate from item reports, and account emails are never rendered on reports.
- The report owner alone can mark it returned or reopen it; returned reports are excluded by default.
- Title, description, location, type, and status filters support finding an item. Results are capped at the newest 100 matches.
- SQLAlchemy supports SQLite locally and PostgreSQL for cloud deployment. Docker Compose uses a named SQLite volume.
- No image uploads, chat, bank integration, automated claims, or school-account integration are in this MVP.
- The app does not handle handover itself: people use their campus's existing lost-property process.

## Current verification

All 12 local tests passed. GitHub Actions run 46352389738 passed tests, Docker image build, and running-container health verification. PR #1 contains the feature branch history. Google Cloud console access failed before deployment; no Google Cloud deployment was executed. Atlassian browser access confirmed Page unavailable. The cloud URL and project tool links remain incomplete.

## Project tools

The connected Atlassian site returned 404 Site temporarily unavailable. No Jira or Confluence records, public links, completed tasks, or time entries are claimed. BACKLOG.csv is a planning/import artifact. It is not evidence of an existing Jira project. Add actual work durations when supplied; do not invent them.
