# Better Auth foundation

Better Auth is an optional identity mode. Source integration does not select the
mode, apply a schema, configure a provider, import users, provision credentials
or activate a deployment.

## Active contract

`createOffMenuAuth(env, options)` accepts the native `env.DB` binding, an
explicit HTTPS `BETTER_AUTH_URL`, a separately provisioned
`BETTER_AUTH_SECRET`, and an explicit session policy. It does not derive values
from a request, generate secrets, run a migration or mount routes. Missing or
incomplete configured options must fail closed.

Email authentication remains disabled unless an authorised deployment supplies
its complete delivery configuration. Social providers, account linking,
administrative plugins and a parallel permission system are outside this
foundation. Signup, recovery, invitations, profile and password changes need
their own selected interface and continuity evidence.

The schema is additive only. Apply it through the approved migration and
backup/restore process. Do not treat repeated `CREATE IF NOT EXISTS` statements
as an upgrade path or repair mechanism. Preserve opaque user IDs, private
`user_state` ownership and revision CAS, and provider-vault AES-GCM AAD
`user.id + '|' + source.id`. Do not equate matching email addresses with
identity continuity.

The principal adapter accepts only a server-verified session with matching user
and session owner. It omits secrets and untrusted metadata. Cookie refresh is
handled only through the selected ordinary session endpoint. The adapter does
not accept legacy bearer tokens or fall back between identity systems.

## Required checks and cutover holds

Run the focused auth checks and all affected application checks from the selected
checkout:

```sh
npm ci --ignore-scripts
npm run test:auth
npm test
npm run i18n:check
npm run build
```

Before any cutover, obtain approved backup/restore, source account inventory,
exact ID and trusted-role reconciliation, session and provider policy, password,
invite and recovery continuity, staged rollback evidence and owner approval.
Retain existing domain rows, ciphertext, revisions, memberships and audit
ownership. Never replace the full D1 database over later pantry edits.

The mounted route and dispatch behavior are defined by
[the runtime seam](better-auth-runtime-seam.md).
