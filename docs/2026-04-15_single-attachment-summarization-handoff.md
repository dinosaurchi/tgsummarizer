# Handoff — Feature: Single-Attachment Summarization

**Document version**: 1.0  
**Date**: 2026-04-15  
**Status**: Ready for implementation  
**Product decisions (locked)**:

- Supported attachment types: **Images** (via OCR) + **Text files** (`.txt`, `.md`, `.csv`, `.json`, `.xml`, `.html`, plain `.log`)
- PDFs with extractable text (via `pdfminer.six`) — scanned/image PDFs fall through to OCR
- Feature is **unified**: "summarize" command on a reply-to-message with an attachment triggers single-attachment mode; without a reply attachment it falls through to existing topic/time-range summarization
- Unsupported attachment types → fail gracefully with a user-facing error message
- Unit tests are required for every pass; `make test` must pass end-to-end

---

## Terminology

| Term | Definition |
|------|------------|
| **Reply-to-attachment summary** | User replies to a specific message that contains one attachment, and sends a summarize command (e.g., `@sumbot summarize`) |
| **Attachment processor** | New module responsible for downloading files from Telegram and extracting text |
| **OCR** | Optical Character Recognition — converts image content to text using `pytesseract` + `Pillow` |
| **Single-attachment mode** | The new code path where the bot summarizes exactly one attachment, bypassing topic/range summarization |

---

## Existing Architecture (reference)

Key files that must NOT be broken:

| File | Role |
|------|------|
| `app/ingestion/normalizer.py` | Extracts structured data from raw Telegram updates |
| `app/telegram/update_router.py` | Routes incoming updates to handlers |
| `app/telegram/command_parser.py` | Parses `@sumbot summarize [range]` commands |
| `app/telegram/reply_sender.py` | Sends replies back to Telegram |
| `app/summary/orchestration.py` | Full topic summarization pipeline |
| `app/opencode/prompt_builder.py` | Builds prompts for OpenCode |
| `app/opencode/runner.py` | Invokes OpenCode CLI |
| `app/main.py` | Wiring of all services at startup |
| `app/runtime_state.py` | In-memory state tracker + `RunLock` concurrency guard |

---

## Pass 1 — Dependencies + `AttachmentProcessor` Module

### 1a. Add new dependencies

**File**: `pyproject.toml`

Add to `dependencies`:

```
"pytesseract>=0.3.10",
"Pillow>=10.0.0",
"pdfminer.six>=20231228",
```

Add `Pillow` to the `telegram.*` mypy ignore list if not already present.

### 1b. New module: `app/summary/attachment_processor.py`

**Responsibilities**:
1. Download a file from Telegram via `getFile` API → local temporary path
2. Detect MIME type from file extension and Telegram `mime_type` field
3. Extract text based on MIME type:
   - `image/*` → PIL + pytesseract OCR (English; no language config in v1)
   - `text/plain`, `text/markdown`, `text/csv`, `text/x-log` → `Path.read_text(encoding="utf-8", errors="replace")`
   - `application/json` → parse JSON, dump as formatted string
   - `application/pdf` → pdfminer `extract_text()`, falling back to OCR if empty
   - `text/html`, `text/xml` → strip tags via regex, treat as plain text
4. Clean up the temporary downloaded file after extraction
5. Raise `UnsupportedAttachmentError` for unsupported MIME types

**New errors** (create `app/summary/errors.py`):

```python
class UnsupportedAttachmentError(Exception):
    """Raised when an attachment MIME type cannot be processed."""

class AttachmentDownloadError(Exception):
    """Raised when file download from Telegram fails."""

class TextExtractionError(Exception):
    """Raised when text extraction (OCR/PDF) fails."""
```

**Public API**:

```python
class AttachmentProcessor:
    def __init__(self, bot, temp_dir: str) -> None: ...
    async def process(
        self,
        file_id: str,
        mime_type: str | None,
        filename: str | None,
    ) -> str:  # returns extracted text
```

