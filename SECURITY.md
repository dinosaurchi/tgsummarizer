# Security Policy

## Supported Versions

| Version | Supported |
| ------- | --------- |
| v0.1.0+ | :white_check_mark: |

## Reporting a Vulnerability

If you discover a security vulnerability, please report it responsibly by emailing **security@example.com**.

- Please do **not** file public issues for security vulnerabilities.
- Include a clear description of the vulnerability, steps to reproduce it, and any potential impact.
- We will acknowledge receipt within 48 hours and aim to provide a resolution timeline shortly after.

## Security Best Practices

- **Keep dependencies updated** — regularly update dependencies to benefit from security patches.
- **Use environment variables for secrets** — never hardcode tokens, API keys, or credentials in source code. Use the `.env` file (excluded from version control) for local development.
- **Do not expose the debug API publicly** — the debug API is intended for development use only. Ensure it is not accessible in production deployments.
