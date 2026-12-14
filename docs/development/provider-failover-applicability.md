# Inference routing and failure handling

Community moderation can send a bounded public submission to one selected
self-hosted endpoint. Do not redirect submissions to another provider on
failure. A configured endpoint does not establish the deployed model,
its operator, entitlement or cost.

## Product call paths

| Entry point | What happens | Consequence for failover |
| --- | --- | --- |
| **Community review, administrator UI** | The [panel](../../apps/web/src/community-ai-ui.js) saves one provider and sends a confirmed run to `/api/admin/community/ai/run`. The [mounted Worker handler](../../apps/web/server/handler.mjs) dispatches to [community AI](../../apps/web/server/community-ai.mjs). The [build](../../scripts/build.mjs) bundles that handler, not a separate AI gateway. | The default is disabled. In `mcp` mode a selected item is recorded as `awaiting_agent`; no model endpoint is called. In `self-hosted` mode, `qualifiedEndpoint` requires an allowed HTTPS origin. `infer` sends one request to **that endpoint** for the candidate. An unusable response takes the failure path, not another provider. Failure to finalize is reported separately. |
| **Community review, delegated admin MCP** | [Admin MCP](../../apps/web/server/admin-mcp.mjs) routes its review request to the same administrative handler and routes completion to `completeAwaitingAgentDecision`. The [review guide](../community-ai-review-guide.md) distinguishes a queued decision from a completed external review. | This is another entry to the same product policy, not a second inference route. The stored self-hosted model name labels a decision; it is not proof of model selection or identity behind the endpoint. |
| **Personal AI and food-provider lookup** | The [personal MCP tools](../../apps/web/server/personal-ai.mjs) are served by [the integration endpoint](../../apps/web/server/integrations.mjs). `lookup_provider` delegates to the selected [food-data adapter](../../apps/web/server/provider-data.mjs). [Personal AI preferences](../personal-ai-guide.md) store an agent name and rules for use with an external client. | OffMenu exposes tools to that client. It does not select the client's inference provider or use food-provider credentials for moderation. |
| **Offline extraction** | The [assistant-intermediate module](../../src/offmenu/refresh/assistant_intermediate.py) consumes a supplied response and validates/replays it. The [inventory](../../src/offmenu/refresh/inventory.py) explicitly skips the historical tool's directory. | Neither is a model dispatcher; a saved response or a directory name is not a callable integration. |

## Verify the boundary

Apply the [community review policy](../community-ai.md) to the selected mode
and daily budget. Retain failed decisions. Neither personal credentials nor
hosted inference are automatic fallbacks. Preserve existing provider holds.
Delivery recovery follows the selected environment policy separately.

Trace the active endpoint, caller, failure branch and
[community AI tests](../../tests/web/community-ai.test.mjs). A synthetic
decision or a queued MCP request cannot establish an external model invocation.
