# Comments drawer + delete confirmation

## Objective

1. Deleting a comment must ask for confirmation first.
2. The comments must leave the existing right toolbar and live in their own
   **hidden drawer on the right**, opened by a button, so the toolbar does not
   have to be scrolled to reach them.

## Why

The user asked for a confirmation before deleting a comment, and for the
comments to live in a collapsible right-hand bar with a button to open it,
instead of making the existing sidebar scroll.

## Scope

- `app/templates/editor.html`
  - Move the comments section out of `<aside class="toolbar">` into a new
    sibling `<aside class="comments-drawer" id="comments-drawer" hidden>` at
    the end of `<main class="editor">`.
  - Keep the ids the code and the tests already use: `comments-section`
    (now the drawer container), `comment-form`, `comment-input`,
    `btn-add-comment`, `comment-status`, `comment-empty`, `comment-list`.
  - Add a header inside the drawer with the title and a close button
    (`#btn-close-comments`).
  - Add a toggle handle at the far right of the editor:
    `<button id="btn-toggle-comments" class="comments-tab" aria-expanded="false"
     aria-controls="comments-drawer">` with a count badge
    (`#comment-count`).
- `app/static/css/app.css`
  - `.comments-drawer`: a flex column (`order: 3`) after the toolbar, 300px
    wide, own scroll (`overflow-y: auto`), left border, themed background.
    `[hidden] { display: none; }`.
  - `.comments-tab`: a narrow full-height strip at the far right
    (`order: 4`), vertical label, count badge, active state.
  - Narrow viewport (<= 760px): the drawer becomes an overlay on the right
    (`position: absolute`, `width: min(300px, 86vw)`, above the toolbar) so
    the canvas keeps its room; the strip gets thinner.
  - Dark theme must keep working (use the CSS variables).
- `app/static/js/editor.js`
  - `setCommentsOpen(open)`: shows/hides the drawer, syncs `aria-expanded`
    and the active state of the toggle button.
  - The drawer starts closed; the toggle and the close button both work.
  - Escape closes the drawer when the focus is not inside a text field.
  - `deleteComment(id)`: ask `window.confirm(...)` first (same wording style
    as the rest of the app) and do nothing when the user dismisses it.
  - The count badge shows how many comments the map has.
  - The existing typing guard (input/textarea/select/contenteditable) must
    keep working for the comment textarea.
- Tests: `tests/ui/test_comments.py` (and `tests/ui/test_editor.py` if it
  touches the layout).
- Docs: README wording (comments live in their own drawer).

## Out of scope

- Editing a comment after creation.
- Persisting the open/closed state of the drawer between reloads (it always
  starts closed).
- Any change to the comment API or the database.

## Constraints

- Keep every existing uncommitted change (map management, strike, outline,
  grid, map comments, import positions) intact. Do not revert, commit, push
  or touch unrelated work.
- TDD mode: enabled (inherited from `odd/tasks/mindmap-clone.md`): write the
  failing tests first, observe RED, then implement.
- Test runner: `.venv/bin/python -m pytest`. Baseline: 298 passed, 97.42%.
- Do not restart or kill the live server on port 5000: the parent does it.
- UI copy in English, consistent with the app.

## Task list

| ID | Task | Route |
| --- | --- | --- |
| T1 | RED tests: drawer hidden by default, toggle opens it, confirmation on delete | delegated direct |
| T2 | Move the comments UI into the drawer, add the toggle handle and the styles | delegated direct |
| T3 | Delete confirmation + count badge + Escape handling | delegated direct |
| T4 | README wording, full suite, syntax checks, evidence in this document | delegated direct |

## Acceptance criteria

- The right toolbar no longer contains the comments section (no extra
  scrolling there).
- A visible handle at the far right opens the comments drawer; the drawer
  shows the form, the list and the empty state; the close button and Escape
  close it again.
- The drawer sits to the right of the canvas and never overlaps it on a wide
  viewport; on a narrow viewport it overlays instead of squeezing the canvas.
- Deleting a comment asks for confirmation: dismissing keeps the comment,
  accepting removes it.
- The handle shows how many comments the map has.
- Existing comment behaviour (add, persist after reload, per-map isolation,
  keyboard guard) stays green.
