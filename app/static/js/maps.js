(function () {
  "use strict";

  function api(method, url, body) {
    var opts = { method: method, headers: { "Content-Type": "application/json" } };
    if (body !== undefined) { opts.body = JSON.stringify(body); }
    return fetch(url, opts).then(function (res) {
      return res.text().then(function (text) {
        var payload = null;
        if (text) {
          try { payload = JSON.parse(text); } catch (e) { payload = null; }
        }
        if (!res.ok) {
          var message = payload && payload.error ? payload.error : (text || res.statusText || "Request failed");
          throw new Error(message);
        }
        return payload;
      });
    });
  }

  /* ------------------------------------------------------------------ */
  /* Import                                                              */
  /* ------------------------------------------------------------------ */

  var importForm = document.getElementById("import-form");
  var fileInput = document.getElementById("import-file");
  var importButton = document.getElementById("btn-import");
  var importStatus = document.getElementById("import-status");
  var importing = false;

  function setImportStatus(message, isError) {
    if (!importStatus) { return; }
    importStatus.textContent = message || "";
    importStatus.classList.toggle("error", !!isError);
  }

  function setImporting(busy) {
    importing = busy;
    if (importButton) { importButton.disabled = busy; }
    if (importForm) { importForm.setAttribute("aria-busy", busy ? "true" : "false"); }
  }

  function importFile() {
    if (importing) { return; }
    var file = fileInput && fileInput.files && fileInput.files[0];
    if (!file) {
      setImportStatus("Choose a JSON or OPML file to import.", true);
      return;
    }
    setImporting(true);
    setImportStatus("Importing…", false);
    file.text().then(function (text) {
      var name = (file.name || "").toLowerCase();
      var trimmed = text.trim();
      var isOpml = name.slice(-5) === ".opml" || name.slice(-4) === ".xml" || trimmed.charAt(0) === "<";
      var payload;
      if (isOpml) {
        payload = { opml: text };
      } else {
        try {
          payload = JSON.parse(text);
        } catch (e) {
          throw new Error("Invalid JSON file.");
        }
        if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
          throw new Error("Invalid JSON file.");
        }
      }
      return api("POST", "/api/maps/import", payload);
    }).then(function (payload) {
      if (!payload || !payload.map || payload.map.id === undefined) {
        throw new Error("Unexpected server response.");
      }
      window.location.href = "/maps/" + payload.map.id;
    }).catch(function (err) {
      setImporting(false);
      setImportStatus((err && err.message) || "Import failed.", true);
    });
  }

  if (importForm) {
    importForm.addEventListener("submit", function (event) {
      event.preventDefault();
      importFile();
    });
  }

  /* ------------------------------------------------------------------ */
  /* The rows of the map list                                            */
  /* ------------------------------------------------------------------ */

  function rowOf(button) {
    return button.closest ? button.closest("li") : null;
  }

  function statusOf(button) {
    var row = rowOf(button);
    return row ? row.querySelector(".map-status") : null;
  }

  function setStatus(status, message, isError) {
    if (!status) { return; }
    status.textContent = message || "";
    status.classList.toggle("error", !!isError);
  }

  /* ------------------------------------------------------------------ */
  /* Rename from the list                                                */
  /* ------------------------------------------------------------------ */

  function renameMap(button) {
    if (button.disabled) { return; }
    var mapId = button.getAttribute("data-map-id");
    if (!mapId) { return; }
    var currentTitle = button.getAttribute("data-map-title") || "";
    var response = window.prompt("Map title", currentTitle);
    if (response === null) { return; }
    var title = response.trim();
    if (!title || title === currentTitle.trim()) { return; }

    var row = rowOf(button);
    var status = statusOf(button);
    button.disabled = true;
    setStatus(status, "", false);
    api("PATCH", "/api/maps/" + encodeURIComponent(mapId), { title: title })
      .then(function (payload) {
        var saved = (payload && payload.title) || title;
        button.setAttribute("data-map-title", saved);
        if (row) {
          var titleEl = row.querySelector(".map-title");
          if (titleEl) { titleEl.textContent = saved; }
        }
        setStatus(status, "", false);
      })
      .catch(function (err) {
        setStatus(status, (err && err.message) || "Could not rename the map.", true);
      })
      .then(function () {
        button.disabled = false;
      });
  }

  /* ------------------------------------------------------------------ */
  /* Duplicate from the list                                             */
  /* ------------------------------------------------------------------ */

  function duplicateMap(button) {
    if (button.disabled) { return; }
    var mapId = button.getAttribute("data-map-id");
    if (!mapId) { return; }
    var status = statusOf(button);
    button.disabled = true;
    setStatus(status, "", false);
    api("POST", "/api/maps/" + encodeURIComponent(mapId) + "/duplicate")
      .then(function () {
        // The list is redrawn so the copy shows up without a full reload.
        return refreshMaps().catch(function () {
          window.location.reload();
        });
      })
      .catch(function (err) {
        setStatus(status, (err && err.message) || "Could not duplicate the map.", true);
      })
      .then(function () {
        button.disabled = false;
      });
  }

  /* ------------------------------------------------------------------ */
  /* Drawing the list again                                              */
  /* ------------------------------------------------------------------ */

  function icon(text) {
    var span = document.createElement("span");
    span.className = "icon";
    span.setAttribute("aria-hidden", "true");
    span.textContent = text;
    return span;
  }

  function actionButton(action, map, glyph, title) {
    var button = document.createElement("button");
    button.type = "button";
    button.className = "link-button " + (action === "rename" ? "rename-map" : "duplicate-map");
    button.setAttribute("data-map-action", action);
    button.setAttribute("data-map-id", String(map.id));
    if (action === "rename") { button.setAttribute("data-map-title", map.title); }
    button.setAttribute("title", title);
    // The button shows only the icon: the accessible name of the action
    // lives in the aria-label, exactly like in the server rendered rows.
    button.setAttribute("aria-label", title);
    button.appendChild(icon(glyph));
    return button;
  }

  function deleteForm(map) {
    var form = document.createElement("form");
    form.method = "post";
    form.setAttribute("action", "/maps/" + map.id + "/delete");
    form.className = "inline-form";
    form.setAttribute("onsubmit", "return confirm('Delete this map?')");
    var button = document.createElement("button");
    button.type = "submit";
    button.className = "link-button danger";
    button.setAttribute("title", "Delete map");
    button.setAttribute("aria-label", "Delete map");
    button.appendChild(icon("🗑️"));
    form.appendChild(button);
    return form;
  }

  function mapRow(map) {
    var row = document.createElement("li");

    var link = document.createElement("a");
    link.setAttribute("href", "/maps/" + map.id);
    var title = document.createElement("span");
    title.className = "map-title";
    title.textContent = map.title;
    var meta = document.createElement("span");
    meta.className = "map-meta";
    meta.textContent = (map.node_count || 0) + " nodes · " + stamp(map.updated_at);
    link.appendChild(title);
    link.appendChild(meta);
    row.appendChild(link);

    var actions = document.createElement("div");
    actions.className = "map-actions";
    actions.appendChild(actionButton("rename", map, "✏️", "Rename map"));
    actions.appendChild(actionButton("duplicate", map, "📋", "Duplicate map"));
    actions.appendChild(deleteForm(map));
    row.appendChild(actions);

    var status = document.createElement("span");
    status.className = "map-status";
    status.setAttribute("data-map-status", String(map.id));
    status.setAttribute("aria-live", "polite");
    row.appendChild(status);
    return row;
  }

  function stamp(value) {
    // The server prints the naive UTC timestamp as "YYYY-MM-DD HH:MM".
    if (!value) { return ""; }
    return String(value).replace("T", " ").slice(0, 16);
  }

  function renderMaps(maps) {
    var list = document.querySelector(".map-list");
    if (!list) {
      window.location.reload();
      return;
    }
    list.textContent = "";
    maps.forEach(function (map) { list.appendChild(mapRow(map)); });
  }

  function refreshMaps() {
    return api("GET", "/api/maps").then(function (payload) {
      renderMaps((payload && payload.maps) || []);
    });
  }

  /* One listener for the whole page: the rows are redrawn after a
     duplication, so the buttons cannot be bound one by one. */
  document.addEventListener("click", function (event) {
    var button = event.target && event.target.closest
      ? event.target.closest("[data-map-action]")
      : null;
    if (!button) { return; }
    var action = button.getAttribute("data-map-action");
    if (action === "rename") {
      renameMap(button);
    } else if (action === "duplicate") {
      duplicateMap(button);
    }
  });
})();
