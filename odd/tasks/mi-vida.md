# Feature: `Mi Vida` — polish of the "Mi Vida" roadmap inside the mind map editor

## Objective

Finish the details of the `Mi Vida` feature specification inside `lob-mindmap`:
the floating node toolbar with its nine actions, the blue rounded selection
outline, the blue circular `+` button under the selected node, and the task
metadata that turns the leaves into actionable items.

## Problem

The map already renders the `Mi Vida` tree with the branch palette, but the
spec describes an editor that does not exist yet:

- No floating toolbar anchored over the active node (only a static right rail).
- Selection is a bold text change, not a blue rounded outline.
- There is no `+` button under the selected node; children are added from the
  rail or with the `Tab` key.
- The `nodes` table has nowhere to store a task type, a due date, a metric or a
  frequency, so the spec's "80% of the leaves convertible into tasks with a due
  date or a measurable metric" is impossible today.
- The importer drops every metadata key, and `Fisica` cannot be pre-selected.

## Why

The specification is the user's own operating system: seven life domains, one
root. The visual part is done; the *actionable* part (tasks, notes, links,
relations) is what turns a picture into a roadmap.

## Scope

### In scope

- Node metadata: `type`, `checked`, `due_date`, `metric`, `frequency`,
  `selected`, `note`, `url`, `attachment`, `image`, `font_size`,
  `font_weight`, `relation_to`, `relation_label`.
- Floating toolbar over the active node with the nine spec actions, in the
  spec order.
- Blue rounded selection outline and blue circular `+` button.
- Task flow: convert a node into a task, set a due date, a metric and a
  frequency, tick it off.
- Note, link, image, attachment and cross-branch relation per node.
- Import of the metadata keys, so `app/data/mi-vida.json` carries `type`,
  `frequency` and the pre-selected `Fisica`.
- New nodes inherit the colour of their branch.
- The `Mi Vida` map is seeded when the database is empty.
- Optional app password for the LAN exposure (the spec asks for privacy).
- UI tests for the new surface, and the docs brought back in sync.

### Out of scope

- A real AI provider for the `IA / Magia` action: the seam and the honest
  "no provider configured" state are implemented, the model is not.
- Server-side image upload: images and attachments are referenced by URL.
- Real-time collaboration, accounts, share links.

## Constraints

- No frontend build step: Jinja + vanilla JS + inline SVG.
- Portable schema: no dialect-specific column types (SQLite and MySQL).
- The user must never pick a connector colour by hand: branch colours are
  inherited, and the palette of the seven branches stays fixed.

## Authorized scope

- All source under `app/`, `tests/`, `odd/`, `README.md`.
- Local work-unit commits on the current branch. No push, no PR.

## Task list

| ID | Task | Route |
| --- | --- | --- |
| T1 | Node metadata columns + migration + serializer + service pass-through | delegated writer |
| T2 | Importer reads the metadata keys; `mi-vida.json` carries them | delegated writer |
| T3 | New nodes inherit the branch colour; `Mi Vida` seeded on an empty database | delegated writer |
| T4 | Floating toolbar with the nine actions, anchored over the active node | delegated writer |
| T5 | Blue rounded selection outline + blue circular `+` button | delegated writer |
| T6 | Task metadata UI: convert to task, due date, metric, frequency, tick | delegated writer |
| T7 | Optional app password (privacy criterion) | delegated writer |
| T8 | UI tests, full suite, docs, final commit | delegated writer + parent |

## Acceptance criteria

- The nine toolbar actions exist, in order, and each one does something real
  (except `IA / Magia`, which reports honestly that no provider is configured).
- A selected node shows a blue rounded outline and a blue `+` button below it.
- Clicking `+` adds a child that keeps the branch colour.
- A leaf can become a task with a due date, a metric and a frequency, and it
  can be ticked off; the state survives a reload.
- The importer keeps `type`, `frequency`, `checked`, `selected` and the rest;
  `Mi vida` opens with `Fisica` selected.
- `Mi Vida` is seeded when the database has no maps.
- The whole suite stays green with coverage >= 90%.

## Applicable checks

```bash
.venv/bin/python -m pytest
.venv/bin/python -m pytest --no-cov
node --check app/static/js/editor.js
```

## Progress

- 2026-12-26: audit of the current implementation against the specification
  finished. Present: branch palette, the tree with its original typos, the
  balanced two-sided layout, the junction circles, the type scale. Missing:
  the floating toolbar, the selection outline, the `+` button, all the task
  metadata, the importer metadata and the pre-selection.
