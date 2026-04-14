# Handoff — Telegram Topic / Group Summary Bot (new separate repo)

## Objective

Build a new standalone repo for an internal Telegram bot that:

- continuously ingests group messages into its own database
- listens only for structured bot mentions in groups: `@sumbot summarize ...` and `@sumbot export ...`
- resolves scope from Telegram context:
  - inside a normal topic/thread → operate on that topic
  - in the General / non-thread context → operate on the whole group
- supports time windows like `today`, `2h`, `2 days`
- produces:
  - `summary-<topic>-<timestamp>.md` via OpenCode
  - `export-<topic>-<timestamp>.md` via deterministic DB export only
- replies to the inquiry message with a short text plus the generated `.md` file
- exposes a small debug API for bot/runtime state
- ships with `Makefile` targets including at least `lint`, `build`, `test`, `up`, and `check-credentials`
- deploys via `docker-compose`

This is a **greenfield repo**. Do not add backward-compatibility layers. Fail fast on missing config and invalid runtime prerequisites.

---

## Locked product decisions

### User-visible UX

Only react to explicit mentions in group chats, for example:

```text
@sumbot summarize today
@sumbot summarize 2h
@sumbot summarize 2 days
@sumbot export today
@sumbot export 3h
```

Rules:

1. `summarize` is OpenCode-powered.
2. `export` is deterministic and must not call any LLM.
3. Output language for summaries is **English only** for v1.
4. Timezone is configurable; default to `Asia/Ho_Chi_Minh`.
5. Message retention is indefinite until intentionally pruned later.
6. Message edits update the active record, but old versions must be archived and excluded from normal summary/export queries.
7. The bot replies with:
   - a short confirmation text
   - the generated `.md` file as an attachment
8. `today` means midnight of the current day (in the configured timezone) through the moment the command is received. It does **not** mean end-of-day.
9. The command parser must detect the bot by its **actual username** resolved at startup via `getMe`, not a hardcoded string. The bot username is loaded into config once and injected into the parser.

### Safety / control decisions

1. Do not support freeform natural-language commands for v1.
2. Do not use AI to parse commands.
3. All command parsing must be deterministic.
4. All scope/range resolution must be deterministic.
5. OpenCode must be isolated behind one internal integration boundary.
6. No hidden fallback if OpenCode is missing or broken. `summarize` must fail explicitly.
7. `export` must continue to work even if OpenCode is unavailable.

### OpenCode integration direction

Use the **integration discipline** from the referenced `sme-news-admin` repo, not necessarily the exact same transport:

- keep a single OpenCode integration boundary/module
- validate required OpenCode config at startup
- no optional “disabled mode” fallback
- keep tests deterministic by mocking the integration boundary
- surface explicit errors when OpenCode is unavailable or returns unusable output

For this new repo, the preferred runtime shape is:

- the bot container has `opencode` available locally
- the bot invokes OpenCode through a dedicated wrapper service/module
- OpenCode is instructed to use the local read-only message CLI to retrieve chunked message data

This matches the product requirement that the agent should retrieve data through a simple CLI and later be able to evolve prompting/subagent strategies without changing the bot contract.

---

## Required credentials / prerequisites before implementation starts

### Telegram credentials / prerequisites (required early)

Provide these before implementation to avoid blocking later passes:

1. `TELEGRAM_BOT_TOKEN`
   - BotFather token for the target bot.
2. Bot username
   - example: `sumbot`
   - this can be derived from `getMe`, but it is still useful to know ahead of time.
3. A real target test group where the bot will be added.
4. The bot must be able to read group messages.
   - either disable privacy mode for the bot
   - or make the bot a suitable admin in the test group
5. At least one real forum-topic enabled group for QA if topic-based behavior is required.
6. Optional but strongly recommended for deeper preflight: `TELEGRAM_TEST_CHAT_ID`
   - used by `make check-credentials` to verify the bot can access the intended chat.

### OpenCode prerequisites (needed before OpenCode passes, not necessarily before Pass 1)

1. Working OpenCode installation available inside the container.
2. Model to use for summarization — see pinned list below; no provider credentials required.
3. Default OpenCode agent name.
4. No external provider credentials are needed when using the approved model list.

Suggested envs:

