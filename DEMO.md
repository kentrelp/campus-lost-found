# Three minute MVP walkthrough

1. Start with `docker compose up --build` after configuring .env, or use the Python setup in README.
2. Open localhost:8080. Show public browsing and the empty state.
3. Create a sample account. Use a made-up email and a new test password, not real credentials.
4. Post a Found report: Blue water bottle, Other, Library, a valid past/today date, and a short description.
5. Search for library, then switch between Lost and Found filters. Explain that filters combine.
6. Mark the owned report returned. Show that it disappears from the default Open filter and appears under Returned.
7. Reopen it from My reports. Sign out and show that public visitors have no status-change button.
8. Explain the Item model, user_id ownership check, search conditions, password hashes, and CSRF token.
9. Show PR #1 and its passing test/container check. Explain exactly where ChatGPT assisted, using AI_USAGE.md.

This is a proposed walkthrough, not a claim that the student has demonstrated it. Do not claim that Google Cloud or Atlassian work is completed while those requirements remain blocked.
