# Provider lifecycle

1. `ProviderRegistry` resolves canonical role to provider before a call.
2. `ProviderCallIdentity` is fixed and carried on `ProviderResponse`.
3. Adapter normalizes errors and Retry-After.
4. Kimi transport attempts and structured retry attempts are attributable in usage; unknown
   Harness attempts are not fabricated.
5. Quota state is provider-scoped, persisted in SQLite with a generation token.
6. `models.list` never proves generation readiness; quota remains until owner-approved recovery.
7. No automatic paid-provider fallback.
8. Provider capabilities (tools/structured/reasoning/cache) differ; live compatibility matrix is
   in `docs/audits/PROVIDER_COMPATIBILITY.md`.