- `OPENCODE_BIN=opencode`
- `OPENCODE_CONFIG_DIR=/app/.opencode`
- `OPENCODE_DEFAULT_MODEL=opencode/big-pickle`
- `OPENCODE_DEFAULT_AGENT=<fill me>`
- `OPENCODE_WORKSPACE_DIR=/app/runtime/opencode-workspace`

**Approved models (no credentials required):**

```
opencode/big-pickle
opencode/gpt-5-nano
opencode/minimax-m2.5-free
opencode/nemotron-3-super-free
```

Default to `opencode/big-pickle`. The model is configurable via `OPENCODE_DEFAULT_MODEL` so it can be swapped without a code change.

Do **not** hardcode the model name in source code. Do **not** add provider credential config for these models — they require none.

---

## `make check-credentials` contract

Implement `make check-credentials` early so credentials can be verified before later passes depend on them.

The command should:

1. verify required Telegram env vars are present
2. call Telegram `getMe`
3. fail if token is invalid
4. print bot identity summary
5. print whether the bot can join groups / can read all group messages if Telegram returns those fields
6. call `getWebhookInfo`
7. fail or warn if a webhook is configured while this app is using long polling
8. if `TELEGRAM_TEST_CHAT_ID` is set, call `getChat` and verify access to that chat
9. exit non-zero on invalid credentials or unreachable Telegram API

Optional later extension:

- add `make check-opencode` for OpenCode preflight

---

## Proposed repo shape

```text
telegram-topic-summary-bot/
  README.md
  .env.example
  .gitignore
  docker-compose.yml
  Dockerfile
  Makefile

  app/
    main.py                     # process entrypoint
    config.py                   # strict config validation
    logging.py
    runtime_state.py            # in-memory status snapshot

    telegram/
      bot_runner.py             # polling loop bootstrap
      update_router.py          # message / edited_message dispatch
      command_parser.py         # deterministic command parser
      scope_resolver.py         # topic vs whole-group resolution
      reply_sender.py           # text + file reply
      credential_check.py       # used by make check-credentials

    db/
      base.py
      session.py
      models.py
      repository.py
      migrations/               # alembic

    ingestion/
      normalizer.py             # Telegram update -> DB model mapping
      ingest_service.py
      edit_archive_service.py

    export/
      transcript_renderer.py    # deterministic markdown export
      file_namer.py
      export_service.py

    summary/
      orchestration.py          # survey -> chunk -> merge
      chunk_planner.py
      artifact_writer.py
      prompts/
        summarize_chunk.md
        merge_chunk_summaries.md
        system_instruction.md

    opencode/
      runner.py                 # single integration boundary
      prompt_builder.py
      result_parser.py
      errors.py
      preflight.py

    cli/
      main.py                   # read-only CLI entrypoint
      messages.py               # count/export/chunks/stats

    api/
      server.py                 # FastAPI or equivalent
      routes_health.py
      routes_state.py
      routes_checks.py

    scripts/
      check_credentials.py

  tests/
    unit/
    integration/
    fixtures/
```

---

## Technical architecture

### Core runtime pieces

1. **Telegram polling worker**
   - long-poll updates
   - ingest normal messages and edited messages
   - parse only explicit bot mentions with supported command syntax
2. **Postgres**
   - durable message store
   - archived edit history
   - summary/export run metadata
3. **Debug API**
   - liveness, readiness, Telegram/OpenCode checks, state snapshot
4. **Read-only CLI**
   - deterministic message retrieval for OpenCode and human debugging
5. **OpenCode wrapper**
   - single boundary around local `opencode` invocation
6. **Artifact generator**
   - writes summary/export markdown files with stable filenames

### Suggested Python stack

- Python 3.12
- `python-telegram-bot`
- `FastAPI` for the internal debug API
- `SQLAlchemy` + `Alembic`
- `psycopg` or `asyncpg` depending on chosen DB layer
- `pydantic-settings` or equivalent strict config
- `pytest`
- `ruff`

**Packaging tool: `uv` with `pyproject.toml`.**
Use `uv` for dependency management and virtual environment handling. Do not use bare `pip` + `requirements.txt`. Lock dependencies with `uv lock`.

Keep the runtime simple. No Celery/Redis for v1.

---

## Data model

### `telegram_messages`

Active latest-version message state.

Fields should include at least:

