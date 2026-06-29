# Security Policy

## Supported Versions

Security fixes target the current `main` branch unless a maintained release branch is documented.

## Reporting a Vulnerability

Please report suspected vulnerabilities privately to the repository owner or maintainer. Do not open a public issue with exploit details, secrets, tokens, private customer data, or production URLs.

Include:

- affected commit or version
- impact and affected component
- reproduction steps
- whether any secret, user data, or third-party account may be exposed

## Secret Handling

- Never commit `.env` files or provider tokens.
- Rotate any credential that may have been committed, logged, pasted into a PR, or used in a public demo.
- Use a long random `SECRET_KEY` before deployment.
- Configure OAuth, Stripe, SMS, MLS, and LLM provider credentials only through environment variables.

## Deployment Notes

This app is self-hosted software. Operators are responsible for TLS, database access controls, backups, provider credentials, and any compliance obligations that apply to their real estate workflow.
