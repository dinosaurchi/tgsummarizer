## Rules

- Fail fast, do not hide errors, do not walk around to skip or bypass any steps or tests.
- If being asked to commit changes, commit with `git commit -m "<message>"`.
  - Commit with the current Author (check previous commits to see the author).
  - To specify that the commit is from AI, add `[AI]` prefix to the commit message.
- All data is stored in the `data/` directory. DO NOT commit any data to the repository.
- All temporary-ephemeral files are stored in the `.ai/tmp/` directory.
- For Opencode agent, do not try to parallelize the work, just do one task at a time sequentially.
- Before finishing works, make sure the command `make ci` passes.
- Telegram bots do not receive updates from messages sent by other bots. To test the bot end-to-end without a real user, inject a synthetic update directly by constructing the raw update dict and calling `router.handle_update()` — see `tests/e2e/test_live_recent_summary.py` for the established pattern. Do not create a second bot token as a "test user"; it will not work.
- To redeploy after code changes: always run `docker compose build bot && docker compose up -d bot`. A plain `docker compose restart` reuses the old image and silently ignores code changes.