- `id`
- `chat_id`
- `chat_title`
- `message_id`
- `message_thread_id` nullable
- `thread_title` nullable — populated if Telegram provides it in the update; otherwise left null and the export/slug layer falls back to `thread-{message_thread_id}`
- `from_user_id` nullable
- `from_username` nullable
- `from_display_name`
- `text_content`
- `has_media`
- `media_kind` nullable
- `media_filename` nullable
- `telegram_created_at`
- `telegram_edited_at` nullable
- `is_deleted` default false
- `raw_json`
- unique constraint on `(chat_id, message_id)`

### `telegram_message_versions`

Archived immutable versions of message content before edits.

Fields should include at least:

- `id`
- `chat_id`
- `message_id`
- `version_no`
- `message_thread_id` nullable
- `text_content`
- `raw_json`
- `archived_at`
- `source_event_type` (`created`, `edited`, `deleted`)

### `artifact_runs`

Metadata for both summary and export requests.

Fields should include at least:

- `id`
- `run_type` (`summary`, `export`)
- `status` (`queued`, `running`, `completed`, `failed`)
- `chat_id`
- `message_thread_id` nullable
- `requested_by_user_id`
- `trigger_message_id`
- `reply_message_id` nullable — Telegram message ID of the bot's reply, stored after sending so it can be referenced or updated later
- `range_start`
- `range_end`
- `timezone_name`
- `topic_slug`
- `artifact_path` — absolute path inside the container, e.g. `/app/runtime/artifacts/<filename>`
- `error_message` nullable
- `created_at`
- `updated_at`
- `completed_at` nullable

### `summary_chunks` (recommended)

Track chunk-level summarization results to make failures and debugging clear.

Fields should include at least:

- `id`
- `artifact_run_id`
- `chunk_index`
- `message_count`
- `range_start`
- `range_end`
- `input_path`
- `output_path`
- `status`
- `error_message` nullable

---

## Deterministic command grammar

Supported verbs:

- `summarize`
- `export`

Supported ranges for v1:

- `today`
- `<int>h`
- `<int> hour`
- `<int> hours`
- `<int>d`
- `<int> day`
- `<int> days`
- `<int>m`
- `<int> min`
- `<int> mins`
- `<int> minute`
- `<int> minutes`

Examples:

```text
@sumbot summarize today
@sumbot summarize 2h
@sumbot summarize 2 days
@sumbot export today
@sumbot export 3h
```

Do not support any extra freeform tail text in v1. Reject invalid forms with a short explicit help message.

---

## CLI contract for message retrieval

Implement a read-only CLI that OpenCode can use deterministically.

Suggested binary name: `tgsumctl`

Required commands for v1:

### `tgsumctl messages count`

Returns message count in range.

Example:

```bash
tgsumctl messages count \
  --chat-id -100123 \
  --thread-id 777 \
  --from '2026-04-14T00:00:00+07:00' \
  --to '2026-04-14T10:35:00+07:00' \
  --json
```

### `tgsumctl messages chunks`

Returns a deterministic chunk manifest based on message count and batch size.

Example:

```bash
tgsumctl messages chunks \
  --chat-id -100123 \
  --thread-id 777 \
  --from '2026-04-14T00:00:00+07:00' \
  --to '2026-04-14T10:35:00+07:00' \
  --batch-size 200 \
  --json
```

Return chunk metadata such as:

- `chunk_index`
- `offset`
- `limit`
- `message_count`
- `range_start`
- `range_end`

### `tgsumctl messages export`

Exports messages in deterministic markdown format.

Example:

```bash
tgsumctl messages export \
  --chat-id -100123 \
  --thread-id 777 \
  --from '2026-04-14T00:00:00+07:00' \
  --to '2026-04-14T10:35:00+07:00' \
  --offset 0 \
  --limit 200 \
  --format md \
  --stdout
```

### `tgsumctl messages stats` (recommended)

Returns quick operational stats for debugging.

The CLI must remain read-only.

---

## Markdown export format

Both `export` and summary chunk inputs should use a stable markdown transcript format.

Example shape:

```md
# Telegram Transcript Export

- Chat ID: -100123
- Topic: backend-bugs
- Range: 2026-04-14T00:00:00+07:00 → 2026-04-14T10:35:00+07:00
- Message count: 184

## Messages

[2026-04-14 08:01:04 +07:00] Alice (@alice): We should redeploy after fixing auth.
[2026-04-14 08:02:11 +07:00] Bob (@bob): I am checking the token bug now.
[2026-04-14 08:05:33 +07:00] Carol (@carol): [document: error-log.txt]
```

