# Better Auth runtime seam

The dispatcher handles Better Auth only when the deployment explicitly selects
exact `OFFMENU_AUTH_MODE=better-auth` and supplies complete deployment-owned
factory options. Missing mode or exact `netlify` preserves the supplied legacy
verifier. Unknown modes and incomplete configuration fail closed without a
legacy fallback. Setting a mode alone does not activate or configure an identity
system.

## Route and identity boundary

Only `/api/auth` and its children are delegated. Netlify identity routes return
410 in Better Auth mode to prevent mixed identity operation. Responses preserve
their body, status, redirects and individual `Set-Cookie` headers while applying
no-store and nosniff. Thrown handler failures produce a generic 503. Principal
lookup failures propagate and never become a logout or legacy-auth fallback.

The browser continues to select an identity client explicitly. Server selection,
browser selection, schema application and deployment configuration are separate
conditions. Browser tokens are not exported. Keep opaque user IDs, private
storage namespaces, account-switch request guards, session-fetch guards and
provider-vault AAD unchanged.

The Worker bundle may apply `workerd` export conditions and external Node
builtins only to the final Worker bundle. Browser bundles remain unchanged.
Deployment compatibility date and `nodejs_compat` remain explicit runtime
requirements and require actual platform readback.

## Required cutover evidence

Before a cutover, qualify the selected server and browser modes together,
deployment-owned origin/secret/session policy, native D1 schema, separate DEV
configuration, exact legacy ID and trusted-role continuity, provider/password
policy, pending invite/recovery, session renewal, two-user isolation and
rollback. The delegated administrative proof remains a separate compatibility
problem because it verifies a legacy JWT. A Better Auth cookie is not an
interchangeable proof.

Run focused auth tests, affected application tests, locale checks, generated-file
checks and the full build. Source results do not establish a provider action,
account migration, live activation or rollback safety.