**File storage convention**: `$temp_dir/tgsum-attachments/{chat_id}/{message_id}/{filename}`

**Timeouts** (configurable, passed as constructor args):
- Download: 60 seconds
- OCR: 120 seconds
- PDF extraction: 60 seconds

### 1c. Unit tests: `tests/unit/test_attachment_processor.py`

| Test | Description |
|------|-------------|
| `test_extract_text_from_plain_txt` | Read a `.txt` file, verify content |
| `test_extract_text_from_markdown` | Read a `.md` file |
| `test_extract_text_from_csv` | Read a `.csv` file |
| `test_extract_text_from_json` | Parse and re-serialize JSON |
| `test_extract_text_from_html_strips_tags` | HTML → plain text |
| `test_extract_text_from_pdf` | pdfminer extracts text |
| `test_extract_text_from_pdf_empty_falls_back_to_ocr` | When pdfminer returns empty, PIL+OCR is tried |
| `test_extract_text_from_image_via_ocr` | PIL + pytesseract returns text |
| `test_unsupported_mime_type_raises_unsupported` | Video/audio → `UnsupportedAttachmentError` |
| `test_download_failure_raises_attachment_download_error` | `getFile` API fails → `AttachmentDownloadError` |
| `test_temp_file_cleaned_up_after_process` | Verify `Path.unlink()` called after extraction |
| `test_mime_type_detection_from_extension` | `.pdf` → `application/pdf`, `.txt` → `text/plain`, `.md` → `text/markdown`, `.json` → `application/json` |

Use `pytest-asyncio` for async tests. Mock the Telegram bot's `get_file` method.

### Acceptance Criteria (Pass 1)

- [ ] `make lint` passes with no new violations
- [ ] `make test` passes (all existing tests + new `test_attachment_processor.py`)
- [ ] `AttachmentProcessor` correctly extracts text from `.txt`, `.md`, `.csv`, `.json`, `.html`, `.pdf`, and image files
- [ ] Unsupported types raise `UnsupportedAttachmentError`
- [ ] Temporary files are cleaned up after processing
- [ ] OCR timeout is enforced (mocked slow OCR should raise `asyncio.TimeoutError`)

---

## Pass 2 — `normalize_message`: Extract `reply_to_message` Attachment Metadata

### 2a. Extend `normalize_message` output

**File**: `app/ingestion/normalizer.py`

Add two new keys to the `normalize_message` return dict:

```python
"reply_to_message_id": int | None,   # message_id of reply_to_message
"reply_to_has_media": bool,
"reply_to_media_kind": str | None,
"reply_to_media_filename": str | None,
"reply_to_file_id": str | None,      # telegram file_id for the attachment
"reply_to_mime_type": str | None,    # e.g. "image/jpeg", "application/pdf"
```

Detection logic:
1. If `message.get("reply_to_message")` exists and has at least one media field (`photo`, `document`, etc.), extract the media metadata.
2. For `document`: also extract `file_id` and `mime_type` from `reply_to_message["document"]`.
3. For `photo`: get the largest photo size's `file_id` (last item in the `photo` array).
4. For `video`, `audio`, `voice`, `video_note`: extract `file_id` and `mime_type` where available.

### 2b. Update existing tests

**File**: `tests/unit/test_normalizer.py`

Add tests for the new `reply_to_*` fields:

| Test | Description |
|------|-------------|
| `test_reply_to_photo_extracts_file_id` | Photo reply → `reply_to_has_media=True`, `reply_to_media_kind="photo"`, `reply_to_file_id` populated |
| `test_reply_to_document_extracts_file_id_and_mime_type` | Document reply → `reply_to_media_kind="document"`, `reply_to_file_id`, `reply_to_mime_type` |
| `test_reply_to_text_message_no_attachment_fields` | Reply to plain text → `reply_to_has_media=False` |
| `test_no_reply_returns_none_fields` | No `reply_to_message` → all `reply_to_*` fields are `None` |

### Acceptance Criteria (Pass 2)

