# Telegram Topic Summary Bot

Baseline starter repo for a Telegram group/topic summary bot.

This starter is intentionally **scaffold-first**:
- strict config and Docker/compose wiring are in place
- main package/module boundaries already exist
- lint / build / test / up / check-credentials targets are prewired
- Telegram credential preflight is implemented
- command parsing, time-window parsing, artifact naming, transcript rendering, DB models, and API skeleton already exist
- OpenCode integration is only stubbed for now, so later passes can land it cleanly behind one boundary

## Quick start

1. Copy `.env.example` to `.env` and fill the required values.
2. Run `make build`.
3. Run `make check-credentials`.
4. Run `make up`.
5. Open `http://localhost:8080/healthz`.

## Current status

This repo is **not the completed bot**. It is a shaped baseline so implementation can follow the handoff without spending time on first-time repo setup.

## Main commands

- `make lint`
- `make test`
- `make build`
- `make up`
- `make down`
- `make logs`
- `make check-credentials`
- `make db-upgrade`

## Notes

- The app defaults to timezone `Asia/Ho_Chi_Minh`.
- Summary language is intended to be English-only for v1.
- OpenCode runtime integration is intentionally left as a later implementation pass.
