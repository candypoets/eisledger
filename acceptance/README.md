# Container acceptance test

This opt-in test exercises the production container boundaries with an isolated
Compose project: the orchestrator, Docker-launched deterministic agent jobs, the
vault gateway, and a disposable SMTP/IMAP server. It never enables live Odoo or
Codex and never reads the production Compose environment. Its project-local
bridge is not attached to any external Docker network; test endpoints are
published only on randomly selected `127.0.0.1` ports. Docker-launched agent
jobs use `network_mode: none`.

The mail fixture is GreenMail `2.1.13`, pinned to OCI index digest
`sha256:3df66b7edd01c8a301343ca5e3601d8674760d4708655573560c24745e624fb2`.
GreenMail is suitable because it is expressly designed as a lightweight,
sandboxed and non-forwarding mail test server, implements both SMTP and IMAP,
and provides a maintained standalone container with explicit test-user
configuration. See the [official GreenMail documentation][greenmail-docs], the
[official standalone image documentation][greenmail-image], and its
[published image tags][greenmail-tags]. The acceptance test also verifies that
the pulled image has the pinned digest before starting the stack.

[greenmail-docs]: https://greenmail-mail-test.github.io/greenmail/
[greenmail-image]: https://github.com/greenmail-mail-test/greenmail/tree/master/greenmail-docker/standalone
[greenmail-tags]: https://hub.docker.com/r/greenmail/standalone/tags

The harness disables Compose's implicit `.env` loading and removes Eisledger,
Codex, and PostgreSQL variables inherited from the invoking shell. All mailbox
passwords and the one-day TLS key are synthetic acceptance fixtures. On exit,
including assertion failure, it removes only its unique Compose project's
containers, volumes, and network plus the three uniquely tagged local images.

## Prerequisites and command

Prerequisites are Docker Engine with the Compose v2 plugin, permission to use
`/var/run/docker.sock`, OpenSSL, the repository development virtualenv, and
registry access on the first run to pull/build images. The test creates an
ephemeral self-signed certificate so the real vault gateway is exercised over
HTTPS with its secure session-cookie behavior intact.

Run exactly:

```sh
EISLEDGER_RUN_CONTAINER_ACCEPTANCE=1 .venv/bin/pytest -q acceptance/test_container_customer_journey.py
```

Without `EISLEDGER_RUN_CONTAINER_ACCEPTANCE=1`, the module is skipped. Ordinary
`pytest` runs use the configured `tests/` test path and do not discover this
`acceptance/` directory.

The test creates a random Compose project name, loopback-only host ports, a
pytest temporary data root, one project-scoped non-external Compose network,
and project-scoped volumes. Cleanup uses that exact project name and removes
only the three uniquely tagged images built for that run. On failure it prints
bounded Compose status and logs before cleanup.

## Mail fixture choice

The fixture is GreenMail standalone 2.1.13, pinned to the multi-platform image
digest `sha256:3df66b7edd01c8a301343ca5e3601d8674760d4708655573560c24745e624fb2`.
The digest was verified with `docker buildx imagetools inspect`.

GreenMail is purpose-built for mail integration tests: its official
documentation describes it as lightweight, sandboxed, non-forwarding, and able
to serve SMTP and IMAP. Its documented standalone configuration supports
explicit test users plus the SMTP port 3025 and IMAP port 3143 used here:

- https://greenmail-mail-test.github.io/greenmail/
- https://github.com/greenmail-mail-test/greenmail/tree/master/greenmail-docker/standalone
- https://hub.docker.com/r/greenmail/standalone/tags

Only the two synthetic `example.test` users declared in `compose.yaml` exist.
Plaintext mail protocols are confined to the disposable project network, and
host ports bind only to `127.0.0.1`. The network is deliberately non-external;
agent job containers are more strictly isolated with `network_mode: none`.

GreenMail does not authenticate internet mail. Level 2 therefore places an
explicit synthetic `Authentication-Results` fixture on each inbound test message
and configures the production IMAP adapter to consume that one test authserv-id.
Unit tests separately prove that missing, forged, malformed, mismatched, and
ambiguous evidence fails closed. This fixture preserves isolated cross-container
coverage without pretending that GreenMail is a production trust boundary.