- [ ] `make lint` passes
- [ ] `make test` passes (existing + new normalizer tests)
- [ ] `normalize_message` returns all new `reply_to_*` fields correctly
- [ ] Existing normalizer tests continue to pass (no regression)

---

## Pass 3 — `PromptBuilder`: Add Single-Attachment Prompt

### 3a. New method in `app/opencode/prompt_builder.py`

Add:

```python
def build_attachment_prompt(self, extracted_text: str, filename: str | None, mime_type: str | None) -> str:
    """Build prompt for summarizing a single attachment's extracted text."""
    kind_label = mime_type or filename or "attachment"
    return (
        f"You are a professional document summarizer. "
        f"Summarize the content of the following {kind_label}.\n\n"
        f"IMPORTANT: Output your summary in English only.\n\n"
        f"If the content is not meaningful to summarize (e.g. code, logs), "
        f"provide a concise overview of what the document contains.\n\n"
        f"Structure your response with these sections:\n"
        f"## Overview\nBrief description of what this document is.\n\n"
        f"## Key Content\nMain points or information in the document.\n\n"
        f"## Summary\nConcise summary of the document's purpose and content.\n\n"
        f"## Notes\nAny notable observations or caveats about the content.\n\n"
        f"CONTENT:\n{extracted_text}"
    )
```

### 3b. Unit test: `tests/unit/test_prompt_builder.py`

