# Third-party rollout readiness

No third-party capability is ready until its target environment has current,
authorised evidence for identity and role controls, provider entitlement,
privacy and consent, quota and billing, sender/domain verification where
applicable, migration safety, rollback ownership, and release approval.

Use disposable local fixtures for schema and focused behavior checks. Keep
optional services disabled until their individual gates pass. A mock endpoint or
local test does not qualify a provider, deployment, account, or production route.
If a gate fails, preserve value-free evidence, keep the capability disabled, and
reconcile it through the existing owner and Linear record.
