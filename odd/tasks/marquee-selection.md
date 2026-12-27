# Feature: Box selection, group dragging and live connectors

## Objective

Add a marquee ("box") selection to the mind map editor: drawing a rectangle on
the empty canvas selects every node inside it, and dragging any selected node
moves the whole selection in the direction of the pointer. In addition, every
connector touching a moving node (incoming, outgoing and cross relations) must
follow the pointer in real time, without waiting for the drop or a reload.

## Problem

- There is no way to select more than one node with a rectangle. Selection is
  click / Shift-click only, and dragging a node resets a multi-selection.
- `refreshEdgesFor` asks for the edge of the parent instead of the incoming
  edge of the moved node (`updateEdgeForChild(node.parent_id)`), so the line
  from the parent to a dragged branch stays frozen until the reload. Cross
  relations that point to the moved node are not refreshed either.

## Scope

### In scope

- A `Select box` toggle in the Layout section plus `Shift + drag` as a
  temporary shortcut on empty canvas.
- A visible selection rectangle over the canvas while dragging; nodes whose
  visual box intersects the rectangle become the new selection.
- Multi-selection rendering: every selected node uses the existing blue
  rounded outline; the floating toolbar hides while no single active node is
  chosen.
- Dragging any selected node moves every selected node by the same world
  delta, preserving relative offsets, and persists every moved node as
  `pinned=true` in one bulk request.
- Real-time refresh of every edge touching a moving node: incoming parent
  edge, outgoing child edges, relation owned by the node and relations whose
  target is the node.
- Regression tests in `tests/ui/test_editor.py`, README and task doc updates.

### Out of scope

- Multi-node operations other than moving (delete, colour, reparent, toolbar
  actions).
- Moving selections across the centre side-change logic (group drag is a free
  translation, not a re-balance).
- Server schema or API changes.

## Constraints

- No frontend build step: Jinja + vanilla JS + SVG.
- Manual arrangement stays: every moved node is pinned; no layout runs.
- Works with mouse and touch (the toolbar toggle is the touch entry point;
  `Shift + drag` is the desktop shortcut).
- Existing single-node drag, double-click editing, pan and pinch stay intact.

## Authorized scope

- Source under `app/`, `tests/`, `odd/`, `README.md`.
- Local work-unit commit on the current branch. No push, no PR.

## TDD

- Mode: enabled, inherited from `odd/tasks/mindmap-clone.md`.
- Test runner: `.venv/bin/python -m pytest`.

## Task list

| ID | Task | Route |
| --- | --- | --- |
| T1 | UI regression tests (RED): marquee selects nodes, group drag moves all selected, incoming/outgoing/relation edges follow during drag | direct inline |
| T2 | Selection box overlay, toggle/Shift gesture, hit test and multi-selection state | direct inline |
| T3 | Group drag preserving selection, relative offsets and pinned persistence | direct inline |
| T4 | Fix `refreshEdgesFor` for incoming, outgoing and relation edges | direct inline |
| T5 | Docs, full suite, visual verification and commit | direct inline |

## Acceptance criteria

- Drawing a box around two nodes selects exactly those nodes and shows the
  existing blue outline on each.
- Dragging one of the selected nodes moves all selected nodes by the same
  delta, leaves unselected nodes untouched, and survives a reload.
- During a drag, the incoming edge, each child edge and every relation touching
  the moved node change before the pointer is released.
- `Select box` active state is visible; `Shift + drag` works without toggling.
- Full suite stays green with coverage >= 90%.

## Applicable checks

```bash
.venv/bin/python -m pytest
node --check app/static/js/editor.js
```

## Progress

- 2026-12-26: exploration found `refreshEdgesFor` used the parent id instead of
  the moved node id, and the node pointerdown resets multi-selection before
  dragging. Implementation started; tests first.
- 2026-12-26: T1 RED confirmed. Four new browser tests in
  `tests/ui/test_editor.py` failed before the implementation:
  `test_a_box_selection_moves_every_selected_node_together`,
  `test_shift_dragging_on_the_empty_canvas_also_selects_with_a_box`,
  `test_the_connectors_follow_a_node_in_real_time` and
  `test_a_relation_line_follows_a_moved_target_in_real_time`.
- 2026-12-26: T2 implemented in `app/templates/editor.html`,
  `app/static/css/app.css` and `app/static/js/editor.js`: `Select box` toggle
  with `aria-pressed`, `Shift + drag` shortcut, visible `#selection-box`
  overlay, intersection hit test against the junction circle and label pill,
  blue outline on every selected node, toolbar hidden without a single active
  node, `Escape` cancels the box and disarms the tool.
- 2026-12-26: T3 implemented: node pointerdown preserves an existing
  multi-selection; dragging a selected node moves every selected node by the
  same world delta, keeps offsets, skips side-change/reparent logic and saves
  all moved nodes as `pinned=true` in one bulk `PATCH`.
- 2026-12-26: T4 implemented: `refreshEdgesFor(id)` now refreshes the moved
  node's incoming edge, its outgoing child edges, its own relation and every
  relation whose target is the moved node.
- 2026-12-26: T1–T4 green. Full browser UI file 38 passed; full suite
  **238 passed**, coverage **97.24%**; `node --check` OK. LAN server restarted
  and headless Chromium screenshot verified the selection rectangle, the
  9 selected nodes with blue outlines, toolbar hidden and status
  `box select`.
- 2026-12-26: T5 docs updated (`README.md`, this document), FS mirror updated;
  local work-unit commit `5dc4822` on `main`.
