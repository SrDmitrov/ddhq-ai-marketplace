# Backend reference

Anchor, scale and adjustments for backend work. The method is in `method.md`. A project override in
`docs/knowledge/estimation.md` replaces any part of this file.

## Anchor

**M (~8h) = a GET endpoint end to end, without tests.** Example: the list of restaurants in a food
ordering app. End to end means query, response shape, pagination, routing, a manual check, and the
validation from the frontend: the contract check and the fixes it brings.

## Sizes

All sizes include the frontend validation and exclude tests. Ranges are contiguous in whole hours.

| Size | Range | Reference work |
|------|-------|----------------|
| XS | 1–2h | Add a field to an existing endpoint's response; change a config value or a validation message |
| S | 3–5h | Add a filter or sort parameter to an existing list endpoint; a GET detail by id on an existing model |
| M | 6–12h (~8h) | The anchor: a GET list endpoint end to end |
| L | 13–24h | A write endpoint with validation, business rules and a transaction (16–24h), e.g. create an order with items; a new entity with a migration and its read endpoints |
| XL | 25–48h | A feature spanning several endpoints and entities; a third-party integration with an async flow, e.g. a payment provider with a webhook |

Above XL: split, or estimate the investigation only.

## Done boundary

Default: merged and validated by the frontend.

## Architecture multiplier

The scale assumes a project with a proper architecture, usually hexagonal: domain, ports and adapters
separated. Read the code the change would touch. When the architecture is degraded (business logic in
controllers or repositories, the domain depending on framework or database types, rules duplicated
across layers), raise min by 25% and max by 30%, and name the evidence (e.g. "business logic in
`OrderController`").

## Backend conditions

Added to the method's uncertainty table.

| Condition | Item to add | Max widening |
|-----------|-------------|--------------|
| Migration or schema change | Migration (M) | +25% if data volume is large or unknown |
| Data fix on production data | Script (S); running it is excluded unless stated | none |
| Client compatibility constraint (e.g. no app release, old API versions); name it | none | +25% |
