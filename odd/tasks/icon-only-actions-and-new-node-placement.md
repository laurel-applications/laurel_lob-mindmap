# Icon-only map actions + new node placement

## Objective

1. The actions of the mind map list become **icon-only buttons** (no text
   label, still accessible through `aria-label` and `title`).
2. Adding a node must **not move or update any other node**: only the new
   node appears, placed to the **right or left of its parent depending on
   the branch side**, with a slight margin, and the user arranges it after.

## Why

The user asked for the list actions to be icons only, and for a new node to
appear next to its parent without disturbing the rest of the map.

Current behaviour that does not comply:

- The list buttons show an icon **and** a text label.
- The optimistic new node in the editor is always placed to the **right and
  below** the parent (`parentPos.x + 270`), even when the parent sits on the
  left branch; the server then places it with the automatic layout, so the
  node visibly **jumps** from one side to the other.
- The server finds the place of the new node by computing the **whole layout**
  of the map (`layout_for_map`), which is exactly the "update everything"
  behaviour the user does not want.

## Scope

### A. Icon-only actions in the map list

- `app/templates/index.html`: the Rename, Duplicate and Delete buttons of
  every row keep only the icon (`<span class="icon" aria-hidden="true">…</span>`).
  The accessible name moves to `aria-label` (`Rename map`, `Duplicate map`,
  `Delete map`) and the `title` stays.
- `app/static/js/maps.js`: the list is re-rendered in JavaScript after a
  rename or a duplicate, so the rows it builds must produce the same
  icon-only buttons with the same `aria-label`s.
- `app/static/css/app.css`: the icon buttons become square-ish (about 34px),
  the icon centred, with hover/focus/disabled states; the row keeps its
  layout in the narrow viewport (190px sidebar / 320px page).
- The create/import buttons of the cards keep their text (they are not list
  actions), but the icons stay.

### B. A new node only touches itself

Shared rule (the server and the browser must agree exactly, otherwise the
node jumps):

- **Side**: the branch the parent belongs to. The root's children go to the
  right; a node on the left branch gets its child on the left. The side is
  resolved from the position relative to the root first, and from the stored
  `side` of the branch as a fallback (same rule as `directionOf` in the
  editor).
- **Horizontal**: `parent.x + side * (NODE_WIDTH + H_GAP + NEW_NODE_MARGIN)`
  with `NODE_WIDTH = 180`, `H_GAP = 90` and a slight extra margin
  (`NEW_NODE_MARGIN = 30`).
- **Vertical**: `parent.y + (number of existing children + 1) * 44`, so the
  new node lands under the parent's existing children instead of on top of
  one.

- `app/services.py`
  - New helpers: `_branch_side(mind_map, parent)` and
    `_new_node_position(mind_map, parent)`.
  - `create_node` / `_pin_new_node`: place the new node with that rule and
    pin it. **Do not** call `layout_for_map` to find its place any more.
  - No other node is written: no `pos_x`, `pos_y`, `pinned`, `side` or
    `y_offset` of an existing node may change when a node is added.
- `app/static/js/editor.js`
  - `optimisticAdd`: place the temporary node with the same rule (side from
    `directionOf(parent)`, the same offsets), so the node does not jump when
    the server answers.

### C. Tests

- `tests/test_services.py`: adding a child leaves every other node exactly
  where it was (`pos_x`, `pos_y`, `pinned`) and the new node lands at the
  expected coordinates: right of a right-branch parent, left of a left-branch
  parent, with the margin.
- `tests/test_api.py`: the same guarantee through the API, and the positions
  payload of the other nodes does not change.
- `tests/ui/test_editor.py`: after adding a child, the other nodes keep their
  screen position (compare the rendered transform before and after) and the
  new node appears on the correct side of its parent.
- `tests/ui/test_maps.py`: the list buttons are icon-only: each row exposes
  `button[aria-label="Rename map"]`, `button[aria-label="Duplicate map"]` and
  `button[aria-label="Delete map"]`, and no row button shows a text label.
  The existing Rename/Delete tests must use the new locators.

## Out of scope

- Moving or reordering the existing nodes automatically.
- Changing the automatic layout used by the import or by "arrange".
- Editing the icon set.

## Constraints

- Keep every existing uncommitted change intact (map management, strike,
  outline, grid, map comments, import positions, comments drawer, duplicate,
  icons). Do not revert, commit, push or touch unrelated work.
- TDD mode: enabled (inherited from `odd/tasks/mindmap-clone.md`): failing
  tests first, then the implementation.
- Test runner: `.venv/bin/python -m pytest`. Baseline: 321 passed, 97.48%.
- Do not restart or kill the live server on port 5000: the parent does it.
- Do not add or remove nodes in the live database during the tests.
- UI copy in English.

## Task list

| ID | Task | Route | State |
| --- | --- | --- | --- |
| T1 | RED tests for the icon-only list actions and for the new node placement | delegated direct | done |
| T2 | Icon-only list buttons (template, JS redraw, CSS) | delegated direct | done |
| T3 | Server placement of a new node (no global layout, side + margin) | delegated direct | done |
| T4 | Browser placement of the optimistic node with the same rule | delegated direct | done |
| T5 | README wording, full suite, syntax checks, evidence in this document | delegated direct | done |

## Acceptance criteria

- The list actions show only an icon, keep an `aria-label` and a `title`, and
  are still clickable and usable with a keyboard.
