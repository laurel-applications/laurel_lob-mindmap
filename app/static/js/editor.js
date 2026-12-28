(function () {
  "use strict";

  var SVG_NS = "http://www.w3.org/2000/svg";
  var NODE_W = 180;
  var NODE_H = 56;
  var MIN_ZOOM = 0.15;
  var MAX_ZOOM = 4;
  var NEUTRAL_EDGE = "#94a3b8";

  /* Mind map drawing rules */
  var CIRCLE_R = 5.5;          // junction circle radius
  var CIRCLE_GAP = 8;          // space between the circle and the label
  var JUNCTION_WIDTH = 3;
  var ROOT_FONT = 24;
  var BRANCH_FONT = 16;
  var LEAF_FONT = 13;
  var ROOT_TEXT_COLOR = "#333333";
  var BRANCH_TEXT_COLOR = "#333333";
  var LEAF_TEXT_COLOR = "#4A4A4A";

  /* Where a new child of a node lands: the width of a node, the gap of the
     layout and a little extra margin, and a vertical step under the children
     the parent already has. The server applies the same rule, so the node
     never jumps when the answer arrives. */
  var NEW_NODE_DX = 300;
  var NEW_NODE_DY = 44;

  var root = document.getElementById("editor");
  if (!root) { return; }
  var MAP_ID = parseInt(root.getAttribute("data-map-id"), 10);

  var svg = document.getElementById("canvas");
  var viewport = document.getElementById("viewport");
  var layerEdges = document.getElementById("layer-edges");
  var layerNodes = document.getElementById("layer-nodes");
  var editorInput = document.getElementById("node-editor");
  var statusEl = document.getElementById("status");
  var mapTitleEl = document.getElementById("map-title");
  var canvasWrap = document.getElementById("canvas-wrap");
  var nodeToolbar = document.getElementById("node-toolbar");
  var nodePanel = document.getElementById("node-panel");
  var layerRelations = document.getElementById("layer-relations");
  var selectionBox = document.getElementById("selection-box");
  var commentList = document.getElementById("comment-list");
  var commentEmpty = document.getElementById("comment-empty");
  var commentForm = document.getElementById("comment-form");
  var commentInput = document.getElementById("comment-input");
  var commentStatus = document.getElementById("comment-status");
  var commentsDrawer = document.getElementById("comments-drawer");
  var commentsPanel = document.getElementById("comments-section");
  var commentsToggle = document.getElementById("btn-toggle-comments");
  var commentsClose = document.getElementById("btn-close-comments");
  var commentCount = document.getElementById("comment-count");

  var state = {
    map: null,
    nodes: new Map(),      // id -> node data
    positions: new Map(),  // id -> {x, y}
    children: new Map(),   // parentId -> [childId]
    info: new Map(),       // id -> drawing info (level, direction, width...)
    dom: new Map(),        // id -> {g, rect, text, badge, last}
    edges: new Map(),      // childId -> path element
    relations: new Map(),  // id -> path element (cross links)
    comments: [],          // map comments, newest first
    selected: new Set(),
    activeId: null,        // the node the floating toolbar belongs to
    boxSelect: false,      // the Select box tool is armed
    preselected: false,    // the server told us which node comes selected
    draggingId: null,
    pointerNodeId: null,
    lastPointerDownAt: 0,
    hint: "",
    viewport: { x: 0, y: 0, z: 1 },
    viewportLoaded: false,
    undo: [],
    redo: []
  };

  var drag = null;
  var pan = null;
  var pointers = new Map();
  var pinch = null;
  var marquee = null;
  var saveTimer = null;

  /* ------------------------------------------------------------------ */
  /* helpers                                                            */
  /* ------------------------------------------------------------------ */

  function api(method, url, body) {
    var opts = { method: method, headers: { "Content-Type": "application/json" } };
    if (body !== undefined) { opts.body = JSON.stringify(body); }
    return fetch(url, opts).then(function (res) {
      if (!res.ok) {
        return res.text().then(function (text) {
          var message = text;
          try { message = JSON.parse(text).error || text; } catch (e) { /* keep text */ }
          throw new Error(message || res.statusText);
        });
      }
      var type = res.headers.get("content-type") || "";
      if (type.indexOf("application/json") === -1) { return res.text(); }
      return res.json();
    });
  }

  function svgEl(tag, attrs) {
    var element = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (key) { element.setAttribute(key, attrs[key]); });
    }
    return element;
  }

  function clamp(value, low, high) { return Math.min(high, Math.max(low, value)); }

  /* ------------------------------------------------------------------ */
  /* theme                                                              */
  /* ------------------------------------------------------------------ */

  var THEME_KEY = "mindmap-theme";
  var GRID_KEY = "mindmap-grid";

  function currentGrid() {
    return svg.classList.contains("grid");
  }

  function setGrid(on) {
    on = !!on;
    svg.classList.toggle("grid", on);
    try { localStorage.setItem(GRID_KEY, on ? "on" : "off"); } catch (e) { /* private mode */ }
    var button = document.getElementById("btn-grid");
    if (button) {
      button.classList.toggle("active", on);
      button.setAttribute("aria-pressed", on ? "true" : "false");
    }
  }

  function storedGrid() {
    try { return localStorage.getItem(GRID_KEY) === "on"; } catch (e) { return false; }
  }

  function currentTheme() {
    return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
  }

  function setTheme(theme) {
    if (theme === "dark") {
      document.documentElement.setAttribute("data-theme", "dark");
    } else {
      document.documentElement.removeAttribute("data-theme");
    }
    try { localStorage.setItem(THEME_KEY, theme); } catch (e) { /* private mode */ }
    var button = document.getElementById("btn-theme");
    if (button) {
      button.textContent = theme === "dark" ? "Light" : "Dark";
      button.classList.toggle("active", theme === "dark");
    }
  }

  function setStatus(message) { if (statusEl) { statusEl.textContent = message; } }

  /* ------------------------------------------------------------------ */
  /* map comments                                                       */
  /* ------------------------------------------------------------------ */

  function formatCommentDate(value) {
    if (!value) { return ""; }
    var text = String(value).trim();
    if (!text) { return ""; }
    // The server stores naive UTC timestamps: mark them as UTC so the browser
    // renders them in the local timezone.
    if (!/([zZ]|[+-]\d\d:?\d\d)$/.test(text)) { text += "Z"; }
    var date = new Date(text);
    if (isNaN(date.getTime())) { return String(value); }
    try {
      return new Intl.DateTimeFormat(undefined, {
        year: "numeric", month: "short", day: "numeric",
        hour: "2-digit", minute: "2-digit"
      }).format(date);
    } catch (e) {
      return date.toLocaleString();
    }
  }

  function setCommentStatus(message, isError) {
    if (!commentStatus) { return; }
    commentStatus.textContent = message || "";
    commentStatus.classList.toggle("error", !!isError);
  }

  /* The drawer lives on its own, on the right of the editor: it starts
     closed and the handle on the far right opens it. */
  function isCommentsOpen() {
    return !!(commentsDrawer && !commentsDrawer.hidden);
  }

  function setCommentsOpen(open) {
    open = !!open;
    if (commentsDrawer) { commentsDrawer.hidden = !open; }
    if (commentsPanel) { commentsPanel.hidden = !open; }
    if (commentsToggle) {
      commentsToggle.setAttribute("aria-expanded", open ? "true" : "false");
      commentsToggle.classList.toggle("active", open);
    }
  }

  function updateCommentCount() {
    if (!commentCount) { return; }
    var count = (state.comments || []).length;
    commentCount.textContent = String(count);
    commentCount.setAttribute("title", count === 1 ? "1 comment" : count + " comments");
  }

  function renderComments() {
    if (!commentList) { return; }
    while (commentList.firstChild) { commentList.removeChild(commentList.firstChild); }
    var comments = state.comments || [];
    if (commentEmpty) { commentEmpty.hidden = comments.length > 0; }
    updateCommentCount();
    comments.forEach(function (comment) {
      var item = document.createElement("li");
      item.className = "comment-item";
      item.setAttribute("data-comment-id", String(comment.id));
      var text = document.createElement("p");
      text.className = "comment-text";
      text.textContent = comment.description;
      var meta = document.createElement("div");
      meta.className = "comment-meta";
      var time = document.createElement("time");
      time.className = "comment-time";
      if (comment.created_at) { time.setAttribute("datetime", comment.created_at); }
      time.textContent = formatCommentDate(comment.created_at);
      var remove = document.createElement("button");
      remove.type = "button";
      remove.className = "comment-delete";
      remove.setAttribute("aria-label", "Delete comment");
      remove.title = "Delete comment";
      remove.textContent = "Delete";
      remove.addEventListener("click", function () { deleteComment(comment.id); });
      meta.appendChild(time);
      meta.appendChild(remove);
      item.appendChild(text);
      item.appendChild(meta);
      commentList.appendChild(item);
    });
  }

  function submitComment(event) {
    if (event) { event.preventDefault(); }
    if (!commentInput) { return; }
    var description = commentInput.value.trim();
    if (!description) {
      setCommentStatus("Write a short reminder first.", true);
      return;
    }
    setCommentStatus("Saving…", false);
    api("POST", "/api/maps/" + MAP_ID + "/comments", { description: description })
      .then(function (payload) {
        applyServerState(payload);
        commentInput.value = "";
        setCommentStatus("Comment added", false);
      })
      .catch(function (err) { setCommentStatus(err.message, true); });
  }

  function deleteComment(commentId) {
    // Deleting a comment cannot be undone: ask first.
    if (!window.confirm("Delete this comment?")) { return; }
    setCommentStatus("Deleting…", false);
    api("DELETE", "/api/maps/" + MAP_ID + "/comments/" + commentId)
      .then(function (payload) {
        applyServerState(payload);
        setCommentStatus("Comment deleted", false);
      })
      .catch(function (err) { setCommentStatus(err.message, true); });
  }

  if (commentForm) { commentForm.addEventListener("submit", submitComment); }
  if (commentsToggle) {
    commentsToggle.addEventListener("click", function () { setCommentsOpen(!isCommentsOpen()); });
  }
  if (commentsClose) {
    commentsClose.addEventListener("click", function () { setCommentsOpen(false); });
  }

  var renamePending = false;

  function renameMap() {
    if (renamePending) { return; }
    var current = (state.map && state.map.title) || (mapTitleEl ? mapTitleEl.textContent : "");
    var response = window.prompt("Map title", current);
    if (response === null) { return; }
    var title = response.trim();
    if (!title || title === String(current).trim()) { return; }
    renamePending = true;
    api("PATCH", "/api/maps/" + MAP_ID, { title: title })
      .then(function (payload) {
        var saved = (payload && payload.title) || title;
        if (state.map) { state.map.title = saved; }
        if (mapTitleEl) { mapTitleEl.textContent = saved; }
        document.title = saved + " · Mind Map";
        // The map title is not an undoable tree change: keep the snapshots on
        // the new name so an undo never renames the map back.
        state.undo.forEach(function (snap) { if (snap) { snap.title = saved; } });
        state.redo.forEach(function (snap) { if (snap) { snap.title = saved; } });
        setStatus("Map renamed");
      })
      .catch(function (err) { setStatus(err.message); })
      .then(function () { renamePending = false; });
  }

  function updateStatus() {
    if (!statusEl) { return; }
    var parts = [state.nodes.size + " nodes", "zoom " + Math.round(state.viewport.z * 100) + "%"];
    var pinned = 0;
    state.nodes.forEach(function (node) { if (node.pinned) { pinned++; } });
    if (pinned) { parts.push(pinned + " pinned"); }
    if (state.selected.size) { parts.push(state.selected.size + " selected"); }
    if (state.boxSelect) { parts.push("box select"); }
    if (state.undo.length) { parts.push("undo " + state.undo.length); }
    if (state.hint) { parts.push(state.hint); }
    statusEl.textContent = parts.join("  ·  ");
  }

  /* ------------------------------------------------------------------ */
  /* tree helpers                                                       */
  /* ------------------------------------------------------------------ */

  function childrenOf(id) { return state.children.get(id) || []; }

  function rootNode() {
    var found = null;
    state.nodes.forEach(function (node) {
      if (node.parent_id === null || node.parent_id === undefined) { found = node; }
    });
    return found;
  }

  function descendantIds(id) {
    var out = [];
    var stack = childrenOf(id).slice();
    while (stack.length) {
      var current = stack.pop();
      out.push(current);
      childrenOf(current).forEach(function (child) { stack.push(child); });
    }
    return out;
  }

  function buildTree() {
    var root = rootNode();
    if (!root) { return null; }
    function build(node) {
      return {
        text: node.text,
        color: node.color,
        text_color: node.text_color,
        edge_color: node.edge_color,
        collapsed: !!node.collapsed,
        pos_x: node.pos_x || 0,
        pos_y: node.pos_y || 0,
        pinned: !!node.pinned,
        // The side and the vertical offset are part of the placement: an
        // undo must not lose them.
        side: node.side === undefined || node.side === null ? 0 : node.side,
        y_offset: node.y_offset || 0,
        sort_order: node.sort_order || 0,
        // The task metadata travels with the tree: an undo must not wipe the
        // due date, the metric or the note of a node.
        type: node.type || "node",
        checked: !!node.checked,
        due_date: node.due_date || "",
        metric: node.metric || "",
        frequency: node.frequency || "",
        selected: !!node.selected,
        note: node.note || "",
        url: node.url || "",
        attachment: node.attachment || "",
        image: node.image || "",
        font_size: node.font_size || 0,
        font_weight: node.font_weight || 0,
        relation_to: node.relation_to === undefined ? null : node.relation_to,
        relation_label: node.relation_label || "",
        children: childrenOf(node.id).map(function (childId) {
          return build(state.nodes.get(childId));
        })
      };
    }
    return build(root);
  }

  function snapshot() {
    return { title: (state.map && state.map.title) || "Untitled map", tree: buildTree() };
  }

  function pushHistory() {
    state.undo.push(snapshot());
    if (state.undo.length > 60) { state.undo.shift(); }
    state.redo.length = 0;
  }

  function buildChildrenIndex() {
    var index = new Map();
    state.nodes.forEach(function (node) {
      var key = (node.parent_id === null || node.parent_id === undefined) ? "root" : node.parent_id;
      if (!index.has(key)) { index.set(key, []); }
      index.get(key).push(node.id);
    });
    index.forEach(function (list) {
      list.sort(function (a, b) {
        var na = state.nodes.get(a);
        var nb = state.nodes.get(b);
        return ((na && na.sort_order) || 0) - ((nb && nb.sort_order) || 0) || a - b;
      });
    });
    return index;
  }

  /* ------------------------------------------------------------------ */
  /* rendering (keyed: elements are reused, never rebuilt)               */
  /* ------------------------------------------------------------------ */

  function nodeTransform(pos) {
    return "translate(" + pos.x + "," + pos.y + ")";
  }

  // Moving a node through the CSS transform property keeps the change inside
  // the compositor: no style recalculation for the rest of the canvas.
  function applyNodeTransform(entry, pos) {
    var transform = nodeTransform(pos);
    if (entry.last.transform === transform) { return; }
    entry.last.transform = transform;
    entry.g.style.transform = "translate(" + pos.x + "px," + pos.y + "px)";
  }

  function fontSizeFor(level) {
    if (level === 0) { return ROOT_FONT; }
    if (level === 1) { return BRANCH_FONT; }
    return LEAF_FONT;
  }

  function textColorFor(level) {
    if (level === 0) { return ROOT_TEXT_COLOR; }
    if (level === 1) { return BRANCH_TEXT_COLOR; }
    return LEAF_TEXT_COLOR;
  }

  function estimateWidth(text, size) {
    var longest = 0;
    String(text || "").split("\n").forEach(function (line) {
      if (line.length > longest) { longest = line.length; }
    });
    return longest * size * 0.52;
  }

  // The real box of the rendered label. The estimate above is only a
  // fallback: a connector that ends in the middle of a word draws a line
  // through the text.
  function measureLabel(entry) {
    if (!entry.text.getBBox) { return { x: 0, y: 0, width: 0, height: 0 }; }
    var box;
    try {
      box = entry.text.getBBox();
    } catch (error) {
      return { x: 0, y: 0, width: 0, height: 0 };
    }
    return { x: box.x, y: box.y, width: box.width, height: box.height };
  }

  function levelOf(node) {
    var level = 0;
    var current = node;
    while (current && (current.parent_id !== null && current.parent_id !== undefined)) {
      level++;
      current = state.nodes.get(current.parent_id);
    }
    return level;
  }

  function directionOf(node) {
    // The arrangement is manual: where the node sits decides which way its
    // label grows. The stored side is only the fallback for a node that has
    // no position yet.
    var root = rootNode();
    var pos = state.positions.get(node.id);
    var rootPos = root ? state.positions.get(root.id) : null;
    if (pos && rootPos && Math.abs(pos.x - rootPos.x) > 1) {
      return pos.x < rootPos.x ? -1 : 1;
    }
    var current = node;
    while (current) {
      if (current.parent_id === null || current.parent_id === undefined) { break; }
      if (current.side) { return current.side; }
      current = state.nodes.get(current.parent_id);
    }
    return 1;
  }

  function nodeInfo(node) {
    var level = levelOf(node);
    var hasChildren = (state.children.get(node.id) || []).length > 0;
    var size = node.font_size > 0 ? node.font_size : fontSizeFor(level);
    var lines = String(node.text || "").split("\n").length;
    return {
      level: level,
      isRoot: level === 0,
      dir: directionOf(node),
      hasChildren: hasChildren,
      size: size,
      lines: lines,
      // 0 means "the weight of the level".
      weight: node.font_weight > 0 ? node.font_weight : (level === 0 ? 700 : (level === 1 ? 600 : 400)),
      width: estimateWidth(node.text || "", size),
      color: node.color || NEUTRAL_EDGE,
      multiline: String(node.text || "").indexOf("\n") !== -1
    };
  }

  function createNodeElement(node) {
    var group = svgEl("g", { "class": "node", "data-id": String(node.id) });
    var title = svgEl("title");
    title.textContent = node.text;
    var circle = svgEl("circle", {
      "cx": 0, "cy": 0, "r": CIRCLE_R, "fill": "#ffffff", "stroke-width": JUNCTION_WIDTH
    });
    var text = svgEl("text", {
      "dominant-baseline": "middle",
      "font-family": "Helvetica Neue, Helvetica, Arial, sans-serif"
    });
    // An invisible area makes the whole label easy to grab, not only the
    // glyphs the pointer happens to land on.
    var hit = svgEl("rect", { "class": "hit", "fill": "transparent", "pointer-events": "all" });
    // The opaque pill behind the label: it keeps the connectors from
    // crossing the text.
    var labelBg = svgEl("rect", { "class": "label-bg", rx: 8, ry: 8, "pointer-events": "none" });
    // The blue rounded outline of the selected node. The nodes have no box of
    // their own, so the outline is an element of its own.
    var selection = svgEl("rect", {
      "class": "selection", "rx": 6, "ry": 6, "fill": "none", "stroke-width": 2.6
    });
    // The blue round button that adds a child under the selected node.
    var addChild = svgEl("g", { "class": "add-child" });
    var addCircle = svgEl("circle", { "cx": 0, "cy": 0, "r": 10, "stroke-width": 2 });
    var addGlyph = svgEl("text", { "text-anchor": "middle", "dominant-baseline": "central" });
    addGlyph.textContent = "+";
    addChild.appendChild(addCircle);
    addChild.appendChild(addGlyph);
    // The tick box of a task.
    var taskCheck = svgEl("g", { "class": "task-check" });
    var checkCircle = svgEl("circle", { "cx": 0, "cy": 0, "r": 6 });
    var checkGlyph = svgEl("path", { "d": "M -3 0 L -1 2.6 L 3.2 -2" });
    taskCheck.appendChild(checkCircle);
    taskCheck.appendChild(checkGlyph);
    // The badges (due date, metric, frequency, note, attachment) and the image.
    var badges = svgEl("g", { "class": "badges" });
    var badgeText = svgEl("text", { "class": "node-badge", "text-anchor": "middle" });
    badges.appendChild(badgeText);
    var badgeTitle = svgEl("title");
    badges.appendChild(badgeTitle);
    var linkBadge = svgEl("g", { "class": "link-badge" });
    var linkGlyph = svgEl("text", { "class": "node-badge", "text-anchor": "middle" });
    linkGlyph.textContent = "🔗";
    linkBadge.appendChild(linkGlyph);
    var image = svgEl("image", {
      "class": "node-image", "width": 64, "height": 40, "preserveAspectRatio": "xMidYMid meet"
    });
    group.appendChild(title);
    group.appendChild(hit);
    group.appendChild(labelBg);
    group.appendChild(selection);
    group.appendChild(circle);
    group.appendChild(text);
    group.appendChild(taskCheck);
    group.appendChild(badges);
    group.appendChild(linkBadge);
    group.appendChild(image);
    group.appendChild(addChild);
    return {
      g: group, title: title, hit: hit, labelBg: labelBg, selection: selection, circle: circle,
      text: text, taskCheck: taskCheck, badges: badges, badgeText: badgeText,
      badgeTitle: badgeTitle, linkBadge: linkBadge, image: image,
      addChild: addChild, last: {}
    };
  }

  function updateNodeElement(entry, node, pos, info) {
    var last = entry.last;
    applyNodeTransform(entry, pos);

    // The classes go first: the selected label is bold, and the bold glyphs
    // must be measured before the outline is drawn. Otherwise a fresh click
    // draws one outline and editing the same node redraws a wider one.
    var cls = "node" + (state.selected.has(node.id) ? " selected" : "") +
      (node.checked ? " checked" : "") +
      (node.collapsed ? " collapsed" : "") + (state.draggingId === node.id ? " dragging-node" : "");
    if (last.cls !== cls) { entry.g.setAttribute("class", cls); last.cls = cls; }

    // The label: one tspan per line. Every line starts at the anchor of the
    // label, so the text keeps its offset from the junction circle.
    var lines = String(node.text || "").split("\n");
    if (last.label !== node.text) {
      while (entry.text.firstChild) { entry.text.removeChild(entry.text.firstChild); }
      lines.forEach(function (line, index) {
        var tspan = document.createElementNS(SVG_NS, "tspan");
        tspan.setAttribute("dy", index === 0 ? "0" : String(info.size * 1.35));
        tspan.textContent = line;
        entry.text.appendChild(tspan);
      });
      entry.title.textContent = node.text;
      last.label = node.text;
      last.tspanX = null;
    }

    // Where the label sits relative to the anchor. Everything is expressed in
    // the node's own frame, so it does not move while the node is dragged.
    var x = 0;
    var anchor = "middle";
    if (info.level > 0) {
      if (info.hasChildren) {
        x = -info.dir * (CIRCLE_R + CIRCLE_GAP);
        anchor = info.dir > 0 ? "end" : "start";
      } else {
        anchor = info.dir > 0 ? "start" : "end";
      }
    }
    var y = -(lines.length - 1) * info.size * 1.35 / 2;

    // The font of the label has to be settled before it can be measured.
    if (last.x !== x) { entry.text.setAttribute("x", x); last.x = x; }
    if (last.y !== y) { entry.text.setAttribute("y", y); last.y = y; }
    if (last.anchor !== anchor) { entry.text.setAttribute("text-anchor", anchor); last.anchor = anchor; }
    if (last.size !== info.size) { entry.text.setAttribute("font-size", info.size); last.size = info.size; }
    var weight = String(info.weight);
    if (last.weight !== weight) { entry.text.setAttribute("font-weight", weight); last.weight = weight; }
    var fill = textColorFor(info.level);
    if (last.fill !== fill) { entry.text.setAttribute("fill", fill); last.fill = fill; }
    // While the node is being written, its label steps aside for the editor.
    var visibility = editingId === node.id ? "hidden" : "";
    if (entry.text.style.visibility !== visibility) { entry.text.style.visibility = visibility; }
    if (last.tspanX !== x) {
      Array.prototype.forEach.call(entry.text.childNodes, function (tspan) {
        tspan.setAttribute("x", String(x));
      });
      last.tspanX = x;
    }

    // The real geometry of the label. The estimate is only a fallback for the
    // very first paint, before the browser can measure the glyphs: a connector
    // that ends in the middle of a word is a line through the text.
    var box = measureLabel(entry);
    var labelWidth = box.width > 0 ? box.width : info.width;
    var labelLeft = box.width > 0 ? box.x : (anchor === "middle" ? x - labelWidth / 2 : (anchor === "end" ? x - labelWidth : x));
    var labelTop = box.height > 0 ? box.y : y - info.lines * info.size * 1.35 / 2;
    var labelHeight = box.height > 0 ? box.height : info.lines * info.size * 1.35;
    // The layout works with the measured width from now on.
    info.width = labelWidth;
    info.height = labelHeight;
    // The box of the label in the node's own frame: the inline editor sits
    // exactly on top of it.
    info.labelLeft = labelLeft;
    info.labelTop = labelTop;
    info.labelWidth = labelWidth;
    info.labelHeight = labelHeight;
    info.anchor = anchor;

    // The opaque pill behind the label: it keeps the connectors from
    // crossing the text and it separates the glyphs from the canvas. The
    // junction circle is painted on top of it, so it stays visible.
    var pillLeft = labelLeft - 10;
    var pillRight = labelLeft + labelWidth + 10;
    entry.labelBg.setAttribute("x", pillLeft);
    entry.labelBg.setAttribute("y", labelTop - 5);
    entry.labelBg.setAttribute("width", Math.max(1, pillRight - pillLeft));
    entry.labelBg.setAttribute("height", labelHeight + 10);
    entry.labelBg.setAttribute("rx", 8);
    entry.labelBg.setAttribute("ry", 8);

    // The grab area follows the label.
    entry.hit.setAttribute("x", labelLeft - 10);
    entry.hit.setAttribute("y", labelTop - 4);
    entry.hit.setAttribute("width", labelWidth + 20);
    entry.hit.setAttribute("height", labelHeight + 8);

    // The blue rounded outline belongs to the selected node only.
    var isSelected = state.selected.has(node.id);
    if (last.selected !== isSelected) {
      if (isSelected) { entry.selection.removeAttribute("display"); }
      else { entry.selection.setAttribute("display", "none"); }
      last.selected = isSelected;
    }
    if (isSelected) {
      // The outline never cuts the junction circle: on the circle side it
      // stays inside the gap between the circle and the label.
      var outlineLeft = pillLeft - 4;
      var outlineRight = pillRight + 4;
      if (info.hasChildren && info.level > 0) {
        if (info.dir > 0) { outlineRight = Math.min(outlineRight, x - CIRCLE_R - 3); }
        else { outlineLeft = Math.max(outlineLeft, x + CIRCLE_R + 3); }
      }
      entry.selection.setAttribute("x", outlineLeft);
      entry.selection.setAttribute("y", labelTop - 9);
      entry.selection.setAttribute("width", Math.max(1, outlineRight - outlineLeft));
      entry.selection.setAttribute("height", labelHeight + 18);
    }

    // What hangs under the label: the badges, the image and the round button
    // that adds a child.
    var badgeParts = [];
    if (node.type === "task") {
      if (node.due_date) { badgeParts.push("📅 " + node.due_date); }
      if (node.metric) { badgeParts.push("🎯 " + node.metric); }
      if (node.frequency) { badgeParts.push("🔁 " + node.frequency); }
    }
    if (node.note) { badgeParts.push("💬"); }
    if (node.attachment) { badgeParts.push("📎"); }
    var badgeSignature = badgeParts.join("|");
    if (last.badgeSignature !== badgeSignature) {
      entry.badgeText.textContent = badgeParts.join("  ");
      entry.badgeTitle.textContent = node.note || "";
      last.badgeSignature = badgeSignature;
    }
    var centerX = labelLeft + labelWidth / 2;
    var bottom = labelTop + labelHeight;
    var stack = 0;
    if (badgeParts.length) {
      entry.badgeText.setAttribute("x", centerX);
      entry.badgeText.setAttribute("y", bottom + 13);
      entry.badges.removeAttribute("display");
      stack = 18;
    } else {
      entry.badges.setAttribute("display", "none");
    }

    // The link badge opens the URL of the node.
    if (node.url) {
      entry.linkBadge.removeAttribute("display");
      entry.linkGlyph.setAttribute("x", centerX);
      entry.linkGlyph.setAttribute("y", bottom + 13);
      if (entry.linkUrl !== node.url) {
        entry.linkUrl = node.url;
        entry.linkBadge.onclick = function (event) {
          event.stopPropagation();
          event.preventDefault();
          window.open(node.url, "_blank", "noopener");
        };
      }
    } else {
      entry.linkBadge.setAttribute("display", "none");
      entry.linkUrl = null;
    }

    // The image of the node.
    if (node.image) {
      entry.image.removeAttribute("display");
      entry.image.setAttribute("x", centerX - 32);
      entry.image.setAttribute("y", bottom + stack + 4);
      if (entry.imageHref !== node.image) {
        entry.image.setAttribute("href", node.image);
        entry.imageHref = node.image;
      }
      stack += 44;
    } else {
      entry.image.setAttribute("display", "none");
      entry.imageHref = null;
    }

    // The tick box of a task.
    if (node.type === "task") {
      entry.taskCheck.removeAttribute("display");
      var checkX = info.dir > 0 ? labelLeft - 16 : (info.dir < 0 ? labelLeft + labelWidth + 16 : labelLeft - 16);
      entry.taskCheck.setAttribute("transform", "translate(" + checkX + "," + (labelTop + labelHeight / 2) + ")");
      var done = !!node.checked;
      if (last.done !== done) {
        entry.taskCheck.setAttribute("class", done ? "task-check done" : "task-check");
        last.done = done;
      }
    } else {
      entry.taskCheck.setAttribute("display", "none");
    }

    // The round button that adds a child hangs under everything else.
    if (isSelected) {
      entry.addChild.removeAttribute("display");
      entry.addChild.setAttribute("transform", "translate(" + centerX + "," + (bottom + stack + 20) + ")");
    } else {
      entry.addChild.setAttribute("display", "none");
    }

    // The junction circle only exists where a branch splits. The central
    // topic is plain text.
    if (info.hasChildren && info.level > 0) {
      if (last.circle !== true) {
        entry.circle.removeAttribute("display");
        last.circle = true;
      }
      if (last.stroke !== info.color) { entry.circle.setAttribute("stroke", info.color); last.stroke = info.color; }
    } else if (last.circle !== false) {
      entry.circle.setAttribute("display", "none");
      last.circle = false;
    }
  }

  function curvePath(x1, y1, x2, y2) {
    var mid = (x1 + x2) / 2;
    return "M " + x1 + " " + y1 + " C " + mid + " " + y1 + ", " + mid + " " + y2 + ", " + x2 + " " + y2;
  }

  function linePath(x1, y1, x2, y2) {
    return "M " + x1 + " " + y1 + " L " + x2 + " " + y2;
  }

  function updateEdgeElement(path, childInfo, parentInfo, parentPos, childPos) {
    var dir = childInfo.dir || 1;
    // The connector leaves the parent at the edge of its circle (or of the
    // central label when the parent is the root). Every child leaves at its
    // own height, so the lines fan out instead of piling up on one point.
    var limit = (parentInfo.hasChildren && !parentInfo.isRoot)
      ? CIRCLE_R
      : (parentInfo.height || 24) / 2;
    var exitY = parentPos.y + clamp((childPos.y - parentPos.y) * 0.25, -limit, limit);
    var exitX;
    if (parentInfo.hasChildren && !parentInfo.isRoot) {
      exitX = parentPos.x + dir * (CIRCLE_R + 1.5);
    } else {
      exitX = parentPos.x + dir * (parentInfo.width / 2 + 2);
    }
    var d;

    if (childInfo.hasChildren) {
      // The label of a branch sits between the parent and its junction circle,
      // so the connector is broken around it.
      var labelNear = childPos.x - dir * (CIRCLE_R + CIRCLE_GAP);
      var labelFar = labelNear - dir * childInfo.width;
      d = curvePath(exitX, exitY, labelFar, childPos.y) + " " +
        linePath(labelNear, childPos.y, childPos.x - dir * CIRCLE_R, childPos.y);
    } else if (childInfo.multiline) {
      // A multiline block is reached with a short straight line.
      d = linePath(exitX, exitY, childPos.x, childPos.y);
    } else {
      d = curvePath(exitX, exitY, childPos.x, childPos.y);
    }

    if (path.getAttribute("d") !== d) { path.setAttribute("d", d); }
    if (path.getAttribute("stroke") !== childInfo.color) { path.setAttribute("stroke", childInfo.color); }
  }

  function updateEdgeForChild(childId) {
    var node = state.nodes.get(childId);
    if (!node) { return; }
    var path = state.edges.get(childId);
    var childPos = state.positions.get(childId);
    var parentPos = state.positions.get(node.parent_id);
    if (!path || !childPos || !parentPos) { return; }
    var childInfo = state.info.get(childId);
    var parentInfo = state.info.get(node.parent_id);
    if (!childInfo || !parentInfo) { return; }
    updateEdgeElement(path, childInfo, parentInfo, parentPos, childPos);
  }

  function refreshEdgesFor(id) {
    var node = state.nodes.get(id);
    // The incoming edge belongs to this node (its childId is `id`), not to
    // its parent. Refreshing the parent's own edge was why a moved node left
    // its parent connector behind until the next layout sync.
    if (node && node.parent_id !== null && node.parent_id !== undefined) {
      updateEdgeForChild(id);
    }
    childrenOf(id).forEach(function (childId) { updateEdgeForChild(childId); });
    if (node && node.relation_to) { updateRelationFor(id); }
    // A relation whose target is this node lives on the other endpoint.
    state.nodes.forEach(function (other) {
      if (other.id !== id && other.relation_to === id) { updateRelationFor(other.id); }
    });
  }

  function refreshInfo() {
    state.info = new Map();
    state.nodes.forEach(function (node) { state.info.set(node.id, nodeInfo(node)); });
  }

  function syncDom() {
    refreshInfo();
    state.dom.forEach(function (entry, id) {
      if (!state.positions.has(id)) { entry.g.remove(); state.dom.delete(id); }
    });
    state.edges.forEach(function (path, id) {
      if (!state.positions.has(id)) { path.remove(); state.edges.delete(id); }
    });

    state.nodes.forEach(function (node, id) {
      var pos = state.positions.get(id);
      if (!pos) { return; }
      var entry = state.dom.get(id);
      if (!entry) {
        entry = createNodeElement(node);
        state.dom.set(id, entry);
        layerNodes.appendChild(entry.g);
      }
      updateNodeElement(entry, node, pos, state.info.get(id));
    });

    state.nodes.forEach(function (node, id) {
      if (node.parent_id === null || node.parent_id === undefined) { return; }
      var childPos = state.positions.get(id);
      var parentPos = state.positions.get(node.parent_id);
      if (!childPos || !parentPos) { return; }
      var path = state.edges.get(id);
      if (!path) {
        path = svgEl("path", { "class": "edge" });
        state.edges.set(id, path);
        layerEdges.appendChild(path);
      }
      updateEdgeElement(path, state.info.get(id), state.info.get(node.parent_id), parentPos, childPos);
    });

    // The cross links between branches: a dashed curve from one node to the
    // node it is related to.
    state.relations.forEach(function (path, id) {
      if (!state.nodes.has(id)) { path.remove(); state.relations.delete(id); }
    });
    state.nodes.forEach(function (node, id) {
      if (!node.relation_to) { return; }
      updateRelationFor(id);
    });

    applyTransform();
    updateStatus();
    updateNodeToolbar();
  }

  function updateRelationFor(id) {
    var node = state.nodes.get(id);
    if (!node || !node.relation_to) { return; }
    var from = state.positions.get(id);
    var to = state.positions.get(node.relation_to);
    if (!from || !to) { return; }
    var path = state.relations.get(id);
    if (!path) {
      path = svgEl("path", { "class": "relation" });
      state.relations.set(id, path);
      if (layerRelations) { layerRelations.appendChild(path); }
    }
    var d = curvePath(from.x, from.y, to.x, to.y);
    if (path.getAttribute("d") !== d) { path.setAttribute("d", d); }
    var color = node.color || NEUTRAL_EDGE;
    if (path.getAttribute("stroke") !== color) { path.setAttribute("stroke", color); }
  }

  function applyTransform() {
    viewport.setAttribute(
      "transform",
      "translate(" + state.viewport.x + "," + state.viewport.y + ") scale(" + state.viewport.z + ")"
    );
    updateNodeToolbar();
  }

  /* ------------------------------------------------------------------ */
  /* state                                                               */
  /* ------------------------------------------------------------------ */

  function applyServerState(payload) {
    if (!payload) { return; }
    if (payload.map) {
      state.map = payload.map;
      if (!state.viewportLoaded) {
        state.viewport = {
          x: payload.map.viewport_x || 0,
          y: payload.map.viewport_y || 0,
          z: payload.map.viewport_zoom || 1
        };
        state.viewportLoaded = true;
      }
    }
    state.nodes.clear();
    (payload.nodes || []).forEach(function (node) { state.nodes.set(node.id, node); });
    state.positions.clear();
    var positions = payload.positions || {};
    Object.keys(positions).forEach(function (key) {
      state.positions.set(parseInt(key, 10), positions[key]);
    });
    state.children = buildChildrenIndex();
    state.comments = Array.isArray(payload.comments) ? payload.comments : [];
    // The map may say which node comes selected: the spec pre-selects one so
    // the outline, the round button and the toolbar show up right away.
    if (!state.preselected) {
      state.preselected = true;
      var pre = [];
      state.nodes.forEach(function (node) { if (node.selected) { pre.push(node.id); } });
      if (pre.length) {
        state.selected = new Set(pre);
        state.activeId = pre[pre.length - 1];
      }
    }
    renderComments();
    syncDom();
  }

  function mutate(method, url, body, optimistic) {
    if (optimistic) {
      try { optimistic(); } catch (e) { /* optimistic update is best effort */ }
    }
    return api(method, url, body)
      .then(function (payload) { applyServerState(payload); return payload; })
      .catch(function (err) {
        setStatus(err.message);
        return load().then(function () { return null; });
      });
  }

  /* ------------------------------------------------------------------ */
  /* optimistic updates: the UI reacts immediately, the server confirms   */
  /* ------------------------------------------------------------------ */

  var tempCounter = 0;

  function removeLocal(id) {
    var ids = [id].concat(descendantIds(id));
    ids.forEach(function (nodeId) {
      state.nodes.delete(nodeId);
      state.positions.delete(nodeId);
      var entry = state.dom.get(nodeId);
      if (entry) { entry.g.remove(); state.dom.delete(nodeId); }
      var path = state.edges.get(nodeId);
      if (path) { path.remove(); state.edges.delete(nodeId); }
    });
    state.selected.delete(id);
    state.children = buildChildrenIndex();
  }

  function promoteTemp(tempId, real) {
    var entry = state.dom.get(tempId);
    if (entry) {
      state.dom.delete(tempId);
      state.dom.set(real.id, entry);
      entry.g.setAttribute("data-id", String(real.id));
    }
    state.nodes.delete(tempId);
    state.positions.delete(tempId);
  }

  function optimisticAdd(parentId, text, sortOrder) {
    var tempId = "tmp-" + (++tempCounter);
    var parent = state.nodes.get(parentId);
    var parentPos = state.positions.get(parentId);
    var siblings = childrenOf(parentId);
    // The new node goes to the side of the branch of its parent and lands
    // under the children the parent already has. The server places it the
    // same way, so it does not jump when the answer arrives.
    var dir = parent ? directionOf(parent) : 1;
    var pos = parentPos
      ? { x: parentPos.x + dir * NEW_NODE_DX, y: parentPos.y + (siblings.length + 1) * NEW_NODE_DY }
      : { x: 0, y: 0 };
    state.nodes.set(tempId, {
      id: tempId,
      map_id: MAP_ID,
      parent_id: parentId,
      text: text,
      color: parent ? parent.color : "#FFFFFF",
      text_color: parent ? parent.text_color : "#1F2933",
      edge_color: "#94a3b8",
      pos_x: 0,
      pos_y: 0,
      collapsed: false,
      sort_order: sortOrder === undefined ? siblings.length : sortOrder
    });
    state.positions.set(tempId, pos);
    state.children = buildChildrenIndex();
    syncDom();
    return tempId;
  }

  /* ------------------------------------------------------------------ */
  /* zoom / pan                                                         */
  /* ------------------------------------------------------------------ */

  function setZoom(newZoom, screenX, screenY) {
    var rect = svg.getBoundingClientRect();
    var mx = screenX - rect.left;
    var my = screenY - rect.top;
    var zoom = state.viewport.z;
    var clamped = clamp(newZoom, MIN_ZOOM, MAX_ZOOM);
    var wx = (mx - state.viewport.x) / zoom;
    var wy = (my - state.viewport.y) / zoom;
    state.viewport.z = clamped;
    state.viewport.x = mx - wx * clamped;
    state.viewport.y = my - wy * clamped;
    applyTransform();
    updateStatus();
    scheduleViewportSave();
  }

  function zoomAt(clientX, clientY, factor) {
    setZoom(state.viewport.z * factor, clientX, clientY);
  }

  function fit() {
    if (!state.positions.size) { return; }
    var xs = [];
    var ys = [];
    state.positions.forEach(function (pos) { xs.push(pos.x); ys.push(pos.y); });
    var minX = Math.min.apply(null, xs) - NODE_W / 2;
    var minY = Math.min.apply(null, ys) - NODE_H / 2;
    var maxX = Math.max.apply(null, xs) + NODE_W / 2;
    var maxY = Math.max.apply(null, ys) + NODE_H / 2;
    var rect = svg.getBoundingClientRect();
    var zoom = clamp(
      Math.min(rect.width / (maxX - minX || 1), rect.height / (maxY - minY || 1)) * 0.9,
      MIN_ZOOM,
      1.0
    );
    state.viewport.z = zoom;
    state.viewport.x = rect.width / 2 - ((minX + maxX) / 2) * zoom;
    state.viewport.y = rect.height / 2 - ((minY + maxY) / 2) * zoom;
    applyTransform();
    updateStatus();
    scheduleViewportSave();
  }

  function scheduleViewportSave() {
    if (saveTimer) { clearTimeout(saveTimer); }
    saveTimer = setTimeout(function () {
      saveTimer = null;
      api("PATCH", "/api/maps/" + MAP_ID, {
        viewport_x: state.viewport.x,
        viewport_y: state.viewport.y,
        viewport_zoom: state.viewport.z
      }).catch(function () { /* viewport persistence is best effort */ });
    }, 700);
  }

  svg.addEventListener("wheel", function (event) {
    event.preventDefault();
    zoomAt(event.clientX, event.clientY, event.deltaY < 0 ? 1.1 : 1 / 1.1);
  }, { passive: false });

  /* ------------------------------------------------------------------ */
  /* pointer handling (mouse, touch and pinch)                          */
  /* ------------------------------------------------------------------ */

  function distance(a, b) {
    return Math.sqrt(Math.pow(a.x - b.x, 2) + Math.pow(a.y - b.y, 2));
  }

  svg.addEventListener("pointerdown", function (event) {
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });

    if (pointers.size === 2) {
      startPinch();
      return;
    }
    var group = event.target.closest ? event.target.closest("g.node") : null;
    if (group) {
      var id = parseInt(group.getAttribute("data-id"), 10);
      // The round button and the tick box answer for themselves: they must
      // never start a drag.
      if (event.target.closest(".add-child")) {
        event.preventDefault();
        event.stopPropagation();
        addChildTo(id);
        return;
      }
      if (event.target.closest(".task-check")) {
        event.preventDefault();
        event.stopPropagation();
        toggleTask(id);
        return;
      }
      // The double click is detected here and not through the dblclick
      // event: inside an SVG the mouse down and the mouse up land on
      // different elements, so the browser never synthesises the click.
      var now = Date.now();
      if (state.pointerNodeId === id && now - (state.lastPointerDownAt || 0) < 450) {
        state.lastPointerDownAt = 0;
        state.pointerNodeId = null;
        selectNode(id, false);
        beginEdit(id);
        return;
      }
      state.lastPointerDownAt = now;
      state.pointerNodeId = id;
      var wasSelected = state.selected.has(id);
      if (event.shiftKey) {
        selectNode(id, true);
        if (!state.selected.has(id)) { return; }  // shift-click removed it from the selection
      } else if (!wasSelected) {
        selectNode(id, false);
      }
      // Dragging a node that already belongs to a multi-selection moves the
      // whole group. No single active node, so the floating toolbar hides.
      if (state.selected.size > 1) {
        state.activeId = null;
        syncDom();
      } else if (wasSelected) {
        state.activeId = id;
        syncDom();
      }
      beginDrag(event, id);
      return;
    }
    if (state.boxSelect || event.shiftKey) {
      beginMarquee(event);
      return;
    }
    // The empty canvas clears the selection: the toolbar goes away with it.
    if (state.selected.size) {
      state.selected = new Set();
      state.activeId = null;
      syncDom();
    }
    pan = { x: event.clientX, y: event.clientY, vx: state.viewport.x, vy: state.viewport.y };
    svg.classList.add("panning");
  });

  svg.addEventListener("pointermove", function (event) {
    if (pointers.has(event.pointerId)) {
      pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    }
    if (pinch) { updatePinch(); return; }
    if (marquee) {
      updateMarquee(event);
      return;
    }
    if (drag) {
      // The pointer is only captured once the node really moves. Capturing it
      // on pointer down would retarget the mouse up to the canvas and break
      // the click and double click.
      if (!drag.captured &&
          (Math.abs(event.clientX - drag.startX) > 3 || Math.abs(event.clientY - drag.startY) > 3)) {
        drag.captured = true;
        try { svg.setPointerCapture(event.pointerId); } catch (e) { /* not fatal */ }
      }
      scheduleDrag(event);
      return;
    }
    if (pan) {
      state.viewport.x = pan.vx + (event.clientX - pan.x);
      state.viewport.y = pan.vy + (event.clientY - pan.y);
      applyTransform();
      scheduleViewportSave();
    }
  });

  function endPointer(event) {
    pointers.delete(event.pointerId);
    if (pointers.size < 2) { pinch = null; }
    if (marquee) {
      if (event.type === "pointercancel") { cancelMarquee(); }
      else { finishMarquee(event); }
    }
    if (drag) {
      // Release the capture before the mouse up is dispatched, otherwise the
      // browser sees a down on the node and an up on the canvas and never
      // fires a click.
      if (drag.captured) {
        try { svg.releasePointerCapture(event.pointerId); } catch (e) { /* not fatal */ }
      }
      finishDrag(event);
    }
    if (pan) { pan = null; svg.classList.remove("panning"); }
  }

  svg.addEventListener("pointerup", endPointer);
  svg.addEventListener("pointercancel", endPointer);
  svg.addEventListener("pointerleave", function (event) {
    if (marquee && event.pointerId === marquee.pointerId) { finishMarquee(event); }
    if (drag && event.pointerId === drag.pointerId) { finishDrag(event); }
  });

  function startPinch() {
    var points = Array.from(pointers.values());
    pinch = { distance: distance(points[0], points[1]) };
    if (marquee) { cancelMarquee(); }
    if (drag) { clearFlipState(); drag = null; svg.classList.remove("dragging"); }
    if (pan) { pan = null; svg.classList.remove("panning"); }
  }

  function updatePinch() {
    var points = Array.from(pointers.values());
    if (points.length < 2 || !pinch || !pinch.distance) { return; }
    var current = distance(points[0], points[1]);
    var mid = { x: (points[0].x + points[1].x) / 2, y: (points[0].y + points[1].y) / 2 };
    var target = state.viewport.z * (current / pinch.distance);
    pinch.distance = current;
    setZoom(target, mid.x, mid.y);
  }

  /* ------------------------------------------------------------------ */
  /* box selection                                                      */
  /* ------------------------------------------------------------------ */

  function beginMarquee(event) {
    if (pan) { pan = null; svg.classList.remove("panning"); }
    if (drag) { drag = null; }
    var wrapRect = canvasWrap.getBoundingClientRect();
    marquee = {
      pointerId: event.pointerId,
      startX: event.clientX - wrapRect.left,
      startY: event.clientY - wrapRect.top,
      currentX: event.clientX - wrapRect.left,
      currentY: event.clientY - wrapRect.top,
      left: wrapRect.left,
      top: wrapRect.top,
      moved: false
    };
    try { svg.setPointerCapture(event.pointerId); } catch (e) { /* not fatal */ }
    if (selectionBox) { selectionBox.hidden = true; }
  }

  function updateMarquee(event) {
    if (!marquee || event.pointerId !== marquee.pointerId) { return; }
    var wrapRect = canvasWrap.getBoundingClientRect();
    marquee.left = wrapRect.left;
    marquee.top = wrapRect.top;
    marquee.currentX = event.clientX - wrapRect.left;
    marquee.currentY = event.clientY - wrapRect.top;
    if (Math.abs(marquee.currentX - marquee.startX) > 3 ||
        Math.abs(marquee.currentY - marquee.startY) > 3) {
      marquee.moved = true;
    }
    if (!selectionBox) { return; }
    if (!marquee.moved) { selectionBox.hidden = true; return; }
    var left = Math.min(marquee.startX, marquee.currentX);
    var top = Math.min(marquee.startY, marquee.currentY);
    selectionBox.hidden = false;
    selectionBox.style.left = Math.round(left) + "px";
    selectionBox.style.top = Math.round(top) + "px";
    selectionBox.style.width = Math.round(Math.abs(marquee.currentX - marquee.startX)) + "px";
    selectionBox.style.height = Math.round(Math.abs(marquee.currentY - marquee.startY)) + "px";
  }

  function clearBoxOverlay() {
    if (selectionBox) { selectionBox.hidden = true; }
  }

  function cancelMarquee() {
    if (!marquee) { return; }
    try { svg.releasePointerCapture(marquee.pointerId); } catch (e) { /* not fatal */ }
    marquee = null;
    clearBoxOverlay();
  }

  function finishMarquee(event) {
    if (!marquee || (event && event.pointerId !== marquee.pointerId)) { return; }
    var box = marquee;
    marquee = null;
    clearBoxOverlay();
    try { svg.releasePointerCapture(box.pointerId); } catch (e) { /* not fatal */ }
    if (!box.moved) {
      // A plain click on empty canvas still clears the selection.
      if (state.selected.size) {
        state.selected = new Set();
        state.activeId = null;
        syncDom();
      }
      return;
    }
    var clientLeft = box.left + Math.min(box.startX, box.currentX);
    var clientTop = box.top + Math.min(box.startY, box.currentY);
    var clientRight = box.left + Math.max(box.startX, box.currentX);
    var clientBottom = box.top + Math.max(box.startY, box.currentY);
    var svgRect = svg.getBoundingClientRect();
    var zoom = state.viewport.z;
    var picked = [];
    state.nodes.forEach(function (node, id) {
      var pos = state.positions.get(id);
      var info = state.info.get(id);
      if (!pos || !info) { return; }
      // Intersection with the painted node box: the junction circle plus the
      // label pill. Hidden or collapsed nodes have no position and are out.
      var labelWidth = info.labelWidth || info.width || 0;
      var labelHeight = info.labelHeight || info.height || 0;
      var labelLeft = info.labelLeft || 0;
      var labelTop = info.labelTop || 0;
      var worldLeft = pos.x + Math.min(-CIRCLE_R, labelLeft);
      var worldRight = pos.x + Math.max(CIRCLE_R, labelLeft + labelWidth);
      var worldTop = pos.y + Math.min(-CIRCLE_R, labelTop);
      var worldBottom = pos.y + Math.max(CIRCLE_R, labelTop + labelHeight);
      var nodeLeft = svgRect.left + state.viewport.x + worldLeft * zoom;
      var nodeRight = svgRect.left + state.viewport.x + worldRight * zoom;
      var nodeTop = svgRect.top + state.viewport.y + worldTop * zoom;
      var nodeBottom = svgRect.top + state.viewport.y + worldBottom * zoom;
      if (nodeRight >= clientLeft && nodeLeft <= clientRight &&
          nodeBottom >= clientTop && nodeTop <= clientBottom) {
        picked.push(id);
      }
    });
    state.selected = new Set(picked);
    state.activeId = null;
    syncDom();
  }

  /* ------------------------------------------------------------------ */
  /* selection and dragging                                             */
  /* ------------------------------------------------------------------ */

  function selectNode(id, additive) {
    if (additive) {
      if (state.selected.has(id)) { state.selected.delete(id); } else { state.selected.add(id); }
    } else {
      state.selected = new Set([id]);
    }
    // The floating toolbar belongs to the node that was touched last. A
    // shift-click that removed the node must not leave the toolbar on it.
    if (state.selected.has(id)) {
      state.activeId = id;
    } else if (state.selected.size) {
      state.activeId = Array.from(state.selected)[state.selected.size - 1];
    } else {
      state.activeId = null;
    }
    syncDom();
  }

  function beginDrag(event, id) {
    // A multi-selection travels as one block: every selected node moves by
    // the same delta and keeps its offset to the others. A single node still
    // brings its unpinned descendants along.
    var multi = state.selected.size > 1 && state.selected.has(id);
    var ids;
    if (multi) {
      ids = Array.from(state.selected).filter(function (nodeId) {
        return state.nodes.has(nodeId) && state.positions.has(nodeId);
      });
    } else {
      // Pinned descendants stay where the user put them; the rest follows.
      ids = [id].concat(descendantIds(id).filter(function (childId) {
        var child = state.nodes.get(childId);
        return child && !child.pinned;
      }));
    }
    var origins = new Map();
    ids.forEach(function (nodeId) {
      var pos = state.positions.get(nodeId);
      if (pos) { origins.set(nodeId, { x: pos.x, y: pos.y }); }
    });
    var node = state.nodes.get(id);
    var parentId = node ? node.parent_id : null;
    var parent = parentId === null || parentId === undefined ? null : state.nodes.get(parentId);
    // The side the branch starts on: the switch only happens when the drag
    // crosses the centre, not when it already sits on that side.
    var startSide = 0;
    var startPos = state.positions.get(id);
    var startParentPos = parent ? state.positions.get(parent.id) : null;
    if (startPos && startParentPos) {
      startSide = startPos.x < startParentPos.x ? -1 : 1;
    }
    drag = {
      id: id,
      pointerId: event.pointerId,
      ids: ids,
      origins: origins,
      startX: event.clientX,
      startY: event.clientY,
      lastX: event.clientX,
      lastY: event.clientY,
      delta: { x: 0, y: 0 },
      parentId: multi ? null : parentId,
      // Only direct children of the centre may change sides.
      isRootChild: !multi && !!(parent && parent.parent_id === null),
      startSide: startSide,
      side: 0,
      multi: multi,
      captured: false,
      raf: null
    };
    state.draggingId = id;
    ids.forEach(function (nodeId) {
      var entry = state.dom.get(nodeId);
      if (!entry) { return; }
      layerNodes.appendChild(entry.g);  // paint on top while dragging
      var cls = entry.g.getAttribute("class") + " dragging-node";
      entry.g.setAttribute("class", cls);
      entry.last.cls = cls;
    });
    svg.classList.add("dragging");
  }

  function scheduleDrag(event) {
    drag.lastX = event.clientX;
    drag.lastY = event.clientY;
    if (drag.raf) { return; }
    drag.raf = requestAnimationFrame(applyDrag);
  }

  function applyDrag() {
    if (!drag) { return; }
    drag.raf = null;
    var zoom = state.viewport.z;
    var dx = (drag.lastX - drag.startX) / zoom;
    var dy = (drag.lastY - drag.startY) / zoom;
    drag.delta = { x: dx, y: dy };
    drag.ids.forEach(function (id) {
      var origin = drag.origins.get(id);
      if (!origin) { return; }
      var pos = { x: origin.x + dx, y: origin.y + dy };
      state.positions.set(id, pos);
      var entry = state.dom.get(id);
      if (entry) {
        applyNodeTransform(entry, pos);
      }
      refreshEdgesFor(id);
    });
    updateSideState();
  }

  // Crossing the centre moves the whole branch to the other side; the layout
  // then re-balances the tree around it.
  var SIDE_THRESHOLD = 24;

  function updateSideState() {
    if (!drag || !drag.isRootChild) { return; }
    var parentPos = state.positions.get(drag.parentId);
    var pos = state.positions.get(drag.id);
    var side = 0;
    if (parentPos && pos && Math.abs(pos.x - parentPos.x) > SIDE_THRESHOLD) {
      var currentSide = pos.x < parentPos.x ? -1 : 1;
      // Only a branch that crossed the centre changes sides.
      if (currentSide !== drag.startSide) { side = currentSide; }
    }
    if (side === drag.side) { return; }
    drag.side = side;
    var entry = state.dom.get(drag.parentId);
    if (entry) {
      var base = entry.g.getAttribute("class").replace(" flip-target", "");
      if (side !== 0) { base += " flip-target"; }
      entry.g.setAttribute("class", base);
      entry.last.cls = base;
    }
    var node = state.nodes.get(drag.id);
    var name = node ? node.text : "";
    state.hint = side === -1
      ? "Release to move “" + name + "” to the left side"
      : side === 1
        ? "Release to move “" + name + "” to the right side"
        : "";
    updateStatus();
  }

  function clearFlipState() {
    if (!drag) { return; }
    var entry = state.dom.get(drag.parentId);
    if (entry) {
      var base = entry.g.getAttribute("class").replace(" flip-target", "");
      entry.g.setAttribute("class", base);
      entry.last.cls = base;
    }
    state.hint = "";
    updateStatus();
  }

  function finishDrag(event) {
    var current = drag;
    clearFlipState();          // needs the drag to find the parent
    drag = null;
    state.draggingId = null;
    svg.classList.remove("dragging");
    if (!current) { return; }
    current.ids.forEach(function (nodeId) {
      var entry = state.dom.get(nodeId);
      if (!entry) { return; }
      var cls = entry.g.getAttribute("class").replace(" dragging-node", "");
      entry.g.setAttribute("class", cls);
      entry.last.cls = cls;
    });
    var dx = current.delta.x;
    var dy = current.delta.y;
    if (Math.abs(dx) < 2 && Math.abs(dy) < 2) { return; }

    // Cross the centre: the branch changes sides and stays exactly where it
    // was dropped. The arrangement is manual: nothing re-balances on its own.
    if (current.side !== 0) {
      var sidePos = state.positions.get(current.id);
      var sidePayload = { side: current.side, pinned: true };
      if (sidePos) {
        sidePayload.pos_x = sidePos.x;
        sidePayload.pos_y = sidePos.y;
      }
      pushHistory();
      api("PATCH", "/api/nodes/" + current.id, sidePayload)
        .then(function (payload) { applyServerState(payload); })
        .catch(function (err) { setStatus(err.message); load(); });
      return;
    }

    if (!current.multi) {
      var target = document.elementFromPoint(event.clientX, event.clientY);
      var targetGroup = target && target.closest ? target.closest("g.node") : null;
      if (targetGroup) {
        var targetId = parseInt(targetGroup.getAttribute("data-id"), 10);
        if (targetId !== current.id && descendantIds(current.id).indexOf(targetId) === -1) {
          pushHistory();
          mutate("PATCH", "/api/nodes/" + current.id, { parent_id: targetId });
          return;
        }
      }
    }

    // One request for the whole dragged branch: every node that moved is
    // pinned at the exact spot it was dropped on. The arrangement is manual:
    // nothing moves again on its own.
    var items = current.ids.map(function (id) {
      var pos = state.positions.get(id);
      if (!pos) { return null; }
      return { id: id, pos_x: pos.x, pos_y: pos.y, pinned: true };
    }).filter(function (item) { return item !== null; });
    if (!items.length) { return; }
    pushHistory();
    mutate("PATCH", "/api/maps/" + MAP_ID + "/nodes/positions", { items: items });
  }

  /* ------------------------------------------------------------------ */
  /* inline text editing                                                */
  /* ------------------------------------------------------------------ */

  var editingId = null;
  var editingOpenedAt = 0;

  // The editor is drawn ON the node: it takes the place of the label, with
  // the same font, the same colour and the same alignment. There is no box
  // floating next to the text.
  function beginEdit(id) {
    var node = state.nodes.get(id);
    var info = state.info.get(id);
    var entry = state.dom.get(id);
    if (!node || !info || !entry) { return; }
    editingId = id;

    var zoom = state.viewport.z;
    var pos = state.positions.get(id);
    var svgRect = svg.getBoundingClientRect();
    var wrapRect = canvasWrap.getBoundingClientRect();
    var labelWidth = (info.labelWidth || info.width) * zoom;
    var labelHeight = (info.labelHeight || info.height) * zoom;
    var width = labelWidth + 24;
    var height = labelHeight + 6;
    var left = svgRect.left - wrapRect.left + state.viewport.x + ((pos.x || 0) + (info.labelLeft || 0)) * zoom;
    var top = svgRect.top - wrapRect.top + state.viewport.y + ((pos.y || 0) + (info.labelTop || 0)) * zoom;
    if (info.anchor === "end") { left = left + labelWidth - width; }
    else if (info.anchor === "middle") { left = left + labelWidth / 2 - width / 2; }

    var computed = window.getComputedStyle(entry.text);
    editorInput.style.left = Math.round(left) + "px";
    editorInput.style.top = Math.round(top) + "px";
    editorInput.style.width = Math.round(width) + "px";
    editorInput.style.height = Math.round(height) + "px";
    editorInput.style.fontSize = (info.size * zoom) + "px";
    editorInput.style.fontWeight = computed.fontWeight;
    editorInput.style.fontFamily = computed.fontFamily;
    editorInput.style.color = computed.fill;
    editorInput.style.textAlign = info.anchor === "end" ? "right" : (info.anchor === "middle" ? "center" : "left");
    editorInput.style.lineHeight = Math.round(height) + "px";
    editorInput.value = node.text;
    editorInput.hidden = false;
    // The label steps aside while it is being written.
    entry.text.style.visibility = "hidden";
    editingOpenedAt = Date.now();
    // The browser moves the focus to the pressed element after the pointer
    // down, so the editor is focused a tick later.
    window.setTimeout(function () {
      if (editingId === null) { return; }
      editorInput.focus();
      editorInput.select();
    }, 0);
  }

  function endEdit() {
    if (editingId === null) { return; }
    var entry = state.dom.get(editingId);
    if (entry) { entry.text.style.visibility = ""; }
  }

  function commitEdit() {
    if (editingId === null) { return; }
    var id = editingId;
    editingId = null;
    editorInput.hidden = true;
    endEdit();
    var value = editorInput.value.trim();
    var node = state.nodes.get(id);
    if (!node || !value || value === node.text) { return; }
    pushHistory();
    mutate("PATCH", "/api/nodes/" + id, { text: value }, function () {
      node.text = value;
      syncDom();
    });
  }

  editorInput.addEventListener("keydown", function (event) {
    if (event.key === "Enter") { event.preventDefault(); commitEdit(); }
    if (event.key === "Escape") {
      editingId = null;
      editorInput.hidden = true;
      endEdit();
    }
  });
  editorInput.addEventListener("blur", function () {
    // The blur that comes right after opening is the browser moving the
    // focus to the pressed node, not the user leaving the field.
    if (Date.now() - editingOpenedAt < 400) { return; }
    commitEdit();
  });

  /* ------------------------------------------------------------------ */
  /* mutations                                                          */
  /* ------------------------------------------------------------------ */

  function selectedNode() {
    var ids = Array.from(state.selected);
    return ids.length ? state.nodes.get(ids[0]) : null;
  }

  function addChild() {
    var node = selectedNode();
    var parent = node || rootNode();
    if (!parent) { return; }
    pushHistory();
    var tempId = optimisticAdd(parent.id, "New idea");
    api("POST", "/api/maps/" + MAP_ID + "/nodes", { parent_id: parent.id, text: "New idea" })
      .then(function (payload) {
        if (payload && payload.node) { promoteTemp(tempId, payload.node); }
        applyServerState(payload);
        state.selected = new Set([payload && payload.node ? payload.node.id : tempId]);
        syncDom();
      })
      .catch(function (err) {
        setStatus(err.message);
        removeLocal(tempId);
        load();
      });
  }

  function addSibling() {
    var node = selectedNode();
    if (!node) { return; }
    pushHistory();
    var tempId = optimisticAdd(node.parent_id, "New idea", (node.sort_order || 0) + 1);
    api("POST", "/api/maps/" + MAP_ID + "/nodes", {
      parent_id: node.parent_id,
      text: "New idea",
      sort_order: (node.sort_order || 0) + 1
    })
      .then(function (payload) {
        if (payload && payload.node) { promoteTemp(tempId, payload.node); }
        applyServerState(payload);
        state.selected = new Set([payload && payload.node ? payload.node.id : tempId]);
        syncDom();
      })
      .catch(function (err) {
        setStatus(err.message);
        removeLocal(tempId);
        load();
      });
  }

  function deleteSelected() {
    var node = selectedNode();
    if (!node) { return; }
    if (!window.confirm('Delete "' + node.text + '" and its children?')) { return; }
    pushHistory();
    removeLocal(node.id);
    syncDom();
    api("DELETE", "/api/nodes/" + node.id)
      .then(function (payload) { applyServerState(payload); })
      .catch(function (err) { setStatus(err.message); load(); });
  }

  function toggleCollapse() {
    var node = selectedNode();
    if (!node) { return; }
    pushHistory();
    var collapsed = !node.collapsed;
    node.collapsed = collapsed;
    descendantIds(node.id).forEach(function (id) {
      if (collapsed) { state.positions.delete(id); }
    });
    syncDom();
    api("PATCH", "/api/nodes/" + node.id, { collapsed: collapsed })
      .then(function (payload) { applyServerState(payload); })
      .catch(function (err) { setStatus(err.message); load(); });
  }

  function applyColor(field, value) {
    var ids = Array.from(state.selected);
    if (!ids.length) { return; }
    pushHistory();
    if (ids.length === 1) {
      mutate("PATCH", "/api/nodes/" + ids[0], { color: value });
      return;
    }
    Promise.all(ids.map(function (id) {
      return api("PATCH", "/api/nodes/" + id, { color: value });
    })).then(function () { return load(); }).catch(function (err) { setStatus(err.message); });
  }

  /* ------------------------------------------------------------------ */
  /* floating node toolbar: the nine actions of the specification        */
  /* ------------------------------------------------------------------ */

  function activeNode() {
    if (state.activeId === null || state.activeId === undefined) { return null; }
    return state.nodes.get(state.activeId) || null;
  }

  // Where the node is on the screen, in pixels of the canvas wrap.
  function nodeScreenBox(id) {
    var pos = state.positions.get(id);
    var info = state.info.get(id);
    if (!pos || !info) { return null; }
    var svgRect = svg.getBoundingClientRect();
    var wrapRect = canvasWrap.getBoundingClientRect();
    var zoom = state.viewport.z;
    return {
      left: svgRect.left - wrapRect.left + state.viewport.x + pos.x * zoom,
      top: svgRect.top - wrapRect.top + state.viewport.y + pos.y * zoom,
      width: info.width * zoom,
      height: info.lines * info.size * 1.35 * zoom
    };
  }

  function updateNodeToolbar() {
    if (!nodeToolbar) { return; }
    var node = activeNode();
    if (!node) {
      nodeToolbar.hidden = true;
      closePanel();
      return;
    }
    var box = nodeScreenBox(node.id);
    if (!box) { nodeToolbar.hidden = true; return; }
    nodeToolbar.hidden = false;
    var toolbarWidth = nodeToolbar.offsetWidth || 380;
    var toolbarHeight = nodeToolbar.offsetHeight || 44;
    var wrapRect = canvasWrap.getBoundingClientRect();
    var left = box.left + box.width / 2 - toolbarWidth / 2;
    var top = box.top - toolbarHeight - 12;
    // Above the node, or below it when there is no room left.
    if (top < 8) { top = box.top + box.height + 12; }
    left = clamp(left, 8, Math.max(8, wrapRect.width - toolbarWidth - 8));
    top = clamp(top, 8, Math.max(8, wrapRect.height - toolbarHeight - 8));
    nodeToolbar.style.left = Math.round(left) + "px";
    nodeToolbar.style.top = Math.round(top) + "px";
    if (nodePanel && !nodePanel.hidden) { positionPanel(); }
  }

  function positionPanel() {
    if (!nodePanel || nodePanel.hidden || !nodeToolbar) { return; }
    var wrapRect = canvasWrap.getBoundingClientRect();
    var toolbarRect = nodeToolbar.getBoundingClientRect();
    var width = nodePanel.offsetWidth || 240;
    var height = nodePanel.offsetHeight || 120;
    var left = toolbarRect.left - wrapRect.left;
    var top = toolbarRect.bottom - wrapRect.top + 8;
    if (left + width > wrapRect.width - 8) { left = wrapRect.width - width - 8; }
    if (top + height > wrapRect.height - 8) { top = toolbarRect.top - wrapRect.top - height - 8; }
    nodePanel.style.left = Math.max(8, Math.round(left)) + "px";
    nodePanel.style.top = Math.max(8, Math.round(top)) + "px";
  }

  function openPanel(build) {
    if (!nodePanel) { return; }
    while (nodePanel.firstChild) { nodePanel.removeChild(nodePanel.firstChild); }
    build(nodePanel);
    nodePanel.hidden = false;
    positionPanel();
  }

  function closePanel() {
    if (!nodePanel) { return; }
    nodePanel.hidden = true;
    while (nodePanel.firstChild) { nodePanel.removeChild(nodePanel.firstChild); }
  }

  function panelTitle(panel, text) {
    var title = document.createElement("h4");
    title.textContent = text;
    panel.appendChild(title);
    return title;
  }

  function panelNote(panel, text) {
    var note = document.createElement("p");
    note.className = "panel-note";
    note.textContent = text;
    panel.appendChild(note);
    return note;
  }

  function panelRow(panel, labelText) {
    var row = document.createElement("div");
    row.className = "panel-row";
    var label = document.createElement("label");
    label.textContent = labelText;
    row.appendChild(label);
    panel.appendChild(row);
    return row;
  }

  function patchNode(id, body) {
    pushHistory();
    return mutate("PATCH", "/api/nodes/" + id, body);
  }

  // 1. IA / Magia: the seam is there, the provider is not.
  function actionAi() {
    var node = activeNode();
    if (!node) { return; }
    setStatus("Consultando la IA…");
    api("POST", "/api/maps/" + MAP_ID + "/ai/suggest", { node_id: node.id })
      .then(function (payload) {
        openPanel(function (panel) {
          panelTitle(panel, "IA / Magia");
          panelNote(panel, String((payload && payload.suggestion) || ""));
        });
      })
      .catch(function (err) {
        var message = err.message === "ai_not_configured"
          ? "Esta instancia no tiene un proveedor de IA configurado. La acción queda lista para conectarse a uno."
          : err.message;
        setStatus(message);
        openPanel(function (panel) {
          panelTitle(panel, "IA / Magia");
          panelNote(panel, message);
        });
      });
  }

  // 2. Formato / Estilo: the fill and the colour of the text.
  function actionStyle() {
    var node = activeNode();
    if (!node) { return; }
    openPanel(function (panel) {
      panelTitle(panel, "Formato / Estilo");
      var fillRow = panelRow(panel, "Relleno");
      var fill = document.createElement("input");
      fill.type = "color";
      fill.value = node.color || "#ffffff";
      fill.addEventListener("change", function () {
        patchNode(node.id, { color: fill.value });
        closePanel();
      });
      fillRow.appendChild(fill);
      var textRow = panelRow(panel, "Texto");
      var textColor = document.createElement("input");
      textColor.type = "color";
      textColor.value = node.text_color || "#1f2933";
      textColor.addEventListener("change", function () {
        patchNode(node.id, { text_color: textColor.value });
        closePanel();
      });
      textRow.appendChild(textColor);
      var swatches = document.createElement("div");
      swatches.className = "swatches";
      SWATCH_COLORS.forEach(function (color) {
        var button = document.createElement("button");
        button.type = "button";
        button.className = "swatch";
        button.style.background = color;
        button.title = color;
        button.addEventListener("click", function () {
          patchNode(node.id, { color: color });
          closePanel();
        });
        swatches.appendChild(button);
      });
      panel.appendChild(swatches);
    });
  }

  // 3. Texto / Tipografía.
  function actionText() {
    var node = activeNode();
    if (!node) { return; }
    var info = state.info.get(node.id);
    openPanel(function (panel) {
      panelTitle(panel, "Texto / Tipografía");
      var sizeRow = panelRow(panel, "Tamaño");
      var size = document.createElement("input");
      size.type = "range";
      size.min = "12";
      size.max = "28";
      size.step = "0.5";
      size.value = String(node.font_size > 0 ? node.font_size : (info ? info.size : 15));
      var sizeValue = document.createElement("span");
      sizeValue.textContent = size.value;
      size.addEventListener("input", function () { sizeValue.textContent = size.value; });
      size.addEventListener("change", function () {
        patchNode(node.id, { font_size: parseFloat(size.value) });
        closePanel();
      });
      sizeRow.appendChild(size);
      sizeRow.appendChild(sizeValue);
      var weightRow = panelRow(panel, "Peso");
      var weight = document.createElement("select");
      ["400", "600", "700"].forEach(function (value) {
        var option = document.createElement("option");
        option.value = value;
        option.textContent = value;
        if (String(node.font_weight || "") === value) { option.selected = true; }
        weight.appendChild(option);
      });
      weight.addEventListener("change", function () {
        patchNode(node.id, { font_weight: parseInt(weight.value, 10) });
        closePanel();
      });
      weightRow.appendChild(weight);
    });
  }

  function askForUrl(label, current) {
    var url = window.prompt(label, current || "https://");
    if (url === null) { return null; }
    return url.trim();
  }

  // 4. Imagen.
  function actionImage() {
    var node = activeNode();
    if (!node) { return; }
    var url = askForUrl("URL de la imagen", node.image);
    if (url === null) { return; }
    patchNode(node.id, { image: url });
  }

  // 5. Adjunto.
  function actionAttach() {
    var node = activeNode();
    if (!node) { return; }
    var url = askForUrl("URL del archivo adjunto", node.attachment);
    if (url === null) { return; }
    patchNode(node.id, { attachment: url });
  }

  // 6. Enlace.
  function actionLink() {
    var node = activeNode();
    if (!node) { return; }
    var url = askForUrl("Enlace", node.url);
    if (url === null) { return; }
    patchNode(node.id, { url: url });
  }

  // 7. Conector / Relación.
  function actionRelation() {
    var node = activeNode();
    if (!node) { return; }
    openPanel(function (panel) {
      panelTitle(panel, "Conector / Relación");
      var list = document.createElement("div");
      list.className = "panel-list";
      var options = [];
      state.nodes.forEach(function (candidate) {
        if (candidate.id !== node.id) { options.push(candidate); }
      });
      options.sort(function (a, b) {
        return String(a.text).localeCompare(String(b.text));
      });
      options.forEach(function (candidate) {
        var label = String(candidate.text).split("\n")[0].slice(0, 48);
        var button = document.createElement("button");
        button.type = "button";
        button.className = "panel-item";
        button.textContent = label;
        button.addEventListener("click", function () {
          patchNode(node.id, { relation_to: candidate.id, relation_label: label });
          closePanel();
        });
        list.appendChild(button);
      });
      if (!options.length) { panelNote(panel, "No hay otros nodos en el mapa."); }
      panel.appendChild(list);
    });
  }

  // 8. Comentario / Nota.
  function actionComment() {
    var node = activeNode();
    if (!node) { return; }
    var note = window.prompt("Comentario / Nota", node.note || "");
    if (note === null) { return; }
    patchNode(node.id, { note: note });
  }

  // 9. Más opciones.
  function actionMore() {
    var node = activeNode();
    if (!node) { return; }
    openPanel(function (panel) {
      panelTitle(panel, "Más opciones");
      var list = document.createElement("div");
      list.className = "panel-list";
      function item(label, handler) {
        var button = document.createElement("button");
        button.type = "button";
        button.className = "panel-item";
        button.textContent = label;
        button.addEventListener("click", function () {
          closePanel();
          handler();
        });
        list.appendChild(button);
      }
      item(node.checked ? "Quitar tachado" : "Tachar", function () {
        patchNode(node.id, { checked: !node.checked });
      });
      if (node.type === "task") {
        item(node.checked ? "Desmarcar como hecha" : "Marcar como hecha", function () {
          patchNode(node.id, { checked: !node.checked });
        });
        item("Editar la tarea", function () { openTaskForm(node); });
      } else {
        item("Convertir en tarea", function () { openTaskForm(node); });
      }
      item("Duplicar", function () { duplicateNode(node); });
      item(node.collapsed ? "Expandir" : "Contraer", function () { toggleCollapse(); });
      item("Eliminar", function () { deleteSelected(); });
      panel.appendChild(list);
    });
  }

  // The task form: a due date, a measurable metric and a frequency.
  function openTaskForm(node) {
    openPanel(function (panel) {
      panelTitle(panel, node.type === "task" ? "Editar la tarea" : "Convertir en tarea");
      var dueRow = panelRow(panel, "Fecha límite");
      var due = document.createElement("input");
      due.type = "date";
      due.value = node.due_date || "";
      dueRow.appendChild(due);
      var metricRow = panelRow(panel, "Métrica");
      var metric = document.createElement("input");
      metric.type = "text";
      metric.value = node.metric || "";
      metric.placeholder = "3 veces por semana";
      metricRow.appendChild(metric);
      var freqRow = panelRow(panel, "Frecuencia");
      var freq = document.createElement("select");
      [["", "Sin frecuencia"], ["daily", "Diaria"], ["weekly", "Semanal"],
       ["monthly", "Mensual"], ["once", "Una vez"]].forEach(function (pair) {
        var option = document.createElement("option");
        option.value = pair[0];
        option.textContent = pair[1];
        if ((node.frequency || "") === pair[0]) { option.selected = true; }
        freq.appendChild(option);
      });
      freqRow.appendChild(freq);
      var save = document.createElement("button");
      save.type = "button";
      save.className = "tool wide";
      save.textContent = "Guardar la tarea";
      save.addEventListener("click", function () {
        closePanel();
        patchNode(node.id, {
          type: "task",
          due_date: due.value,
          metric: metric.value.trim(),
          frequency: freq.value
        });
      });
      panel.appendChild(save);
    });
  }

  function duplicateNode(node) {
    pushHistory();
    api("POST", "/api/maps/" + MAP_ID + "/nodes", {
      parent_id: node.parent_id,
      text: node.text,
      color: node.color,
      edge_color: node.edge_color,
      type: node.type,
      note: node.note,
      url: node.url,
      metric: node.metric,
      due_date: node.due_date,
      frequency: node.frequency
    }).then(function (payload) { applyServerState(payload); })
      .catch(function (err) { setStatus(err.message); load(); });
  }

  function toggleTask(id) {
    var node = state.nodes.get(id);
    if (!node) { return; }
    patchNode(id, { checked: !node.checked });
  }

  function addChildTo(id) {
    var parent = state.nodes.get(id);
    if (!parent) { return; }
    pushHistory();
    var tempId = optimisticAdd(parent.id, "New idea");
    api("POST", "/api/maps/" + MAP_ID + "/nodes", { parent_id: parent.id, text: "New idea" })
      .then(function (payload) {
        var newId = payload && payload.node ? payload.node.id : tempId;
        if (payload && payload.node) { promoteTemp(tempId, payload.node); }
        applyServerState(payload);
        state.selected = new Set([newId]);
        state.activeId = newId;
        syncDom();
        updateNodeToolbar();
      })
      .catch(function (err) {
        setStatus(err.message);
        removeLocal(tempId);
        load();
      });
  }

  var NODE_ACTIONS = {
    ai: actionAi,
    style: actionStyle,
    text: actionText,
    image: actionImage,
    attach: actionAttach,
    link: actionLink,
    relation: actionRelation,
    comment: actionComment,
    more: actionMore
  };

  if (nodeToolbar) {
    nodeToolbar.addEventListener("click", function (event) {
      var button = event.target.closest ? event.target.closest("button[data-action]") : null;
      if (!button) { return; }
      event.preventDefault();
      event.stopPropagation();
      var action = NODE_ACTIONS[button.getAttribute("data-action")];
      if (action) { action(); }
    });
  }

  document.addEventListener("pointerdown", function (event) {
    if (!nodePanel || nodePanel.hidden) { return; }
    if (nodePanel.contains(event.target)) { return; }
    if (nodeToolbar && nodeToolbar.contains(event.target)) { return; }
    closePanel();
  });

  /* ------------------------------------------------------------------ */
  /* history                                                             */
  /* ------------------------------------------------------------------ */

  function undo() {
    if (!state.undo.length) { return; }
    var snap = state.undo.pop();
    state.redo.push(snapshot());
    mutate("PUT", "/api/maps/" + MAP_ID + "/tree", { title: snap.title, root: snap.tree });
  }

  function redo() {
    if (!state.redo.length) { return; }
    var snap = state.redo.pop();
    state.undo.push(snapshot());
    mutate("PUT", "/api/maps/" + MAP_ID + "/tree", { title: snap.title, root: snap.tree });
  }

  /* ------------------------------------------------------------------ */
  /* export                                                             */
  /* ------------------------------------------------------------------ */

  // The stylesheet does not travel with an exported SVG, so the resolved
  // colours are written into the clone as plain attributes.
  function resolveExportStyles(clone) {
    var liveNodes = document.querySelectorAll("#layer-nodes > g.node");
    var cloneNodes = clone.querySelectorAll("#layer-nodes > g.node");
    for (var index = 0; index < cloneNodes.length; index++) {
      var live = liveNodes[index];
      var target = cloneNodes[index];
      if (!live || !target) { continue; }
      var liveText = live.querySelector("text");
      var cloneText = target.querySelector("text");
      if (liveText && cloneText) {
        var textStyle = window.getComputedStyle(liveText);
        cloneText.setAttribute("fill", textStyle.fill);
        cloneText.setAttribute("font-size", textStyle.fontSize);
        cloneText.setAttribute("font-family", textStyle.fontFamily);
        cloneText.setAttribute("font-weight", textStyle.fontWeight);
        cloneText.setAttribute("text-anchor", liveText.getAttribute("text-anchor") || "start");
      }
      var liveCircle = live.querySelector("circle");
      var cloneCircle = target.querySelector("circle");
      if (liveCircle && cloneCircle) {
        cloneCircle.setAttribute("fill", window.getComputedStyle(liveCircle).fill);
        cloneCircle.setAttribute("stroke", window.getComputedStyle(liveCircle).stroke);
        cloneCircle.setAttribute("stroke-width", liveCircle.getAttribute("stroke-width"));
        cloneCircle.setAttribute("r", liveCircle.getAttribute("r"));
      }
    }
  }

  function download(href, filename) {
    var link = document.createElement("a");
    link.href = href;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  }

  function exportPng() {
    if (!state.positions.size) { return; }
    var xs = [];
    var ys = [];
    state.positions.forEach(function (pos) { xs.push(pos.x); ys.push(pos.y); });
    var minX = Math.min.apply(null, xs) - NODE_W / 2 - 20;
    var minY = Math.min.apply(null, ys) - NODE_H / 2 - 20;
    var width = Math.max.apply(null, xs) + NODE_W / 2 + 20 - minX;
    var height = Math.max.apply(null, ys) + NODE_H / 2 + 20 - minY;

    var clone = svg.cloneNode(true);
    clone.setAttribute("width", width);
    clone.setAttribute("height", height);
    clone.setAttribute("viewBox", "0 0 " + width + " " + height);
    var cloneViewport = clone.querySelector("#viewport");
    if (cloneViewport) {
      cloneViewport.setAttribute("transform", "translate(" + -minX + "," + -minY + ") scale(1)");
    }
    var background = svgEl("rect", { "x": 0, "y": 0, "width": width, "height": height, "fill": "#ffffff" });
    clone.insertBefore(background, clone.firstChild);
    resolveExportStyles(clone);

    var xml = new XMLSerializer().serializeToString(clone);
    var blob = new Blob([xml], { type: "image/svg+xml;charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var image = new Image();
    image.onload = function () {
      var canvas = document.createElement("canvas");
      canvas.width = width * 2;
      canvas.height = height * 2;
      var ctx = canvas.getContext("2d");
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
      var link = document.createElement("a");
      link.download = (state.map ? state.map.title : "mindmap") + ".png";
      link.href = canvas.toDataURL("image/png");
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
    };
    image.onerror = function () { setStatus("PNG export failed"); };
    image.src = url;
  }

  /* ------------------------------------------------------------------ */
  /* toolbar + shortcuts                                                */
  /* ------------------------------------------------------------------ */

  function on(id, handler) {
    var element = document.getElementById(id);
    if (element) { element.addEventListener("click", handler); }
  }

  var SWATCH_COLORS = [
    "#e8f0fe", "#e6f4ea", "#fef7e0", "#fce8e6", "#f3e8fd",
    "#e0f2f1", "#fce4ec", "#e8eaf6", "#fff3e0", "#e0f7fa"
  ];

  function buildSwatches() {
    var container = document.getElementById("swatches");
    if (!container) { return; }
    SWATCH_COLORS.forEach(function (color) {
      var button = document.createElement("button");
      button.className = "swatch";
      button.style.background = color;
      button.title = color;
      button.setAttribute("type", "button");
      button.addEventListener("click", function () { applyColor("color", color); });
      container.appendChild(button);
    });
  }

  if (mapTitleEl) {
    mapTitleEl.addEventListener("click", renameMap);
    mapTitleEl.addEventListener("keydown", function (event) {
      if (event.key === "Enter" || event.key === " " || event.key === "Spacebar") {
        event.preventDefault();
        event.stopPropagation();
        renameMap();
      }
    });
  }

  on("btn-child", addChild);
  on("btn-sibling", addSibling);
  on("btn-delete", deleteSelected);
  on("btn-collapse", toggleCollapse);
  on("btn-undo", undo);
  on("btn-redo", redo);
  on("btn-make-root", function () {
    var node = selectedNode();
    if (!node) { return; }
    pushHistory();
    api("POST", "/api/nodes/" + node.id + "/flip")
      .then(function (payload) { applyServerState(payload); })
      .catch(function (err) { setStatus(err.message); });
  });
  function setBoxSelect(on) {
    state.boxSelect = !!on;
    var button = document.getElementById("btn-box-select");
    if (button) {
      button.classList.toggle("active", state.boxSelect);
      button.setAttribute("aria-pressed", state.boxSelect ? "true" : "false");
    }
    svg.classList.toggle("box-select", state.boxSelect);
    updateStatus();
  }
  on("btn-box-select", function () { setBoxSelect(!state.boxSelect); });
  on("btn-theme", function () {
    setTheme(currentTheme() === "dark" ? "light" : "dark");
  });
  on("btn-zoom-in", function () {
    var rect = svg.getBoundingClientRect();
    zoomAt(rect.left + rect.width / 2, rect.top + rect.height / 2, 1.2);
  });
  on("btn-zoom-out", function () {
    var rect = svg.getBoundingClientRect();
    zoomAt(rect.left + rect.width / 2, rect.top + rect.height / 2, 1 / 1.2);
  });
  on("btn-fit", fit);
  on("btn-grid", function () {
    setGrid(!currentGrid());
  });
  on("btn-export-json", function () {
    download("/api/maps/" + MAP_ID + "/export.json", (state.map ? state.map.title : "mindmap") + ".json");
  });
  on("btn-export-opml", function () {
    download("/api/maps/" + MAP_ID + "/export.opml", (state.map ? state.map.title : "mindmap") + ".opml");
  });
  on("btn-export-png", exportPng);
  on("btn-print", function () { window.print(); });

  var colorNode = document.getElementById("color-node");
  if (colorNode) {
    colorNode.addEventListener("change", function () { applyColor("color", colorNode.value); });
  }

  function isTypingTarget(target) {
    if (!target) { return false; }
    var tag = target.tagName ? target.tagName.toLowerCase() : "";
    if (tag === "input" || tag === "textarea" || tag === "select") { return true; }
    return !!target.isContentEditable;
  }

  document.addEventListener("keydown", function (event) {
    if (document.activeElement === editorInput) { return; }
    // Typing in a form field must never trigger the map shortcuts.
    if (isTypingTarget(event.target) || isTypingTarget(document.activeElement)) { return; }
    var meta = event.ctrlKey || event.metaKey;
    if (meta && event.key.toLowerCase() === "z") {
      event.preventDefault();
      if (event.shiftKey) { redo(); } else { undo(); }
      return;
    }
    if (meta && event.key.toLowerCase() === "y") { event.preventDefault(); redo(); return; }
    if (meta && event.key.toLowerCase() === "s") { event.preventDefault(); scheduleViewportSave(); return; }
    if (meta) { return; }
    if (event.key === "Escape") {
      if (marquee) { cancelMarquee(); return; }
      if (state.boxSelect) { setBoxSelect(false); return; }
      if (isCommentsOpen()) { setCommentsOpen(false); return; }
    }
    if (event.key === "Tab") { event.preventDefault(); addChild(); return; }
    if (event.key === "Enter") { event.preventDefault(); addSibling(); return; }
    if (event.key === "Delete" || event.key === "Backspace") { event.preventDefault(); deleteSelected(); }
  });

  window.addEventListener("beforeunload", function () {
    if (saveTimer) { clearTimeout(saveTimer); }
    api("PATCH", "/api/maps/" + MAP_ID, {
      viewport_x: state.viewport.x,
      viewport_y: state.viewport.y,
      viewport_zoom: state.viewport.z
    }).catch(function () { /* best effort */ });
  });

  /* ------------------------------------------------------------------ */
  /* boot                                                               */
  /* ------------------------------------------------------------------ */

  function load() {
    return api("GET", "/api/maps/" + MAP_ID).then(function (payload) {
      applyServerState(payload);
      if (!state.viewport.x && !state.viewport.y && state.viewport.z === 1) { fit(); }
    });
  }

  // Debug handle: lets you inspect the editor from the browser console.
  window.mindmap = {
    state: state,
    get drag() { return drag; },
    get pan() { return pan; },
    get marquee() { return marquee; },
    reload: load,
    api: api
  };

  buildSwatches();
  setGrid(storedGrid());
  setTheme(currentTheme());
  setCommentsOpen(false);
  load().catch(function (err) { setStatus("Could not load map: " + err.message); });
})();
