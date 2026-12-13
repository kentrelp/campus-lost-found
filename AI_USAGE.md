# AI assisted development

ChatGPT generated the initial Python application, HTML/CSS, SQLAlchemy models, tests, Docker/Compose configuration, CI workflow, and documentation. The user selected Campus Lost and Found after rejecting the golf, budget, and scheduling directions. No GitHub Copilot use or unaided student implementation is claimed.

## Reused foundations

Generic account, CSRF, database setup, and container patterns were adapted from the earlier AI-assisted local budget prototype. Lost/found reports, public search, privacy boundaries, and owner-only returned/reopened status are the new core. This is not a rename of the financial or golf application.

## Verification and responsibility

The tests run actual Flask routes against isolated SQLite databases. They check password hashing, account access, public browsing, literal search and combined filters, email privacy, owner-only status updates, reopening, invalid input, HTML escaping, CSRF, and persistence across app instances. CI must independently build and start the Docker container. PostgreSQL and cloud behavior need separate verification.

The student should read and explain the code before submitting or demonstrating it. Generated tests are not proof of independent authorship. No earlier development dates, study hours, instructor approval, or successful deployment are implied. No credentials or real reports are included.
# Sprint 2 assistance

ChatGPT prepared the GitHub Actions deployment job, staged release shell script, mocked rollback tests and CI/CD documentation. Local tests do not establish a successful automated cloud deployment; retain actual Actions and revision evidence separately. Generated code is identified in the script and test module.

# Sprint 3 assistance

ChatGPT generated category-filter wiring, shared report validation, the owner-only edit route and form changes, and regression tests. Review focuses on ownership enforcement, CSRF, consistent validation, and keeping returned status unchanged during edits. Live deployment and student review must be recorded separately from local test results.

