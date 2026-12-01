# Project State Contract

The project folder is the source of truth. The running judgment is the complete
human-readable view, the project state stores the current machine-readable
decision, and the Memory Graph is a compressed cross-project view.

## Project State

Keep one state file beside the running judgment:

```text
项目/<项目名>/输出文档/<项目名>_项目状态.json
```

The running judgment path is equally stable:

```text
项目/<项目名>/输出文档/<项目名>_项目判断与todo.md
```

Do not put a date in the running filename. Dates belong in question lists,
meeting minutes, source reviews, and the running document's change log.

Keep the output root intentionally sparse:

```text
输出文档/
  <项目名>_项目判断与todo.md
  <项目名>_项目状态.json
  01_问题清单/       # on demand
  02_交流纪要/       # on demand
  03_研究与分析/     # on demand
  04_正式交付/       # on demand
```

Project-level `工作区/` is optional and contains only reproducible process
artifacts. It is not a source of truth and must not be used as a Memory Graph
source reference when a durable source or final output exists.

Required shape:

```json
{
  "schema_version": 2,
  "type": "project_state",
  "project_id": "project:<项目名>",
  "name": "<项目名>",
  "aliases": [],
  "primary_sector": "",
  "tags": [],
  "intake_mode": "live",
  "historical_outcome": "not_applicable",
  "review_status": "not_applicable",
  "historical_decision_date": "",
  "review_as_of": "",
  "project_status": "reviewing",
  "process_stage": "diligence",
  "investment_decision": "continue",
  "recommended_play": "tbd",
  "position_size": "tbd",
  "price_view": "unknown",
  "confidence": "medium",
  "judgment_display": "继续推进",
  "stage": "",
  "valuation": "",
  "summary": "",
  "blocking_gates": [],
  "watch_signals": [],
  "related_projects": [],
  "counterexamples": [],
  "source_refs": [],
  "running_judgment_path": "",
  "created_at": "YYYY-MM-DD",
  "updated_at": "YYYY-MM-DD"
}
```

Enums:

- `intake_mode`: `live`, `historical_review`
- `historical_outcome`: `not_applicable`, `invested`, `pass`, `unknown`
- `review_status`: `not_applicable`, `pending`, `in_progress`, `reviewed`, `refresh_due`
- `project_status`: `reviewing` (在看), `portfolio` (在管), `archived` (归档)
- `process_stage`: `screening`, `diligence`, `ic`, `closing`, `monitoring`, `archived`
- `investment_decision`: `invest`, `continue`, `pause`, `pass`, `invested`. Older states can contain `observe`. Use `pause` for a wait or observation in new judgments.
- `recommended_play`: `lead`, `co_lead`, `follow`, `small_option`, `none`, `tbd`
- `position_size`: `standard`, `small`, `symbolic`, `tbd`
- `price_view`: `cheap`, `reasonable`, `expensive`, `unacceptable`, `unknown`
- `confidence`: `low`, `medium`, `high`

Each project has one current library status in `project_status`.

| Status | When to use it |
| --- | --- |
| `reviewing` (在看) | An opportunity under consideration, including screening, waiting for a milestone, diligence, or a first investment awaiting completion. |
| `portfolio` (在管) | A current holding or ongoing post-investment responsibility. Follow-on decisions, including declining another round, leave this status in place. |
| `archived` (归档) | The owner has confirmed a project-level pass or closure, or a position has fully exited and management has ended. Keep the project under `项目/归档/` and set `process_stage` to `archived`. |

A new opportunity starts with `reviewing`, `screening` and `continue` (待初筛). A recommendation to invest is recorded as `invest`. Stage describes the work underway. The recommendation and its rationale can change while the library status stays the same. Reopen an archived project by updating its location, paths and status together. Confirm current holdings or management when upgrading a legacy `active` record; older investment outcomes can include exited positions. Validation still accepts `active` for existing data.

Do not mix decision, role, sizing, and price into one enum. Keep
`judgment_display` as the readable combined conclusion.
Set `primary_sector` before validation and graph sync. The taxonomy is owned by
the user; the public skill's default sectors are examples, not mandatory names.

Retired migration fields such as `card_path`, `migration_status`, `hia`,
`historical_review_path`, `evidence_ledger_path`, and `context_package_path`
must not appear in current project state.

## Source Boundaries

Keep source quality in the running judgment rather than a separate claim
ledger. Use short sections or labels for:

- `已核验`: original documents, customer confirmation, or reliable public facts;
- `公司/来源自述`: BP, datapack, founder, FA, meeting, or forecast claims;
- `待核验`: missing, stale, inconsistent, ambiguous, or disputed information.

Record only the facts that materially support or challenge the investment view.
Do not restate every BP paragraph, meeting answer, parameter, or transaction
status. Link the most useful original or parsed sources through `source_refs` or
inside the running judgment.

Smart minutes are navigation. Read the original transcript when available. A
POC is not an order, a logo is not customer confirmation, and an advisor figure
is not audited data.

## Historical Review

Historical projects use the same state and running judgment. Preserve these
time boundaries in the review document:

- `decision_time`: information available at the original decision;
- `post_outcome`: information learned only after that decision;
- `current`: information relevant to a new decision now.

Keep the original outcome separate from the current reassessment. Do not use
later results to make the original decision look obvious.

## Memory Graph

Keep `summary` about the company's current business/investment thesis, not only the latest fund, legal or reporting task. The graph card links the running judgment for those details. `related_projects` means relevant connections, not automatic financial comparables; explain analogy and limits in Markdown links. Use the Memory Graph Skill's compact header and shared batch writer. Sector/valuation pages do not independently maintain current project decisions or price thresholds.

Sync the project state and project card after the running judgment changes.
Write only reusable cross-project learning to the most direct sector, technical,
valuation, event, or person object. Generated JSONL indexes are caches and must
be rebuilt rather than hand-edited.