- All existing tests stay green and the coverage gate (90%) passes.

## Applicable checks

```bash
node --check app/static/js/editor.js
node --check app/static/js/maps.js
.venv/bin/python -m pytest
```

## Progress

- 2026-12-26: requested by the user right after the map-comments feature.
  Implementation pending.
- 2026-12-26: TDD RED observed before the implementation:
  - `tests/ui/test_comments.py` rewritten with the drawer expectations
    (14 tests: drawer hidden by default, handle opens/closes it, comments
    outside the toolbar, drawer to the right of the canvas, Escape, count
    badge, confirmation on delete, narrow viewport).
  - `.venv/bin/python -m pytest tests/ui/test_comments.py --no-cov -q`
    -> **13 failed**. The failures were the missing drawer
    (`AssertionError: assert 0 == 1` for `#comments-drawer`) and the missing
    handle (`Page.click: Timeout 8000ms exceeded ... waiting for locator
    ("#btn-toggle-comments")`).
- 2026-12-26: implementation completed:
  - `app/templates/editor.html`: the comments section left
    `<aside class="toolbar">`; a new `<aside class="comments-drawer"
    id="comments-drawer" hidden aria-label="Map comments">` is the last child
    of `<main class="editor">`, with the header (`#comments-heading`,
    `#btn-close-comments`), the form, the status line, the empty state and the
    list. The panel keeps the id `comments-section` (the drawer holds the
    drawer id, the inner panel keeps the old one so every existing selector
    still resolves). The handle `<button class="comments-tab"
    id="btn-toggle-comments" aria-expanded="false"
    aria-controls="comments-drawer">` carries the badge `#comment-count`.
  - `app/static/css/app.css`: `.comments-drawer` (flex column, `order: 3`,
    `flex: 0 0 300px`, own scroll, left border, themed background,
    `[hidden] { display: none; }`), `.comments-tab` (`order: 4`,
    `flex: 0 0 42px`, vertical label, badge, `active` state, focus ring),
    `.comments-section[hidden] { display: none; }`, `.editor { position:
    relative; }` and the narrow rules (<= 760px: the drawer overlays the
    canvas with `position: absolute; right: 0; width: min(300px, 86vw)`,
    the strip gets thinner). Print hides both.
  - `app/static/js/editor.js`: `setCommentsOpen(open)` / `isCommentsOpen()`,
    `updateCommentCount()` (called from `renderComments`), the toggle and
    close buttons, `Escape` closes the drawer (after the typing guard, so the
    comment textarea keeps it open) and `deleteComment(id)` asks
    `window.confirm("Delete this comment?")` before sending the request.
  - `README.md`: the Map comments row describes the drawer, the handle, the
    badge, the `Esc`/`×` close and the delete confirmation.
- 2026-12-26: verification evidence:
  - `node --check app/static/js/editor.js` -> OK.
  - `node --check app/static/js/maps.js` -> OK.
  - `.venv/bin/python -m pytest tests/ui/test_comments.py --no-cov -q`
    -> **14 passed**.
  - `.venv/bin/python -m pytest` -> **308 passed**, coverage **97.42%**
    (gate 90%; baseline was 298 passed / 97.42%).
  - Visual check with a throwaway Playwright script (screenshots in
    `/tmp/opencode`): wide viewport -> canvas 0-922, toolbar 922-1158,
    drawer 1158-1458 (300px), handle 1458-1500 (42px); narrow viewport
    (620px) -> the canvas keeps its 398px and the drawer overlays it from
    320 to 620. Light and dark themes both look right.
- 2026-12-26: the live server on port 5000 (pid 222982) was left untouched.
  It still needs a restart by the parent: Jinja caches the template in
  production mode, and the static assets are cached by the browser.
- 2026-12-26: parent verification: live server restarted (pid 257098) and
  the editor page checked over HTTP: `#comments-drawer`, `#btn-toggle-comments`,
  `#btn-close-comments` and `#comment-count` are served, and
  `GET /api/maps/3/comments` answers 200. Full suite: **321 passed**
  (308 + the duplicate/icon work + the node-count test), coverage 97.48%.
