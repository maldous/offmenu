# Third-party services

OffMenu service configuration is opt-in and fail-closed. Configuration must use
the shared parser and a safe disabled example. It must reject unknown settings,
partial consent identifiers, invalid provider domains, and enabled capabilities
without their required consent or identity conditions.

Secrets remain outside source control. Administrator controls use fresh trusted
application roles, write-only credential handling, value-free audit evidence,
and explicit owner boundaries. They do not grant browsing, impersonation,
credential export, private-result selection, external account administration,
or deployment authority.

Analytics, diagnostics, email, feedback, advertising, search verification,
external scans, AI-provider connections, and food-data sources each require
their own configuration, consent, entitlement, privacy, and qualification.
Manual workflow declaration does not prove dispatch or production availability.
No paid service, external scan, message delivery, or provider connection follows
from this document.