Rules:

- exclude archived old versions from normal export
- use only active current version rows
- represent unsupported media as simple placeholders
- keep ordering deterministic

---

## OpenCode summarization workflow

OpenCode integration must land **after** the bot infrastructure for message ingestion/retrieval/export is complete.

### Survey-first workflow

Before summarizing, the app must first compute scope and count:

1. determine `chat_id`, `thread_id`, `range_start`, `range_end`
2. call `tgsumctl messages count`
3. decide chunk plan by batch size (message-count based)
4. call `tgsumctl messages chunks`
5. iterate chunk exports
6. summarize each chunk
7. merge chunk summaries into final summary markdown

### Chunk summarization contract

Each chunk prompt must be aware that it is processing only one chunk of a larger conversation.

Each chunk result should return structured sections that help later merge, for example:

- chunk overview
- key discussion points
- decisions found in this chunk
- unresolved questions in this chunk
- action items in this chunk
- notable referenced files/links
- continuity notes for the next chunk / merge stage

The merge step should consume all chunk summaries and produce the final `summary-<topic>-<timestamp>.md`.

### OpenCode integration implementation rules

Mirror the good practices from the reference repo:

1. keep all OpenCode calling logic inside one module, e.g. `app/opencode/runner.py`
2. validate required env/config at startup
3. fail fast if `opencode` binary or config is unavailable
4. make unit tests mock this boundary, not the whole app
5. convert subprocess / parsing failures into explicit typed errors
6. do not silently degrade to non-AI behavior for `summarize`

### Preferred invocation shape

Use local `opencode` execution from the bot container, for example via a wrapper like:

```text
opencode run --format json --model opencode/big-pickle --agent <agent> --dir <workspace> <prompt>
```

The model value comes from `OPENCODE_DEFAULT_MODEL`; do not hardcode it. Use one of the approved no-credentials models listed in the prerequisites section.

Do not let arbitrary user text become arbitrary instructions; only the exported transcript content should be passed into the controlled summarization workflow.

---

## Debug API contract

Bind the debug API to an internal/private interface only for v1.

Required endpoints:

### `GET /healthz`

Process liveness only.

Return at least:

- service name
- version
- start time
- `ok: true`

### `GET /readyz`

Dependency readiness.

Check at least:

- database reachable
- Telegram API reachable
- bot token valid
- polling loop has started
- OpenCode preflight status

### `GET /state`

Runtime/debug snapshot.

Return at least:

- uptime
- last poll timestamp
- last Telegram update id
- latest ingested message timestamp
- latest summary request timestamp
- latest summary success timestamp
- latest export success timestamp
- total stored messages
- total archived versions
- total completed summary runs
- total completed export runs

### `GET /checks/telegram`

Return detailed Telegram connectivity / identity information.

### `GET /checks/opencode`

Return OpenCode preflight / availability info.

No auth required for v1, but only expose this API internally or on a loopback-bound port.

---

## Docker / compose expectations

Use `docker-compose` with at least:

- `bot` service
- `db` service

Recommended:

- mount a gitignored runtime directory for generated artifacts
- mount a gitignored OpenCode config/auth directory if needed
- map debug API port to localhost only
- set `TZ=Asia/Ho_Chi_Minh` by default in `.env.example`

### Artifact storage path

All generated files (exports and summaries) are written to `/app/runtime/artifacts/` inside the bot container. This directory is mounted from the host (e.g. `./runtime/artifacts:/app/runtime/artifacts`) so artifacts survive container restarts. The path is the single source of truth used by the export service, summary orchestrator, reply sender, and `artifact_path` in `artifact_runs`.

### `tgsumctl` runtime context

`tgsumctl` is a read-only CLI that runs **inside the bot container** as a Python entry point (e.g. via `pyproject.toml` `[project.scripts]`). It connects to Postgres using the same DB env vars as the bot (`DATABASE_URL` or equivalent). OpenCode invokes it as a subprocess from within the bot container — no separate container or network hop is needed. The CLI must never write to the database.

Example high-level compose behavior:

