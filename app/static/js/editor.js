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
  var ROOT_FONT = 20;
  var BRANCH_FONT = 15;
  var LEAF_FONT = 13.5;
  var ROOT_TEXT_COLOR = "#333333";
  var BRANCH_TEXT_COLOR = "#333333";
  var LEAF_TEXT_COLOR = "#3A3A3A";

  var root = document.getElementById("editor");
  if (!root) { return; }
  var MAP_ID = parseInt(root.getAttribute("data-map-id"), 10);

  var svg = document.getElementById("canvas");
  var viewport = document.getElementById("viewport");
  var layerEdges = document.getElementById("layer-edges");
  var layerNodes = document.getElementById("layer-nodes");
  var editorInput = document.getElementById("node-editor");
  var statusEl = document.getElementById("status");
  var canvasWrap = document.getElementById("canvas-wrap");

  var state = {
    map: null,
    nodes: new Map(),      // id -> node data
    positions: new Map(),  // id -> {x, y}
    children: new Map(),   // parentId -> [childId]
    info: new Map(),       // id -> drawing info (level, direction, width...)
    dom: new Map(),        // id -> {g, rect, text, badge, last}
    edges: new Map(),      // childId -> path element
    selected: new Set(),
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

  function updateStatus() {
    if (!statusEl) { return; }
    var parts = [state.nodes.size + " nodes", "zoom " + Math.round(state.viewport.z * 100) + "%"];
    var pinned = 0;
    state.nodes.forEach(function (node) { if (node.pinned) { pinned++; } });
    if (pinned) { parts.push(pinned + " pinned"); }
    if (state.selected.size) { parts.push(state.selected.size + " selected"); }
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
        sort_order: node.sort_order || 0,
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
    var current = node;
    while (current) {
      if (current.parent_id === null || current.parent_id === undefined) { return 0; }
      if (current.side) { return current.side; }
      current = state.nodes.get(current.parent_id);
    }
    return 1;
  }

  function nodeInfo(node) {
    var level = levelOf(node);
    var hasChildren = (state.children.get(node.id) || []).length > 0;
    var size = fontSizeFor(level);
    return {
      level: level,
      isRoot: level === 0,
      dir: directionOf(node),
      hasChildren: hasChildren,
      size: size,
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
    group.appendChild(title);
    group.appendChild(hit);
    group.appendChild(circle);
    group.appendChild(text);
    return { g: group, title: title, hit: hit, circle: circle, text: text, last: {} };
  }

  function updateNodeElement(entry, node, pos, info) {
    var last = entry.last;
    applyNodeTransform(entry, pos);

    // The label: one tspan per line.
    var lines = String(node.text || "").split("\n");
    if (last.label !== node.text) {
      while (entry.text.firstChild) { entry.text.removeChild(entry.text.firstChild); }
      lines.forEach(function (line, index) {
        var tspan = document.createElementNS(SVG_NS, "tspan");
        tspan.setAttribute("x", "0");
        tspan.setAttribute("dy", index === 0 ? "0" : String(info.size * 1.35));
        tspan.textContent = line;
        entry.text.appendChild(tspan);
      });
      entry.title.textContent = node.text;
      last.label = node.text;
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

    // The grab area follows the label.
    var left = anchor === "middle" ? x - info.width / 2 : (anchor === "end" ? x - info.width : x);
    var height = lines.length * info.size * 1.35;
    entry.hit.setAttribute("x", left - 4);
    entry.hit.setAttribute("y", y - height / 2 - 3);
    entry.hit.setAttribute("width", info.width + 8);
    entry.hit.setAttribute("height", height + 6);

    if (last.x !== x) { entry.text.setAttribute("x", x); last.x = x; }
    if (last.y !== y) { entry.text.setAttribute("y", y); last.y = y; }
    if (last.anchor !== anchor) { entry.text.setAttribute("text-anchor", anchor); last.anchor = anchor; }
    if (last.size !== info.size) { entry.text.setAttribute("font-size", info.size); last.size = info.size; }
    var weight = info.level === 0 ? "700" : (info.level === 1 ? "600" : "400");
    if (last.weight !== weight) { entry.text.setAttribute("font-weight", weight); last.weight = weight; }
    var fill = textColorFor(info.level);
    if (last.fill !== fill) { entry.text.setAttribute("fill", fill); last.fill = fill; }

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

    var cls = "node" + (state.selected.has(node.id) ? " selected" : "") +
      (node.collapsed ? " collapsed" : "") + (state.draggingId === node.id ? " dragging-node" : "");
    if (last.cls !== cls) { entry.g.setAttribute("class", cls); last.cls = cls; }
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
    // central label when the parent is the root).
    var exitX = (parentInfo.hasChildren && !parentInfo.isRoot)
      ? parentPos.x + dir * (CIRCLE_R + 1.5)
      : parentPos.x + dir * (parentInfo.width / 2 + 2);
    var exitY = parentPos.y;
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
    if (node && node.parent_id !== null && node.parent_id !== undefined) {
      updateEdgeForChild(node.parent_id);
    }
    childrenOf(id).forEach(function (childId) { updateEdgeForChild(childId); });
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

    applyTransform();
    updateStatus();
  }

  function applyTransform() {
    viewport.setAttribute(
      "transform",
      "translate(" + state.viewport.x + "," + state.viewport.y + ") scale(" + state.viewport.z + ")"
    );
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
    var pos = parentPos
      ? { x: parentPos.x + 270, y: parentPos.y + (siblings.length + 1) * 44 }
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
      selectNode(id, event.shiftKey);
      beginDrag(event, id);
      return;
    }
    pan = { x: event.clientX, y: event.clientY, vx: state.viewport.x, vy: state.viewport.y };
    svg.classList.add("panning");
  });

  svg.addEventListener("pointermove", function (event) {
    if (pointers.has(event.pointerId)) {
      pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    }
    if (pinch) { updatePinch(); return; }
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
    if (drag && event.pointerId === drag.pointerId) { finishDrag(event); }
  });

  function startPinch() {
    var points = Array.from(pointers.values());
    pinch = { distance: distance(points[0], points[1]) };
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
  /* selection and dragging                                             */
  /* ------------------------------------------------------------------ */

  function selectNode(id, additive) {
    if (additive) {
      if (state.selected.has(id)) { state.selected.delete(id); } else { state.selected.add(id); }
    } else if (!state.selected.has(id)) {
      state.selected = new Set([id]);
    }
    state.selected.forEach(function (selectedId) {
      var entry = state.dom.get(selectedId);
      if (!entry) { return; }
      var node = state.nodes.get(selectedId);
      var cls = "node" + (state.selected.has(selectedId) ? " selected" : "") +
        (node && node.collapsed ? " collapsed" : "");
      if (entry.last.cls !== cls) { entry.g.setAttribute("class", cls); entry.last.cls = cls; }
    });
    updateStatus();
  }

  function beginDrag(event, id) {
    // Pinned descendants stay where the user put them; the rest follows.
    var ids = [id].concat(descendantIds(id).filter(function (childId) {
      var child = state.nodes.get(childId);
      return child && !child.pinned;
    }));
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
      parentId: parentId,
      // Only direct children of the centre may change sides.
      isRootChild: !!(parent && parent.parent_id === null),
      startSide: startSide,
      side: 0,
      captured: false,
      raf: null
    };
    state.draggingId = id;
    var entry = state.dom.get(id);
    if (entry) {
      layerNodes.appendChild(entry.g);  // paint on top while dragging
      var cls = entry.g.getAttribute("class") + " dragging-node";
      entry.g.setAttribute("class", cls);
      entry.last.cls = cls;
    }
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
    var entry = state.dom.get(current.id);
    if (entry) {
      var cls = entry.g.getAttribute("class").replace(" dragging-node", "");
      entry.g.setAttribute("class", cls);
      entry.last.cls = cls;
    }
    var dx = current.delta.x;
    var dy = current.delta.y;
    if (Math.abs(dx) < 2 && Math.abs(dy) < 2) { return; }

    // Cross the centre: the branch changes sides and the tree re-balances.
    if (current.side !== 0) {
      pushHistory();
      api("PATCH", "/api/nodes/" + current.id, { side: current.side, pinned: false })
        .then(function (payload) { applyServerState(payload); })
        .catch(function (err) { setStatus(err.message); load(); });
      return;
    }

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

    // One request for the whole dragged branch: the node is pinned at the
    // exact spot it was dropped, its unpinned descendants follow it.
    var pos = state.positions.get(current.id);
    if (!pos) { return; }
    pushHistory();
    mutate("PATCH", "/api/nodes/" + current.id, {
      pos_x: pos.x,
      pos_y: pos.y,
      pinned: true
    });
  }

  /* ------------------------------------------------------------------ */
  /* inline text editing                                                */
  /* ------------------------------------------------------------------ */

  var editingId = null;
  var editingOpenedAt = 0;

  function beginEdit(id) {
    var node = state.nodes.get(id);
    var pos = state.positions.get(id);
    if (!node || !pos) { return; }
    editingId = id;
    var svgRect = svg.getBoundingClientRect();
    var wrapRect = canvasWrap.getBoundingClientRect();
    var left = svgRect.left - wrapRect.left + (pos.x - NODE_W / 2) * state.viewport.z;
    var top = svgRect.top - wrapRect.top + (pos.y - NODE_H / 2) * state.viewport.z;
    editorInput.style.left = Math.round(left) + "px";
    editorInput.style.top = Math.round(top) + "px";
    editorInput.style.width = Math.round(NODE_W * state.viewport.z) + "px";
    editorInput.style.height = Math.round(NODE_H * state.viewport.z) + "px";
    editorInput.value = node.text;
    editorInput.hidden = false;
    editingOpenedAt = Date.now();
    // The browser moves the focus to the pressed element after the pointer
    // down, so the editor is focused a tick later.
    window.setTimeout(function () {
      if (editingId === null) { return; }
      editorInput.focus();
      editorInput.select();
    }, 0);
  }

  function commitEdit() {
    if (editingId === null) { return; }
    var id = editingId;
    editingId = null;
    editorInput.hidden = true;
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
    if (event.key === "Escape") { editingId = null; editorInput.hidden = true; }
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

  on("btn-child", addChild);
  on("btn-sibling", addSibling);
  on("btn-delete", deleteSelected);
  on("btn-collapse", toggleCollapse);
  on("btn-undo", undo);
  on("btn-redo", redo);
  on("btn-arrange", function () {
    pushHistory();
    mutate("POST", "/api/maps/" + MAP_ID + "/arrange");
  });
  on("btn-make-root", function () {
    var node = selectedNode();
    if (!node) { return; }
    pushHistory();
    api("POST", "/api/nodes/" + node.id + "/flip")
      .then(function (payload) { applyServerState(payload); })
      .catch(function (err) { setStatus(err.message); });
  });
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
    svg.classList.toggle("grid");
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

  document.addEventListener("keydown", function (event) {
    if (document.activeElement === editorInput) { return; }
    var meta = event.ctrlKey || event.metaKey;
    if (meta && event.key.toLowerCase() === "z") {
      event.preventDefault();
      if (event.shiftKey) { redo(); } else { undo(); }
      return;
    }
    if (meta && event.key.toLowerCase() === "y") { event.preventDefault(); redo(); return; }
    if (meta && event.key.toLowerCase() === "s") { event.preventDefault(); scheduleViewportSave(); return; }
    if (meta) { return; }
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
    reload: load,
    api: api
  };

  buildSwatches();
  setTheme(currentTheme());
  load().catch(function (err) { setStatus("Could not load map: " + err.message); });
})();