Add to the existing test file (or create if it doesn't exist):

| Test | Description |
|------|-------------|
| `test_build_attachment_prompt_includes_filename` | Prompt contains the filename |
| `test_build_attachment_prompt_includes_mime_type` | Prompt contains MIME type as fallback label |
| `test_build_attachment_prompt_includes_extracted_text` | The extracted text appears in the prompt |
| `test_build_attachment_prompt_structure_sections` | All 4 sections (Overview, Key Content, Summary, Notes) are in the prompt |
| `test_build_attachment_prompt_english_only` | Prompt includes "English only" instruction |

### Acceptance Criteria (Pass 3)

- [ ] `make lint` passes
- [ ] `make test` passes
- [ ] `build_attachment_prompt` produces well-formed prompts for all supported attachment types

---

## Pass 4 — `SummaryOrchestrator`: Add `run_attachment_summary()` Method

### 4a. New method in `app/summary/orchestration.py`

Add to `SummaryOrchestrator`:

```python
async def run_attachment_summary(
    self,
    extracted_text: str,
    filename: str | None,
    mime_type: str | None,
    chat_id: int,
    thread_id: int | None,
    topic_slug: str,
    requested_by_user_id: int | None,
    trigger_message_id: int,
) -> dict:
    """Summarize a single attachment's extracted text.
    
    Returns dict with:
    - artifact_path: str
    - status: str
    """
```

**Behavior**:
1. Create an `artifact_run` record with `run_type="attachment_summary"`
2. Call `self.prompt_builder.build_attachment_prompt(extracted_text, filename, mime_type)`
3. Call `self.opencode_runner.run(prompt)`
4. Parse result via `self.result_parser.parse()`
5. Write to artifact: `summary-attachment-<timestamp>.md` (not a topic-scoped name)
6. Update `artifact_run` to `status="completed"`
7. Return `{"artifact_path": ..., "status": "completed"}`
8. On error: mark `artifact_run` as `status="failed"`, re-raise

### 4b. Unit tests: extend `tests/unit/test_full_summarize_flow.py`

Add a new class `TestAttachmentSummary`:

| Test | Description |
|------|-------------|
| `test_attachment_summary_creates_artifact_run_with_correct_type` | `run_type="attachment_summary"` |
| `test_attachment_summary_calls_opencode_once` | No chunking/merging needed |
| `test_attachment_summary_writes_correct_artifact` | File name starts with `summary-attachment-` |
| `test_attachment_summary_marks_completed_on_success` | `artifact_run.status == "completed"` |
| `test_attachment_summary_marks_failed_on_opencode_error` | `artifact_run.status == "failed"` |
| `test_attachment_summary_empty_text_fails_gracefully` | Empty extracted text → `ValueError` before OpenCode call |
| `test_attachment_summary_rejects_too_long_text` | If extracted text > 500,000 chars, raise `ValueError` with helpful message |

### Acceptance Criteria (Pass 4)

- [ ] `make lint` passes
- [ ] `make test` passes
- [ ] `run_attachment_summary` correctly creates, completes/fails `artifact_run` records
- [ ] Only one OpenCode call is made (no chunking/merging)
- [ ] Artifact filename follows the `summary-attachment-*` convention

---

## Pass 5 — `UpdateRouter`: Detect Reply-to-Attachment and Dispatch

### 5a. Detection logic

**File**: `app/telegram/update_router.py`

In `handle_update()`, after parsing the command and before dispatching, add:

1. Check if `parsed.verb == CommandVerb.SUMMARIZE`
2. Check if the incoming message has `"reply_to_message"` in its `message` dict
3. Check if `reply_to_message` has `has_media=True` (from the already-ingested normalizer data, or by re-calling `_detect_media` on the raw `reply_to_message` dict)
4. If single attachment detected → new path `_handle_attachment_summary(message, scope, reply_to_message)`
5. If no reply-to-attachment → fall through to existing `_handle_summarize()` (unchanged)

### 5b. New handler `_handle_attachment_summary`

Extract from `reply_to_message` dict:
- `file_id`: from the appropriate media field (photo last item, document/video/audio `file_id`, etc.)
- `mime_type`: from `reply_to_message["document"]["mime_type"]` or similar
- `filename`: from `reply_to_message["document"]["file_name"]` or `reply_to_message["video"]["file_name"]`

Call `attachment_processor.process(file_id, mime_type, filename)` → `extracted_text`.

Then call `summary_orchestrator.run_attachment_summary(...)`.

Send reply via `reply_sender.send_attachment_summary_reply(...)` (new method, Pass 6).

Handle all error paths with user-friendly messages.

### 5c. Update `ReplySender`: new method

**File**: `app/telegram/reply_sender.py`

Add:

```python
async def send_attachment_summary_reply(
    self,
    chat_id: int,
    reply_to_message_id: int,
    artifact_path: str,
    filename: str | None,
) -> int:
    """Send attachment summary result: short text + markdown file.

    Returns the sent message ID.
    """
    text = (
        f"\U0001f4dd Here's the summary of the attachment"
        + (f" `{filename}`" if filename else "")
        + ".\n"
        f"(Powered by OpenCode)"
    )
    with open(artifact_path, "rb") as f:
        doc = await self.bot.send_document(
            chat_id=chat_id,
            document=f,
            caption=text,
            reply_to_message_id=reply_to_message_id,
        )
    return doc.message_id

async def send_attachment_unsupported_reply(
    self,
    chat_id: int,
    reply_to_message_id: int,
    filename: str | None,
) -> int:
    """Send an 'unsupported attachment type' reply."""
    text = (
        "\u274c Sorry, I can't summarize this type of attachment.\n\n"
        "Supported types:\n"
        "  \u2022 Images (photos, screenshots)\n"
        "  \u2022 Text files (.txt, .md, .csv, .json, .log)\n"
        "  \u2022 PDF documents\n\n"
        "If you believe this is an error, please try with a supported file type."
        + (f"\n\nFilename: `{filename}`" if filename else "")
    )
    msg = await self.bot.send_message(
        chat_id=chat_id,
        text=text,
        reply_to_message_id=reply_to_message_id,
    )
    return msg.message_id
```

### 5d. Wiring in `main.py`

In `app/main.py`, the `lifespan()` function creates `UpdateRouter` and wires `summary_orchestrator`. Pass `attachment_processor` to `UpdateRouter`:

```python
attachment_processor = AttachmentProcessor(
    bot=_bot_runner._bot,   # Access bot after BotRunner.start()
    temp_dir=os.path.join(settings.artifacts_dir, "temp-attachments"),
)
update_router = UpdateRouter(
    ...,
    attachment_processor=attachment_processor,
)
```

Note: The bot instance is created inside `BotRunner.start()`. Restructure so `attachment_processor` is created after `_bot_runner.start()` succeeds and the bot reference is available.

### 5e. Unit tests

**New file**: `tests/unit/test_update_router_attachment_summary.py`

| Test | Description |
|------|-------------|
| `test_reply_to_photo_summarize_routes_to_attachment_summary` | Verify `_handle_attachment_summary` is called |
| `test_reply_to_document_summarize_routes_to_attachment_summary` | PDF/text document reply triggers attachment mode |
| `test_reply_to_unsupported_type_sends_unsupported_reply` | Video/audio reply → `send_attachment_unsupported_reply` |
| `test_reply_to_text_message_falls_through_to_topic_summary` | Plain text reply → existing `_handle_summarize` |
| `test_no_reply_routes_to_topic_summary` | Non-reply summarize → existing path (no regression) |
| `test_attachment_summary_acquires_run_lock` | `run_lock.acquire()` called before processing |
| `test_attachment_summary_releases_run_lock_on_success` | `run_lock.release()` in finally block |
| `test_attachment_summary_releases_run_lock_on_error` | `run_lock.release()` in finally block on exception |
| `test_reply_to_multiple_attachments_sends_unsupported_reply` | Reply to message with multiple attachments → unsupported |

Mock the Telegram `bot` and `attachment_processor`. Test the routing logic by constructing `update_dict` fixtures.

**New file**: `tests/unit/test_reply_sender.py`

| Test | Description |
|------|-------------|
| `test_send_attachment_summary_reply_sends_document` | `bot.send_document` called with correct args |
| `test_send_attachment_summary_reply_includes_filename_in_caption` | Caption contains the filename |
| `test_send_attachment_unsupported_reply_formats_correctly` | Reply text lists all supported types |

### Acceptance Criteria (Pass 5)

- [ ] `make lint` passes
- [ ] `make test` passes
- [ ] Reply-to-photo with `@sumbot summarize` → attachment summary flow
- [ ] Reply-to-document (PDF/text) with `@sumbot summarize` → attachment summary flow
- [ ] Reply-to-video/audio → `send_attachment_unsupported_reply`
- [ ] Reply-to-plain-text → existing topic summarization (no regression)
- [ ] Non-reply summarize command → existing topic summarization (no regression)
- [ ] `RunLock` is properly acquired/released for attachment summaries
- [ ] Error paths (download fail, extraction fail, OpenCode fail) → user-friendly error reply

---

## Pass 6 — Integration & QA

### 6a. Docker / dependency build

Run `make build` to ensure the new Python packages build correctly in the Docker image.

### 6b. Database migration (if needed)

If any new columns are needed for `artifact_run` (e.g., `run_type="attachment_summary"` is already supported — verify the existing `run_type` enum allows this value). If the existing schema supports `run_type="attachment_summary"` without changes, no migration is needed. Otherwise create an Alembic migration.

### 6c. QA Checklist

#### Telegram WebUI (manual)

| # | Test | Expected result |
|---|------|-----------------|
| 1 | Send a photo, reply with `@sumbot summarize` | Bot acknowledges with thumbs-up, sends typing indicator, replies with summary document + caption |
| 2 | Send a PDF, reply with `@sumbot summarize` | Same as #1 |
| 3 | Send a `.txt` file, reply with `@sumbot summarize` | Same as #1 |
| 4 | Send a `.md` file, reply with `@sumbot summarize` | Same as #1 |
| 5 | Send a `.json` file, reply with `@sumbot summarize` | Same as #1 |
| 6 | Send a video, reply with `@sumbot summarize` | Bot replies with unsupported type message |
| 7 | Send a voice message, reply with `@sumbot summarize` | Bot replies with unsupported type message |
| 8 | Send a photo, reply with `@sumbot summarize 2h` (with time range) | Bot replies with topic summarization for last 2h (existing behavior, not attachment mode) |
| 9 | Reply to a plain text message with `@sumbot summarize` | Bot performs topic summarization (existing behavior) |
| 10 | While a summary is running, send another summarize | Bot replies "already working" (RunLock) |
| 11 | Send photo with caption text, reply `@sumbot summarize` | Bot summarizes the image (not the caption text) |

#### API (manual via curl)

| # | Endpoint | Test | Expected result |
|---|----------|------|----------------|
| 1 | `GET /healthz` | Health check | `200 OK` |
| 2 | `GET /api/v1/state` | Runtime state | Includes bot status, summary stats |
| 3 | `GET /api/v1/checks` | Readiness checks | OpenCode binary check passes |

#### Error injection (manual)

| # | Scenario | Expected result |
|---|----------|-----------------|
| 1 | Image is corrupted/unreadable by PIL | User sees "could not process image" error |
| 2 | PDF is password-protected | User sees "could not extract text from PDF" error |
| 3 | OpenCode is down/rate-limited | User sees "summarization failed" error with appropriate message |
| 4 | Bot token is invalid | Bot fails to start with clear error (existing) |

### Acceptance Criteria (Pass 6)

- [ ] `make up` succeeds — bot starts without errors
- [ ] `make logs` shows no ERROR-level log lines on startup
- [ ] `GET /healthz` returns 200
- [ ] All 11 Telegram WebUI QA items pass
- [ ] All 3 API QA items pass
- [ ] Error injection scenarios show user-friendly messages (not raw tracebacks)

---

## Overall Acceptance Criteria

- [ ] **Feature works E2E**: User replies to a photo/PDF/text file with `@sumbot summarize` and receives a summary document back
- [ ] **Backward compatibility**: All existing commands (`@sumbot summarize today`, `@sumbot export 2h`, etc.) work exactly as before
- [ ] **Error handling**: Unsupported attachment types show a helpful error message
- [ ] **Concurrency**: `RunLock` prevents simultaneous summaries in the same topic
- [ ] **Code quality**: `make lint` passes, `make test` passes, `make build` succeeds
- [ ] **No secrets leaked**: Error messages do not expose file paths, tokens, or internal state

---

## File Changes Summary

| Pass | New files | Modified files |
|------|-----------|----------------|
| 1 | `app/summary/errors.py`, `app/summary/attachment_processor.py`, `tests/unit/test_attachment_processor.py` | `pyproject.toml` |
| 2 | — | `app/ingestion/normalizer.py`, `tests/unit/test_normalizer.py` |
| 3 | — | `app/opencode/prompt_builder.py`, `tests/unit/test_prompt_builder.py` (or extend existing) |
| 4 | — | `app/summary/orchestration.py`, `tests/unit/test_full_summarize_flow.py` |
| 5 | `tests/unit/test_update_router_attachment_summary.py`, `tests/unit/test_reply_sender.py` | `app/telegram/update_router.py`, `app/telegram/reply_sender.py`, `app/main.py` |
| 6 | — | Docker/Dockerfile if needed for new system deps (tesseract) |

---

## Known Constraints & Notes

1. **Tesseract OCR**: Requires `tesseract` system binary installed in the Docker image. Add to `Dockerfile`:  
   ```dockerfile
   RUN apt-get update && apt-get install -y --no-install-recommends \
       tesseract-ocr \
       && apt-get clean && rm -rf /var/lib/apt/lists/*
   ```
2. **PDF text extraction**: `pdfminer.six` handles text-based PDFs. Scanned/image-only PDFs will return empty text → falls back to PIL+OCR.
3. **Large files**: If the downloaded file is > 20 MB, skip processing and return an unsupported error. This prevents memory issues.
4. **Temp file cleanup**: Always clean up in a `finally` block. Use `finally: if local_path.exists(): local_path.unlink(missing_ok=True)`.
5. **No persistent storage of attachments**: Files are downloaded to `/tmp` and deleted immediately after extraction. They are never stored in the database or on disk persistently.
6. **OpenCode timeout for attachment**: Use 300s timeout (same as topic summarization).