- `db` starts first and becomes healthy
- `bot` waits for DB readiness
- `make up` runs `docker compose up --build -d`

---

## Makefile contract

Required targets:

### `make lint`

Run all linting, at minimum `ruff check .`.

### `make build`

Build the Docker image(s), e.g. `docker compose build`.

### `make test`

Run the Python test suite.

### `make up`

Deploy via `docker compose up --build -d`.

### `make check-credentials`

Run the Telegram credential preflight script.

Recommended extra targets:

- `make down`
- `make logs`
- `make shell`
- `make check-opencode`
- `make db-upgrade` — run Alembic migrations against the running DB (required for redeploy workflows)

---

## Multi-pass implementation plan

## Pass 1 — Repo bootstrap, config skeleton, compose, Makefile, credential preflight

### Scope

Create the new repo skeleton and the operational baseline.

Implement:

1. Python project skeleton
2. strict config module with validation
3. Dockerfile
4. `docker-compose.yml` with `bot` + `db`
5. Makefile with required targets
6. `.env.example`
7. `make check-credentials` script using Telegram Bot API
8. basic debug API skeleton with `/healthz`
9. README setup instructions

Do not implement OpenCode yet.

### Acceptance criteria

1. New repo exists with the agreed structure.
2. `make lint` exists and runs.
3. `make build` exists and builds images successfully.
4. `make test` exists and runs at least the initial config/credential tests.
5. `make up` starts the compose stack.
6. `make check-credentials`:
   - fails clearly if token missing
   - fails clearly if token invalid
   - prints bot identity when valid
   - checks webhook status for polling mode
   - optionally validates `TELEGRAM_TEST_CHAT_ID`
7. `/healthz` responds successfully on the debug API port.

### Required tests

- config validation tests
- credential-check parsing / error-path tests
- `/healthz` endpoint test
- Makefile smoke expectation test is optional; shelling out is not required in unit tests

---

## Pass 2 — DB schema, message ingestion, edit archival, runtime state tracking

### Scope

Implement durable Telegram message storage and edit history.

Implement:

1. Alembic migrations
2. `telegram_messages`
3. `telegram_message_versions`
4. repository layer
5. Telegram update normalization
6. ingestion of new messages
7. edit handling:
   - archive prior version
   - update active row
8. runtime state tracking for:
   - last poll timestamp
   - last update id
   - latest ingested message timestamp
9. ignore unsupported update types safely

Do not implement command execution yet.

### Acceptance criteria

1. New messages are persisted to `telegram_messages`.
2. Edited messages update the active row.
3. Prior active content is copied to `telegram_message_versions` before update.
4. Archived versions are preserved and queryable separately.
5. Runtime state updates when messages are ingested.
6. Polling loop can run without crashing on ordinary non-command group traffic.

### Required tests

- insert new message
- idempotent handling of duplicate delivery
- update edited message
- archive previous version on edit
- runtime state updates on ingest
- unsupported media placeholder normalization
- unsupported update types safely ignored

---

## Pass 3 — Deterministic command parser, scope/range resolution, export flow, read-only CLI

### Scope

Implement all deterministic, non-LLM command behavior first.

Implement:

1. explicit mention detection for the bot username
2. deterministic parser for `summarize` and `export`
3. range parser for `today`, hours, days, minutes
4. timezone-aware boundary resolution
5. scope resolution:
   - thread context → that topic
   - general / no thread context → whole group
6. file naming slug logic
7. export service that renders markdown transcript
8. reply sender for export results
9. read-only CLI (`tgsumctl`) with:
   - `messages count`
   - `messages chunks`
   - `messages export`
   - optional `messages stats`

Still do not implement OpenCode summarization yet; `summarize` may return a temporary explicit “not implemented yet” during this pass if needed, but `export` must be fully working by the end of the pass.

### Acceptance criteria

1. Invalid command syntax is rejected with a short help message.
2. Valid `export` commands generate `export-<topic>-<timestamp>.md`.
3. Exported markdown contains only active latest message versions.
4. Topic-vs-whole-group scope is resolved deterministically from Telegram context.
5. `today` uses the configured timezone.
6. CLI commands return deterministic results for the same DB contents.
7. CLI remains read-only.

### Required tests

- command mention detection
- range parsing (`today`, `2h`, `2 days`, invalid forms)
- scope resolution from thread/general context
- topic slug/file naming
- export renderer correctness
- CLI `count`
- CLI `chunks`
- CLI `export`
- export excludes archived old versions

