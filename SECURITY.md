# Security and privacy

## Reporting

Please use the repository's private security advisory interface when enabled:
https://github.com/brunomachadonoronha-creator/openfinance-ai-economist/security/advisories/new

Do not include secrets, real financial statements, bank account identifiers or
personal data in public issues, pull requests or test fixtures. For non-sensitive
bugs use GitHub issues; include the affected version, synthetic reproduction and
the expected behavior.

## Boundaries

- The two MCP tools and REST calculation endpoints do not access banks, execute
  transactions, write files or persist financial inputs. The REST demo has an
  optional application API key, explicit CORS origins and bounded body/rate
  limits; the key is **not** individual multi-user authorization. The demo is
  for fictional or minimized inputs. Do not send customer or banking records.
- Use the JSON body for sensitive financial calculations in a protected local
  deployment. The legacy /semaforo query form may appear in web-server/proxy
  access logs. Disable request-body and query logging; use HTTPS, an authenticated
  gateway, per-user authorization where required, and infrastructure/edge rate
  controls before any real-data deployment.
- The optional local storage module is not exposed by the API or MCP. It requires
  a caller-owned secret key, an explicit path and a deliberate save operation.
  It stores only whitelisted aggregates and pseudonymous identifiers; these
  remain potentially sensitive. Protect the file and key, apply retention and
  deletion under your governance, and never assume hashes are anonymization.
- The previous versions could persist full audit payloads in a SQLite file.
  Upgrading does not read, migrate, publish or delete those legacy tables.
  Inventory existing stores privately, restrict access, assess their retention,
  and remediate through your own authorized data-governance procedure.
- The optional Pluggy client reads credentials from the environment, uses fixed
  HTTPS endpoints, bounds pagination, and avoids including upstream responses in
  exceptions. It requires an authorized account/item, verified consent and secure
  credential handling by the local operator. It is not called by the public API.
- Masking covers common patterns in displayed descriptions, not all identifying
  data (for example, names). Do not rely on it for anonymization.
- CI runs synthetic tests and dependency/credential checks. These are safeguards,
  not a full security audit or a guarantee of regulatory compliance.

Do not publish real credentials in a .env file, README, issue, artifact or logs.
If exposure is suspected, revoke/rotate affected credentials with the provider
and handle any historical Git exposure separately; do not just remove one line.

## Recovery agent 0.3

The public recovery planner and check-in demo are stateless and read-only.
They accept fictional or minimized input; they do not connect to lenders,
consortium administrators, financial accounts, or notify any device.
The new private local service is single-operator, loopback-only by default,
requires an explicitly configured token and Fernet key, and writes encrypted
case state only when the operator explicitly saves a case/review. It is not
multi-tenant production authentication and must not be exposed publicly.
Push subscriptions and delivery attempt journals remain in encrypted state.
Eligibility is opt-in and bounded by quiet hours, daily cap and deduplication;
push payloads contain no financial amounts or creditor names. The worker only
sends to allowlisted HTTPS browser push providers, without redirects, and uses
a separately configured VAPID private key. It is not enabled by the public API.
Confirmed and uncertain attempts are recorded; uncertain deliveries are not
automatically retried. Revoking the subscription disables future sends, subject
to notifications already delivered or in flight.
The operator must configure secure key custody, data retention and protected
backups; no real banking data has been used in tests. Actual Web Push delivery
requires a supported device, voluntary browser permission, VAPID and a running
worker. The transport is tested with mocks, not live accounts.
