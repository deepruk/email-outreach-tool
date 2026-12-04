# Rohence Flow CRM implementation plan

## Confirmed product scope
- Full CRM: contacts, companies, deals, tasks, reminders, notes, activities and reporting.
- Lead and deal pipelines, with editable stages.
- Email integration supports both automation and manual overrides.
- Existing outreach campaigns, leads, Master Inbox, authentication and workspace behavior must remain intact.

## Architecture and safety
- Extend the existing FastAPI + MongoDB backend and React 19 + Vite + TypeScript frontend.
- Keep CRM records in separate collections; link to existing campaign, recipient, reply and email-thread identifiers rather than replacing existing data.
- Scope every record and query by authenticated user. Preserve the existing session-cookie authentication.
- Do not change campaign send, reply sync, inbox connection, billing or auth behavior as part of CRM rollout.
- Additive API routes under /api/crm; register a new router without changing existing route contracts.
- Store CRM stage separately from campaign delivery/sequence status.
- Email-derived stage changes must be idempotent, auditable, configurable per user, and reversible through manual edits. AI suggestions should not silently mark deals won/lost.
- Avoid duplicate contacts by normalized email within the user's account; retain source campaign and source lead references.

## Delivery phases
1. **Foundation:** collection conventions, indexes, authenticated CRUD APIs, contact/company/deal/task/activity models, configurable pipeline stages.
2. **CRM workspace UI:** CRM overview, contacts, companies, deal board, detail drawer/profile, search and filters.
3. **Sales operations:** task/reminder views, activity timeline, notes, custom fields and reporting.
4. **Outreach integration:** link existing leads/replies/threads; show CRM context in Master Inbox; support manual create/update.
5. **Automation:** opt-in AI reply classification mapping to suggested CRM updates, manual override, automation settings and audit trail.
6. **Verification:** account isolation tests, CRUD tests, duplicate handling, stage transition tests, frontend typecheck/build, and regression checks for campaigns, inbox, auth and billing.

## Default deal stages
New Lead -> Contacted -> Interested -> Meeting Booked -> Proposal Sent -> Negotiation -> Closed Won / Closed Lost.

Lead lifecycle and deal pipeline are distinct: a contact may be in a campaign sequence while a related opportunity moves through sales stages.

## Acceptance criteria
- Existing product routes and campaign workflows remain unchanged.
- Every CRM endpoint enforces authenticated user ownership.
- Contacts can be linked to existing outreach records without copying or mutating those records.
- Deal stage changes create activity events and preserve history.
- Email automation is opt-in, idempotent, transparent, and manually overridable.
- No live deployment until tests pass and the user approves the rollout.
