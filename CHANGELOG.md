# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-04-16

### Added
- Telegram bot that ingests group chat messages into PostgreSQL
- `/export` command for deterministic markdown conversation transcripts
- `/summarize` command for AI-powered conversation summaries using OpenCode
- `/summarize` reply-to-attachment support for images (OCR), PDFs, and text files
- Forum/topic-aware operation on individual topics or whole groups
- Message edit tracking with version archiving
- Survey-first summarization pipeline: count → chunk → export → summarize → merge
- Read-only CLI tool (`tgsumctl`) for debugging and data retrieval
- Debug API with health, readiness, state, and checks endpoints
- Concurrency guard (RunLock) per topic
- Docker Compose deployment setup
- GitHub Actions CI pipeline (lint, format check, tests)
- Comprehensive unit test suite (36 test files)
