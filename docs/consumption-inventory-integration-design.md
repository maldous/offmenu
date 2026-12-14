# Consumption, inventory and integration contract

Consumption and inventory are related but independent product facts. This
contract defines the current boundary for any implementation or integration.

## Current contract

- A plan, cooked batch, serving, consumption record and stock adjustment have
  separate identities. Linking them must not silently turn an intended meal
  into confirmed consumption or mutate stock without an explicit stock action.
- Record quantity, unit/basis, scope, source or recipe reference and the actor
  or integration that supplied a fact. Preserve unknown and unmeasured values
  as unknown rather than inventing precision.
- Apply mutations idempotently and retain enough provenance to reconcile a
  duplicate, retry, correction or reversal. A correction creates an auditable
  replacement; it does not erase the original event.
- Scope private history and household data independently. Kitchen membership
  does not grant private measurements or health/history access, and integrations
  receive only explicitly granted scopes.
- Treat retailer, device and third-party data as proposals until the relevant
  user confirmation and active source policy permit storage or use. A connector
  is not evidence of a completed purchase, receipt or stock update.

## Product guidance

Use the [kitchen planning guide](kitchen-planning-guide.md) for planning and
the [shopping and received-stock guide](shopping-and-received-stock-guide.md)
for explicit receipt and stock actions. The [maintainer guide](maintainer.md)
states the operational and data boundaries for changes.

## Phase two household loop

A serving is a reference quantity for scaling a meal. An intake entry records
what a person confirms they consumed. A saved portion is the amount set aside
for later use. Record it separately from intake, with its quantity and unit
when known. Ask for confirmation before adjusting stock or logging leftovers
as eaten. A planned serving alone changes neither record.
