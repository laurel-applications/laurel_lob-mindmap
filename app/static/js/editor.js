(function () {
  "use strict";

  var SVG_NS = "http://www.w3.org/2000/svg";
  var NODE_W = 180;
  var NODE_H = 56;
  var MIN_ZOOM = 0.15;
  var MAX_ZOOM = 4;

  var editorRoot = document.getElementById("editor");
  if (!editorRoot) { return; }
  var MAP_ID = parseInt(editorRoot.getAttribute("data-map-id"), 10);

  var svg = document.getElementById("canvas");
  var viewport = document.getElementById("viewport");
  var layerEdges = document.getElementById("layer-edges");
  var layerNodes = document.getElementById("layer-nodes");
  var editorInput = document.getElementById("node-editor");
  var statusEl = document.getElementById("status");
  var canvasWrap = document.getElementById("canvas-wrap");

  var state = {
    map: null,
    nodes: new Map(),
    positions: new Map(),
    selected: new Set(),
    viewport: { x: 0, y: 0, z: 1 },
    undo: [],
    redo: [],
    grid: false
  };

  var drag = null;   // active node drag
  var pan = null;    // active canvas pan

  /* ------------------------------------------------------------------ */
  /* helpers                                                            */
  /* ------------------------------------------------------------------ */

  function api(method, url, body) {
    var opts = { method: method, headers: { "Content-Type": "application/json" } };
    if (body !== undefined) { opts.body = JSON.stringify(body); }
    return fetch(url, opts).then(function (res) {
      if (!res.ok) {
        return res.text().then(function (t) {
          var message = t;
          try { message = JSON.parse(t).error || t; } catch (e) { /* keep text */ }
          throw new Error(message || res.statusText);
        });
      }
      var type = res.headers.get("content-type") || "";
      if (type.indexOf("application/json") === -1) { return res.text(); }
      return res.json();
    });
  }

  function svgEl(tag, attrs) {
    var node = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (key) { node.setAttribute(key, attrs[key]); });
    }
    return node;
  }

  function clamp(value, low, high) {
    return Math.min(high, Math.max(low, value));
  }

  function truncate(text, max) {
    text = text || "";
    return text.length > max ? text.slice(0, max - 1) + "…" : text;
  }

  function shade(hex, amount) {
    var value = (hex || "#ffffff").replace("#", "");
    if (value.length === 3) { value = value[0] + value[0] + value[1] + value[1] + value[2] + value[2]; }
    var num = parseInt(value, 16);
    if (isNaN(num)) { return "#000000"; }
    var r = clamp((num >> 16) + amount, 0, 255);
    var g = clamp(((num >> 8) & 255) + amount, 0, 255);
    var b = clamp((num & 255) + amount, 0, 255);
    return "#" + ((1 << 24) + (r << 16) + (g << 8) + b).toString(16).slice(1);
  }

  function setStatus(message) {
    if (statusEl) { statusEl.textContent = message; }
  }

  function updateStatus() {
    if (!statusEl) { return; }
    var parts = [
      (state.nodes.size || 0) + " nodes",
      "zoom " + Math.round(state.viewport.z * 100) + "%"
    ];
    if (state.selected.size) { parts.push(state.selected.size + " selected"); }
    if (state.undo.length) { parts.push("undo " + state.undo.length); }
    statusEl.textContent = parts.join("  ·  ");
  }

  /* ------------------------------------------------------------------ */
  /* tree helpers                                                       */
  /* ------------------------------------------------------------------ */

  function childrenOf(id) {
    var out = [];
    state.nodes.forEach(function (node) {
      if (node.parent_id === id) { out.push(node); }
    });
    out.sort(function (a, b) { return (a.sort_order - b.sort_order) || (a.id - b.id); });
    return out;
  }

  function rootNode() {
    var found = null;
    state.nodes.forEach(function (node) {
      if (node.parent_id === null || node.parent_id === undefined) { found = node; }
    });
    return found;
  }

  function descendantIds(id) {
    var out = [];
    var stack = childrenOf(id).map(function (n) { return n.id; });
    while (stack.length) {
      var current = stack.pop();
      out.push(current);
      childrenOf(current).forEach(function (n) { stack.push(n.id); });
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
        children: childrenOf(node.id).map(build)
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

  /* ------------------------------------------------------------------ */
  /* rendering                                                          */
  /* ------------------------------------------------------------------ */

  function render() {
    layerEdges.textContent = "";
    layerNodes.textContent = "";
    state.nodes.forEach(function (node) {
      var pos = state.positions.get(node.id);
      if (!pos) { return; }
      if (node.parent_id !== null && node.parent_id !== undefined) {
        var parentPos = state.positions.get(node.parent_id);
        if (parentPos) { layerEdges.appendChild(buildEdge(node, parentPos, pos)); }
      }
      layerNodes.appendChild(buildNode(node, pos));
    });
    applyTransform();
    updateStatus();
  }

  function buildEdge(child, parentPos, childPos) {
    var x1 = parentPos.x + NODE_W / 2;
    var y1 = parentPos.y;
    var x2 = childPos.x - NODE_W / 2;
    var y2 = childPos.y;
    var mid = (x1 + x2) / 2;
    var path = svgEl("path", {
      "class": "edge",
      "d": "M " + x1 + " " + y1 + " C " + mid + " " + y1 + ", " + mid + " " + y2 + ", " + x2 + " " + y2,
      "stroke": child.edge_color || "#9aa5b1",
      "data-edge": String(child.id)
    });
    return path;
  }

  function buildNode(node, pos) {
    var classes = "node";
    if (state.selected.has(node.id)) { classes += " selected"; }
    if (node.collapsed) { classes += " collapsed"; }
    var group = svgEl("g", {
      "class": classes,
      "data-id": String(node.id),
      "transform": "translate(" + (pos.x - NODE_W / 2) + "," + (pos.y - NODE_H / 2) + ")"
    });
    group.appendChild(svgEl("title", {})).textContent = node.text;
    var rect = svgEl("rect", {
      "width": NODE_W,
      "height": NODE_H,
      "rx": 10,
      "fill": node.color || "#ffffff",
      "stroke": shade(node.color || "#ffffff", -26)
    });
    group.appendChild(rect);
    var text = svgEl("text", {
      "x": NODE_W / 2,
      "y": NODE_H / 2,
      "fill": node.text_color || "#1f2933",
      "font-size": 13,
      "font-family": "Helvetica, Arial, sans-serif"
    });
    text.textContent = truncate(node.text, 22);
    group.appendChild(text);
    if (node.collapsed) {
      var badge = svgEl("text", {
        "class": "badge",
        "x": NODE_W / 2,
        "y": NODE_H / 2 + 19,
        "font-size": 10,
        "font-family": "Helvetica, Arial, sans-serif"
      });
      badge.textContent = "+" + childrenOf(node.id).length;
      group.appendChild(badge);
    }
    return group;
  }

  function applyTransform() {
    viewport.setAttribute(
      "transform",
      "translate(" + state.viewport.x + "," + state.viewport.y + ") scale(" + state.viewport.z + ")"
    );
  }

  /* ------------------------------------------------------------------ */
  /* zoom / pan                                                         */
  /* ------------------------------------------------------------------ */

  function zoomAt(clientX, clientY, factor) {
    var rect = svg.getBoundingClientRect();
    var mx = clientX - rect.left;
    var my = clientY - rect.top;
    var z = state.viewport.z;
    var newZ = clamp(z * factor, MIN_ZOOM, MAX_ZOOM);
    var wx = (mx - state.viewport.x) / z;
    var wy = (my - state.viewport.y) / z;
    state.viewport.x = mx - wx * newZ;
    state.viewport.y = my - wy * newZ;
    state.viewport.z = newZ;
    applyTransform();
    updateStatus();
  }

  function fit() {
    if (!state.positions.size) { return; }
    var xs = [], ys = [];
    state.positions.forEach(function (pos) { xs.push(pos.x); ys.push(pos.y); });
    var minX = Math.min.apply(null, xs) - NODE_W / 2;
    var minY = Math.min.apply(null, ys) - NODE_H / 2;
    var maxX = Math.max.apply(null, xs) + NODE_W / 2;
    var maxY = Math.max.apply(null, ys) + NODE_H / 2;
    var rect = svg.getBoundingClientRect();
    var z = clamp(
      Math.min(rect.width / (maxX - minX || 1), rect.height / (maxY - minY || 1)) * 0.9,
      MIN_ZOOM,
      1.5
    );
    state.viewport.z = z;
    state.viewport.x = rect.width / 2 - ((minX + maxX) / 2) * z;
    state.viewport.y = rect.height / 2 - ((minY + maxY) / 2) * z;
    applyTransform();
    updateStatus();
  }

  svg.addEventListener("wheel", function (event) {
    event.preventDefault();
    zoomAt(event.clientX, event.clientY, event.deltaY < 0 ? 1.1 : 1 / 1.1);
  }, { passive: false });

  svg.addEventListener("mousedown", function (event) {
    if (event.target.closest && event.target.closest("g.node")) { return; }
    if (event.button !== 0 && event.button !== 1) { return; }
    pan = { x: event.clientX, y: event.clientY, vx: state.viewport.x, vy: state.viewport.y };
    svg.classList.add("panning");
  });

  window.addEventListener("mousemove", function (event) {
    if (drag) {
      var dx = (event.clientX - drag.startX) / state.viewport.z;
      var dy = (event.clientY - drag.startY) / state.viewport.z;
      drag.ids.forEach(function (id) {
        var origin = drag.origins.get(id);
        if (!origin) { return; }
        state.positions.set(id, { x: origin.x + dx, y: origin.y + dy });
      });
      render();
      return;
    }
    if (pan) {
      state.viewport.x = pan.vx + (event.clientX - pan.x);
      state.viewport.y = pan.vy + (event.clientY - pan.y);
      applyTransform();
    }
  });

  window.addEventListener("mouseup", function (event) {
    if (drag) { finishDrag(event); }
    if (pan) { pan = null; svg.classList.remove("panning"); }
  });

  /* ------------------------------------------------------------------ */
  /* selection and dragging                                             */
  /* ------------------------------------------------------------------ */

  layerNodes.addEventListener("mousedown", function (event) {
    var group = event.target.closest ? event.target.closest("g.node") : null;
    if (!group) { return; }
    var id = parseInt(group.getAttribute("data-id"), 10);
    if (event.shiftKey) {
      if (state.selected.has(id)) { state.selected.delete(id); } else { state.selected.add(id); }
    } else if (!state.selected.has(id)) {
      state.selected = new Set([id]);
    }
    render();
    beginDrag(event, id);
  });

  layerNodes.addEventListener("dblclick", function (event) {
    var group = event.target.closest ? event.target.closest("g.node") : null;
    if (!group) { return; }
    event.preventDefault();
    beginEdit(parseInt(group.getAttribute("data-id"), 10));
  });

  function beginDrag(event, id) {
    var ids = [id].concat(descendantIds(id));
    var origins = new Map();
    ids.forEach(function (nodeId) {
      var pos = state.positions.get(nodeId);
      if (pos) { origins.set(nodeId, { x: pos.x, y: pos.y }); }
    });
    drag = {
      id: id,
      ids: ids,
      origins: origins,
      startX: event.clientX,
      startY: event.clientY,
      moved: false
    };
    svg.classList.add("dragging");
  }

  function finishDrag(event) {
    var current = drag;
    drag = null;
    svg.classList.remove("dragging");
    if (!current) { return; }
    var dx = (event.clientX - current.startX) / state.viewport.z;
    var dy = (event.clientY - current.startY) / state.viewport.z;
    if (Math.abs(dx) < 3 && Math.abs(dy) < 3) { return; }

    var target = document.elementFromPoint(event.clientX, event.clientY);
    var targetGroup = target && target.closest ? target.closest("g.node") : null;
    if (targetGroup) {
      var targetId = parseInt(targetGroup.getAttribute("data-id"), 10);
      if (targetId !== current.id && descendantIds(current.id).indexOf(targetId) === -1) {
        pushHistory();
        api("PATCH", "/api/nodes/" + current.id, { parent_id: targetId })
          .then(function (node) {
            state.nodes.set(node.id, node);
            return load();
          })
          .catch(function (err) { setStatus(err.message); });
        return;
      }
    }
    pushHistory();
    current.ids.forEach(function (nodeId) {
      var node = state.nodes.get(nodeId);
      if (!node) { return; }
      var origin = current.origins.get(nodeId);
      if (!origin) { return; }
      api("PATCH", "/api/nodes/" + nodeId, {
        pos_x: (node.pos_x || 0) + dx,
        pos_y: (node.pos_y || 0) + dy
      }).then(function (updated) {
        state.nodes.set(updated.id, updated);
        return load();
      }).catch(function (err) { setStatus(err.message); });
    });
  }

  /* ------------------------------------------------------------------ */
  /* inline text editing                                                */
  /* ------------------------------------------------------------------ */

  var editingId = null;

  function beginEdit(id) {
    var node = state.nodes.get(id);
    var pos = state.positions.get(id);
    if (!node || !pos) { return; }
    editingId = id;
    var svgRect = svg.getBoundingClientRect();
    var wrapRect = canvasWrap.getBoundingClientRect();
    var left = svgRect.left - wrapRect.left + pos.x * state.viewport.z - NODE_W / 2 * state.viewport.z;
    var top = svgRect.top - wrapRect.top + pos.y * state.viewport.z - NODE_H / 2 * state.viewport.z;
    editorInput.style.left = Math.round(left) + "px";
    editorInput.style.top = Math.round(top) + "px";
    editorInput.style.width = Math.round(NODE_W * state.viewport.z) + "px";
    editorInput.value = node.text;
    editorInput.hidden = false;
    editorInput.focus();
    editorInput.select();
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
    api("PATCH", "/api/nodes/" + id, { text: value })
      .then(function (updated) {
        state.nodes.set(updated.id, updated);
        render();
      })
      .catch(function (err) { setStatus(err.message); });
  }

  editorInput.addEventListener("keydown", function (event) {
    if (event.key === "Enter") { event.preventDefault(); commitEdit(); }
    if (event.key === "Escape") { editingId = null; editorInput.hidden = true; }
  });
  editorInput.addEventListener("blur", commitEdit);

  /* ------------------------------------------------------------------ */
  /* mutations                                                          */
  /* ------------------------------------------------------------------ */

  function selectedNode() {
    var ids = Array.from(state.selected);
    return ids.length ? state.nodes.get(ids[0]) : null;
  }

  function addChild() {
    var node = selectedNode();
    var root = rootNode();
    var parent = node || root;
    if (!parent) { return; }
    pushHistory();
    api("POST", "/api/maps/" + MAP_ID + "/nodes", { parent_id: parent.id, text: "New idea" })
      .then(function (created) {
        state.nodes.set(created.id, created);
        state.selected = new Set([created.id]);
        return load();
      })
      .catch(function (err) { setStatus(err.message); });
  }

  function addSibling() {
    var node = selectedNode();
    if (!node) { return; }
    pushHistory();
    api("POST", "/api/maps/" + MAP_ID + "/nodes", {
      parent_id: node.parent_id,
      text: "New idea",
      sort_order: (node.sort_order || 0) + 1
    })
      .then(function (created) {
        state.nodes.set(created.id, created);
        state.selected = new Set([created.id]);
        return load();
      })
      .catch(function (err) { setStatus(err.message); });
  }

  function deleteSelected() {
    var node = selectedNode();
    if (!node) { return; }
    if (!window.confirm('Delete "' + node.text + '" and its children?')) { return; }
    pushHistory();
    api("DELETE", "/api/nodes/" + node.id)
      .then(function () {
        state.selected = new Set();
        return load();
      })
      .catch(function (err) { setStatus(err.message); });
  }

  function toggleCollapse() {
    var node = selectedNode();
    if (!node) { return; }
    pushHistory();
    api("PATCH", "/api/nodes/" + node.id, { collapsed: !node.collapsed })
      .then(function (updated) {
        state.nodes.set(updated.id, updated);
        return load();
      })
      .catch(function (err) { setStatus(err.message); });
  }

  function applyColor(field, value) {
    state.selected.forEach(function (id) {
      var payload = {};
      payload[field] = value;
      api("PATCH", "/api/nodes/" + id, payload)
        .then(function (updated) { state.nodes.set(updated.id, updated); })
        .catch(function (err) { setStatus(err.message); });
    });
    setTimeout(load, 120);
  }

  function undo() {
    if (!state.undo.length) { return; }
    var snap = state.undo.pop();
    state.redo.push(snapshot());
    restore(snap);
  }

  function redo() {
    if (!state.redo.length) { return; }
    var snap = state.redo.pop();
    state.undo.push(snapshot());
    restore(snap);
  }

  function restore(snap) {
    api("PUT", "/api/maps/" + MAP_ID + "/tree", { title: snap.title, root: snap.tree })
      .then(function () { return load(); })
      .catch(function (err) { setStatus(err.message); });
  }

  function saveViewport() {
    api("PATCH", "/api/maps/" + MAP_ID, {
      viewport_x: state.viewport.x,
      viewport_y: state.viewport.y,
      viewport_zoom: state.viewport.z
    }).catch(function () { /* viewport persistence is best effort */ });
  }

  /* ------------------------------------------------------------------ */
  /* export                                                             */
  /* ------------------------------------------------------------------ */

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
    var xs = [], ys = [];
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
    var background = svgEl("rect", {
      "x": 0, "y": 0, "width": width, "height": height, "fill": "#ffffff"
    });
    clone.insertBefore(background, clone.firstChild);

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
      var name = (state.map ? state.map.title : "mindmap") + ".png";
      var link = document.createElement("a");
      link.download = name;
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

  on("btn-child", addChild);
  on("btn-sibling", addSibling);
  on("btn-delete", deleteSelected);
  on("btn-collapse", toggleCollapse);
  on("btn-undo", undo);
  on("btn-redo", redo);
  on("btn-zoom-in", function () { zoomAt(svg.getBoundingClientRect().left + 40, svg.getBoundingClientRect().top + 40, 1.2); });
  on("btn-zoom-out", function () { zoomAt(svg.getBoundingClientRect().left + 40, svg.getBoundingClientRect().top + 40, 1 / 1.2); });
  on("btn-fit", fit);
  on("btn-grid", function () {
    state.grid = !state.grid;
    svg.classList.toggle("grid", state.grid);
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
  var colorEdge = document.getElementById("color-edge");
  if (colorEdge) {
    colorEdge.addEventListener("change", function () { applyColor("edge_color", colorEdge.value); });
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
    if (meta && event.key.toLowerCase() === "s") { event.preventDefault(); saveViewport(); return; }
    if (meta) { return; }
    if (event.key === "Tab") { event.preventDefault(); addChild(); return; }
    if (event.key === "Enter") { event.preventDefault(); addSibling(); return; }
    if (event.key === "Delete" || event.key === "Backspace") { event.preventDefault(); deleteSelected(); }
  });

  window.addEventListener("beforeunload", saveViewport);

  /* ------------------------------------------------------------------ */
  /* boot                                                               */
  /* ------------------------------------------------------------------ */

  function load() {
    return api("GET", "/api/maps/" + MAP_ID).then(function (data) {
      state.map = data.map;
      state.nodes.clear();
      data.nodes.forEach(function (node) { state.nodes.set(node.id, node); });
      state.positions.clear();
      Object.keys(data.positions || {}).forEach(function (key) {
        state.positions.set(parseInt(key, 10), data.positions[key]);
      });
      state.viewport = {
        x: data.map.viewport_x || 0,
        y: data.map.viewport_y || 0,
        z: data.map.viewport_zoom || 1
      };
      render();
      if (!state.viewport.x && !state.viewport.y && state.viewport.z === 1) { fit(); }
    });
  }

  load().catch(function (err) { setStatus("Could not load map: " + err.message); });
})();
