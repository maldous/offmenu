# Curation architecture

OffMenu separates source custody, curation and product delivery. The current
contract is deliberately implementation-neutral: a source can be retained,
reviewed and transformed only within the rights, audience and purpose permitted
by its active source policy.

## Current contract

- Keep original source material, derived records and public projections in
  distinct custody domains. Do not treat a projection as a replacement for its
  source or its rights record.
- Classify every source before use. Unknown rights, audience, retention or
  derivative-work rules deny the affected action until a reviewed policy allows
  it.
- Preserve provenance through normalisation, deduplication and publication.
  A consumer-visible claim must remain traceable to its source and applicable
  policy without exposing private records or credentials.
- Make public delivery from approved projections only. Private and household
  data stay account-scoped; source withdrawal and retention rules take effect
  before reads as well as writes.
- Keep curation changes reviewable and reversible. A successful import or
  generated output is not evidence that a source is approved for every use.

## Operating boundaries

The product, source-policy records and maintained code are the authority for
current behaviour. Product guides describe user-facing flows; the
[maintainer guide](maintainer.md) describes local checks and operational
boundaries. Do not use archived design material to authorise an import,
deployment, data release or access expansion.