- Adding a node leaves every other node untouched: same stored position,
  same pinned flag, same rendered position on screen.
- The new node appears on the same side as its branch (right for the right
  side, left for the left side) with a slight margin from the parent, and
  it does not jump once the server answers.
- The root's new children appear on the right.
- All existing tests stay green and the coverage gate (90%) passes.

## Applicable checks

```bash
node --check app/static/js/editor.js
node --check app/static/js/maps.js
.venv/bin/python -m pytest
```

## Progress

- 2026-12-26: requested by the user. Implementation pending.
- 2026-12-27: implemented (TDD, see the evidence below).

## Evidence

### Baseline

```bash
.venv/bin/python -m pytest
```

`321 passed in 79.80s` · `Total coverage: 97.48%`.

### RED (tests written first, before the implementation)

`tests/test_services.py` (5 failures, the rest of the new tests passed
already and stayed as guards):

```
FAILED tests/test_services.py::test_a_new_child_lands_to_the_right_of_a_parent_on_the_right_branch
FAILED tests/test_services.py::test_a_new_child_lands_to_the_left_of_a_parent_on_the_left_branch
FAILED tests/test_services.py::test_a_new_child_lands_under_the_children_the_parent_already_has
FAILED tests/test_services.py::test_the_children_of_the_central_topic_go_to_the_right
FAILED tests/test_services.py::test_a_new_child_follows_the_stored_side_of_its_branch
```

```
E       assert -270.0 == 300.0 ± 3.0e-04      # the old layout balanced the branches
E       comparison failed                     # and put the new child on the left
E       assert -270.0 == -300.0 ± 3.0e-04
```

`tests/test_api.py`:

```
FAILED tests/test_api.py::test_a_new_node_lands_next_to_its_parent_on_the_side_of_its_branch
E       assert -570.0 == -600.0 ± 6.0e-04
```

`tests/ui/test_editor.py` (the browser placed the node at `parent + 270`):

```
FAILED tests/ui/test_editor.py::test_a_new_child_lands_on_the_side_of_its_branch
E       assert 540 == 570 ± 5.7e-04
FAILED tests/ui/test_editor.py::test_a_new_child_of_a_left_branch_lands_on_the_left
E       assert -670 == -700 ± 7.0e-04
```

`tests/ui/test_maps.py` (the icon-only buttons did not exist yet):

```
FAILED tests/ui/test_maps.py::test_the_row_actions_are_icon_only_buttons
FAILED tests/ui/test_maps.py::test_the_rows_drawn_by_javascript_are_icon_only_too
TimeoutError: Locator.click: Timeout 8000ms exceeded.
  - waiting for locator("li:has(a[href=\"/maps/5\"])").locator("button[aria-label=\"Duplicate map\"]")
```

### GREEN

```bash
node --check app/static/js/editor.js   # ok
node --check app/static/js/maps.js     # ok
.venv/bin/python -m pytest
```

`338 passed in 70.17s` · `Total coverage: 97.67%` (baseline 321 / 97.48%).

## Deviations

1. **The side is resolved from the position first.** The plan says "the side
   is resolved from the position relative to the root first, and from the
   stored `side` of the branch as a fallback", while the server bullet of the
   brief describes the stored `side` first. The position wins, because that is
   the rule the browser already implements in `directionOf()`, and the node
   must not jump when the server answers. The stored side of the branch is
   the fallback, used when the parent sits on the axis of the central topic.
2. **The fixture of the UI tests moved one branch to the left.**
   `tests/ui/conftest.py::simple_map` creates the two branches through the
   API, and a new child of the central topic always lands on its right: the
   two branches would sit on the same side and the box selection test would
   catch the third node. The fixture now moves "Branch B" to the left of the
   central topic, the way a user drags it, so the map has a branch on each
   side and every existing test keeps its meaning.
3. **The automatic layout no longer places a new node.** `create_node` used
   to ask `layout_for_map` for the place of the new node, which laid the
   whole map out again. It now computes the place from the parent alone
   (`_branch_side` + `_new_node_position`) and writes only the new node. The
   automatic layout still runs for the first paint of an imported map
   (`pin_every_node`) and for the explicit `POST /api/maps/<id>/relayout`.
4. **The stored position of the parent decides the place of the new node.**
   The browser uses the position it renders (the computed one) and the server
   the stored one (`pos_x` / `pos_y`). The two agree for every node that is
   pinned, and every node except the central topic is pinned as soon as it
   is created; the central topic sits at the origin in both.
- 2026-12-26: parent verification (independent run + live server):
  - Full suite: **338 passed**, coverage **97.67%** (baseline 321 / 97.48%).
    `node --check` OK for `editor.js` and `maps.js`.
  - Live server restarted (pid 283390).
  - The live index shows **icon-only** row actions: no `>Rename<`,
    `>Duplicate<` or `>Delete<` text anywhere in the rows, and the three
    `aria-label`s ("Rename map", "Duplicate map", "Delete map") per row.
  - Live placement check on a scratch map (created and deleted afterwards):
    a child of the central topic lands at **(300, 44)** (right + margin), a
    child of a node moved to the left branch lands at **(-700, 44)** (left),
    the central topic stays at **(0, 0)** and **no other node changes its
    stored position** (the diff of every node before/after was empty).
  - The live database was left with the maps the user owns (4 and 5).
