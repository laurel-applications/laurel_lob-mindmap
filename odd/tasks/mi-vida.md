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

## Iteration 8 - the bug report of the live map

The user sent a report of the map as it was drawn: the connectors crossed the
words (a strikethrough effect everywhere), the branches piled up on one point,
the junk of the manual tests was still in the map and the typography had no
contrast.

### The bugs behind the report

1. **The label offset was thrown away.** Every `tspan` of a label carried
   `x="0"`, and a tspan with its own `x` starts a new text chunk: the label
   was drawn at the origin of the node, ON its junction circle. The circle
   looked like it was eating the first letter.
2. **The box of a label was an estimate.** `estimateWidth` guessed the width
   from the number of characters, so a connector aimed at that guess ended in
   the middle of a word. The label is now measured with `getBBox()`.
3. **The direction of a label was undefined.** The nodes of a map imported
   before the branches could be moved have no `side`, so the client could not
   tell which way the label had to grow: the leaves were drawn on the wrong
   side of their circle. The direction now falls back to the position of the
   node against the centre.
4. **The lines left the circle on the same point.** All the children of a
   branch left the junction circle at the same height and looked like a knot.
   Every line leaves at its own height now, so they fan out.
5. **The dark mode drew a frame around every label.** The rule
   `[data-theme="dark"] .node rect` gave a fill and a stroke to every rect of
   a node, including the invisible grab area and the new pill.
6. **An undo wiped the task metadata.** The tree that the client sends back
   did not carry the due date, the metric, the note or the frequency of a
   node, so an undo of anything else erased them all.

### The fixes

- [x] The `tspan`s of a label start at the anchor of the label.
- [x] The label is measured with `getBBox()`; the grab area, the pill, the
      outline and the connectors all use the real box.
- [x] An opaque pill behind every label, in the colour of the canvas: the
      lines pass under the text, never through it.
- [x] The direction of a label falls back to the position of the node.
- [x] Every connector leaves the junction circle at its own height.
- [x] The grab area and the pill stay invisible in the dark mode.
- [x] The tree that travels to the server carries the task metadata.
- [x] More air between the nodes (`V_GAP` 20 -> 30) and a type scale with
      real contrast (24 / 16 / 13 px).
- [x] The four notes of `Mental` are four leaves of their own, as in the
      specification, instead of one block of text.
- [x] The junk of the manual tests is out of the live map (`New idea`,
      `sdffsd`) and `Harold idea` carries its name again.

### Verified

| Check | Result |
| --- | --- |
| Connectors crossing a label | **0** (sampled along every path) |
| Labels overlapping their junction circle | **0** |
| UI tests | 32 passed |
| Full suite | 229 passed, coverage 97.48% |

## Iteration 9 - the two changes asked for the live map

The user asked for two changes: the text editor has to appear **on top of the
node** instead of in a separate box, and the node arrangement has to be
**manual**: every node stays where the user puts it, with no automatic
repositioning.

### What changed

- [x] The inline editor is an invisible overlay with the same font, size,
      weight, colour and alignment as the label. It is positioned from the
      measured label box plus the node position inside the viewport, so it
      covers the SVG text exactly; the label is hidden while editing.
- [x] The inline editor regression test checks the overlay alignment against
      the real label box for every text anchor (`start`, `middle`, `end`).
- [x] Every node is pinned after an import (`pin_every_node`), and every new
      node is positioned once and pinned immediately (`_pin_new_node`).
- [x] Dragging a node saves its position with `pinned=true`; crossing the
      centre changes `side` without releasing the pin or re-balancing.
- [x] `Auto-arrange` is gone from the UI and its handler is gone from the
      client bundle. The backend layout endpoint remains for API callers.
- [x] The label direction and the dragging maths are position-first, so a
      manually placed node keeps its side even when it has no stored `side`.
- [x] The live `Mi vida` map (48 nodes) was pinned with the bulk positions
      endpoint; the LAN server was restarted and the live editor was checked
      visually (`/tmp/opencode/edit.png`).

### Verified

| Check | Result |
| --- | --- |
| Inline editor alignment | exact overlay on `Fisica` at 150 % zoom |
| `node --check app/static/js/editor.js` | passed |
| UI regression test for the overlay | passed |
| Full suite | 234 passed, coverage 97.24% |
| LAN server | `http://192.168.20.30:5000/maps/1` → `200` |
| Live map | 48 nodes, all pinned, `Fisica` selected |
