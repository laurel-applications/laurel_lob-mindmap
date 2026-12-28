"""HTML page routes."""

from __future__ import annotations

from flask import Blueprint, redirect, render_template, request, url_for

from . import services

bp = Blueprint("views", __name__)


@bp.get("/")
def index():
    return render_template("index.html", maps=services.list_maps())


@bp.get("/maps/<int:map_id>")
def editor(map_id: int):
    mind_map = services.get_map(map_id)
    if mind_map is None:
        return render_template("missing.html", map_id=map_id), 404
    return render_template("editor.html", mind_map=mind_map)


@bp.post("/maps")
def create_map():
    title = request.form.get("title", "").strip() or "Untitled map"
    mind_map = services.create_map(title)
    return redirect(url_for("views.editor", map_id=mind_map.id))


@bp.post("/maps/<int:map_id>/delete")
def delete_map(map_id: int):
    mind_map = services.get_map(map_id)
    if mind_map is None:
        return render_template("missing.html", map_id=map_id), 404
    services.delete_map(mind_map)
    return redirect(url_for("views.index"))
