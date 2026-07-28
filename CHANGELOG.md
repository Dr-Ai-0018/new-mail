# Changelog

All notable changes to KB Mail are documented in this file.

## [0.3.0] - 2026-07-28

### Added

- Complete Stalwart JMAP mailbox, thread, draft, attachment, filtering, and
  outbound email workflows.
- Durable delayed sending with cancellation, recovery, metrics, and undo
  restoration for recipients, rich text, CC, and attachments.
- Developer mailboxes, API tokens, quotas, application approval, governance,
  audit, and administration surfaces.
- Responsive light/dark interface, command palette, keyboard navigation,
  reduced-motion handling, and modal/list focus management.
- PostgreSQL and Redis/Memurai integration coverage, live Stalwart lifecycle
  checks, production container definitions, and GitHub Actions CI.

### Changed

- Native development defaults to frontend port 5200 and backend port 8200,
  with local environment overrides and strict Vite port handling.
- Deployment identity, mail domain, upstream service URLs, and documentation
  links are runtime configuration rather than repository constants.
- Public examples, tests, commit metadata, and history use anonymous domains
  and GitHub noreply identity.

### Security

- Production startup rejects placeholder secrets.
- Authentication invalidation, account disable/delete cleanup, developer token
  revocation, outbox claim recovery, rate limiting, and attachment error
  boundaries have automated regression coverage.
- Published dependency audits contain no known production vulnerabilities at
  release preparation time.

[0.3.0]: https://github.com/Dr-Ai-0018/new-mail/compare/v0.2.0...v0.3.0