---

## Pass 4 — Debug API completeness and operational introspection

### Scope

Complete the internal debug API now that ingestion/export/runtime state exist.

Implement:

1. `/readyz`
2. `/state`
3. `/checks/telegram`
4. runtime counters / DB-backed stats summaries
5. clear JSON error payloads

OpenCode check endpoint may return “not configured yet” until Pass 5, but the endpoint contract should exist.

### Acceptance criteria

1. `/readyz` reports DB and Telegram readiness accurately.
2. `/state` shows latest runtime markers and DB counters.
3. `/checks/telegram` exposes bot identity / connectivity info.
4. API responses are machine-readable JSON.
5. Debug API does not leak secrets.

### Required tests

- `/readyz` healthy path
- `/readyz` DB failure path
- `/checks/telegram` mocked success/failure paths
- `/state` reflects runtime state and persisted counts

---

## Pass 5 — OpenCode integration boundary, survey-first summarization, chunk planning

### Scope

Now integrate OpenCode, using the deterministic retrieval/export foundation already built.

Implement:

1. `app/opencode/runner.py` as the single OpenCode integration boundary
2. strict OpenCode config validation
3. OpenCode preflight helper for debug API
4. controlled prompts/instructions for:
   - chunk summarization
   - merge of chunk summaries
5. summary orchestration:
   - count messages
   - compute chunk plan by batch size
   - export each chunk
   - summarize each chunk via OpenCode
   - merge all chunk outputs into final summary markdown
6. `summary-<topic>-<timestamp>.md` generation
7. explicit typed errors for OpenCode unavailable / timeout / bad output
8. `/checks/opencode` real behavior

The summarizer must use the read-only CLI / deterministic export path. Do not bypass the retrieval contract with ad hoc DB prompt stuffing.

### Acceptance criteria

1. `summarize` now works end-to-end via OpenCode.
2. OpenCode config is validated at startup or first use with explicit errors.
3. If OpenCode is unavailable, `summarize` fails explicitly; no hidden fallback.
4. Chunk planning is based on message count / batch size.
5. Chunk prompts and merge prompts are distinct and controlled.
6. Final artifact name is `summary-<topic>-<timestamp>.md`.
7. `/checks/opencode` reports useful readiness/debug info.

### Required tests

- OpenCode config validation tests
- mocked OpenCode success path for one-chunk summary
- mocked OpenCode success path for multi-chunk merge
- OpenCode unavailable error mapping
- OpenCode timeout error mapping
- malformed output / parse failure handling
- summary orchestration uses CLI/export workflow contract

---

## Pass 6 — Bot reply integration, end-to-end app behavior, polish

### Scope

Finish the user-facing reply flow and tighten operational behavior.

Implement:

1. short text reply templates for `summarize` and `export`
2. file attachment reply behavior to the trigger message
3. artifact-run status tracking for both verbs
4. cleanup of temporary working files while preserving final artifacts
5. structured logs around each run
6. final README command examples

### Acceptance criteria

1. `export` replies with text + attached markdown file.
2. `summarize` replies with text + attached markdown file.
3. Artifact run metadata is stored and status transitions are correct.
4. Temporary work files do not accumulate uncontrolled.
5. Logs are sufficient to debug one failed run.

### Required tests

- reply-sender behavior with mocked Telegram API
- artifact-run status transitions
- temporary file cleanup behavior
- summary/export file attachment path handling

---

## Pass 7 — Full test hardening, redeploy with `make up`, QA debug API and operational smoke

### Scope

Finalize the repo so the stack can be rebuilt and verified in a repeatable way.

Implement / execute:

1. confirm all required Makefile targets work
2. ensure `docker-compose` defaults are documented
3. run the full automated test suite
4. redeploy with `make up`
5. perform API QA against the deployed stack
6. perform Telegram credential QA with `make check-credentials`
7. perform a manual smoke of one export and one summary in a real test group/topic

### API QA checklist after `make up`

Verify at minimum:

1. `GET /healthz` returns healthy response
2. `GET /readyz` reports DB + Telegram ready
3. `GET /state` returns non-empty runtime structure
4. `GET /checks/telegram` returns bot identity / connectivity info
5. `GET /checks/opencode` returns a truthful status
6. no endpoint leaks secrets or raw tokens

### Manual bot QA checklist after `make up`

1. send several messages in a topic
2. edit at least one message
3. run `@sumbot export today`
4. verify exported markdown contains latest content only
5. verify archived pre-edit content remains in DB but is excluded from export
6. run `@sumbot summarize today`
7. verify bot replies with short text + attached summary markdown
8. verify summary is English and scoped correctly
9. verify the output filename includes the topic slug and timestamp

### Acceptance criteria

1. `make lint` passes.
2. `make build` passes.
3. `make test` passes.
4. `make up` successfully deploys the stack.
5. Debug API QA passes.
6. `make check-credentials` passes with the real bot token.
7. One real export flow and one real summary flow succeed in the test group.

---

## Overall acceptance criteria

The implementation is complete only when all of the following are true:

1. A new standalone repo exists for the Telegram bot.
2. The bot continuously ingests group messages into Postgres.
3. Edited messages update the active row and archive the previous version.
4. The bot reacts only to explicit group mentions with structured syntax.
5. `export` is deterministic, non-LLM, and returns `export-<topic>-<timestamp>.md`.
6. `summarize` uses OpenCode and returns `summary-<topic>-<timestamp>.md`.
7. Summary flow is survey-first and chunk-aware.
8. OpenCode retrieval is driven through the read-only CLI / export contract, not arbitrary freeform DB prompting.
9. The debug API exposes `/healthz`, `/readyz`, `/state`, `/checks/telegram`, and `/checks/opencode`.
10. `make check-credentials` validates the Telegram bot credentials and polling readiness.
11. `make lint`, `make build`, `make test`, `make up`, and `make db-upgrade` all work.
12. The deployed stack passes debug API QA and a real Telegram smoke test.

---

## Implementation-time decisions

These items do not need to be pre-specified in the handoff but must be resolved during the named pass.

### Pass 2 — `is_deleted` handling

Telegram sends `message` delete events only if the bot has admin rights. For v1, handling deletes is **deferred to a future pass**. Add `is_deleted` to the schema but do not implement the delete event handler yet. It is not a non-goal — it is explicitly deferred. Note this with a `# TODO(pass-2-followup)` comment in the ingestion service.

### Pass 3 — Concurrency guard for `summarize`

If two users trigger `@sumbot summarize today` simultaneously in the same topic, both invocations will start OpenCode. Add a simple in-memory per-`(chat_id, thread_id)` lock (e.g. a `set` of active run keys) to reject a second request while one is already running. Reply with a short "already running" message to the second requester. No distributed locking is needed for v1.

### Pass 5 — Validate `opencode run` flag contract

Before implementing `runner.py`, run `opencode --help` inside the container to confirm the actual flag names and output format. The invocation shape in this doc (`--format json`, `--model`, `--agent`, `--dir`) is a best-effort spec — adapt to the real CLI surface and update `runner.py` and `result_parser.py` accordingly. Document the confirmed flags in a comment at the top of `runner.py`.

### Pass 1 — DB query indexes

Add the following indexes in the initial Alembic migration (not in a follow-up):

- `ix_telegram_messages_chat_thread_created` on `(chat_id, message_thread_id, telegram_created_at)` — primary query path for every count/export
- `ix_telegram_message_versions_chat_message` on `(chat_id, message_id)`

---

## Explicit non-goals for v1

Do not add these in this handoff unless required to make the locked scope work:

- webhook mode
- private-chat bot commands
- admin UI
- semantic topic clustering
- OCR / speech-to-text for media
- vector DB / RAG
- Redis / Celery / async worker queue
- auth for the debug API beyond private exposure
- automatic data retention / pruning

---

## Implementation notes for the coding agent

1. Start with deterministic foundations first; do not touch OpenCode until Pass 5.
2. Keep command parsing completely deterministic.
3. Keep the CLI read-only.
4. Prefer small, testable modules over one large bot file.
5. Mock Telegram/OpenCode boundaries in unit tests.
6. Keep prompt files versioned in the repo.
7. Fail explicitly on missing config or invalid credentials.
8. Use the reference `sme-news-admin` repo for OpenCode integration discipline:
   - strict config validation
   - a single integration boundary
   - explicit typed errors
   - no hidden fallback behavior

