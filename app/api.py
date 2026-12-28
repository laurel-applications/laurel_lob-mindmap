"""JSON API blueprint."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from . import services
from .services import ServiceError

bp = Blueprint("api", __name__, url_prefix="/api")


def _payload() -> dict:
    return request.get_json(silent=True) or {}


def _not_found(what: str):
    return jsonify({"error": f"{what} not found"}), 404


def ai_provider():
    """The AI provider of this instance.

    No provider ships with the application, so the ``IA / Magia`` action of
    the editor has nothing to call. The seam is here: a provider only has to
    offer ``suggest(map_id, payload)`` to be plugged in.
    """
    return None


@bp.get("/maps")
def list_maps():
    return jsonify({"maps": [m.to_dict() for m in services.list_maps()]})


@bp.post("/maps")
def create_map():
    mind_map = services.create_map(_payload().get("title", "Untitled map"))
    return jsonify(mind_map.to_dict()), 201


@bp.get("/maps/<int:map_id>")
def get_map(map_id: int):
    mind_map = services.get_map(map_id)
    if mind_map is None:
        return _not_found("map")
    return jsonify(services.serialize_map(mind_map))


@bp.patch("/maps/<int:map_id>")
def update_map(map_id: int):
    mind_map = services.get_map(map_id)
    if mind_map is None:
        return _not_found("map")
    try:
        services.update_map(mind_map, _payload())
    except (TypeError, ValueError):
        return jsonify({"error": "invalid payload"}), 400
    return jsonify(mind_map.to_dict())


@bp.delete("/maps/<int:map_id>")
def delete_map(map_id: int):
    mind_map = services.get_map(map_id)
    if mind_map is None:
        return _not_found("map")
    services.delete_map(mind_map)
    return jsonify({"deleted": True})


@bp.post("/maps/<int:map_id>/duplicate")
def duplicate_map(map_id: int):
    mind_map = services.get_map(map_id)
    if mind_map is None:
        return _not_found("map")
    duplicate = services.duplicate_map(mind_map)
    return jsonify(services.serialize_map(duplicate)), 201


@bp.get("/maps/<int:map_id>/comments")
def list_comments(map_id: int):
    mind_map = services.get_map(map_id)
    if mind_map is None:
        return _not_found("map")
    return jsonify({"comments": [c.to_dict() for c in services.list_comments(mind_map)]})


@bp.post("/maps/<int:map_id>/comments")
def create_comment(map_id: int):
    mind_map = services.get_map(map_id)
    if mind_map is None:
        return _not_found("map")
    try:
        comment = services.add_comment(mind_map, _payload())
    except ServiceError as exc:
        return jsonify({"error": str(exc)}), 400
    payload = services.serialize_map(mind_map)
    payload["comment"] = comment.to_dict()
    return jsonify(payload), 201


@bp.delete("/maps/<int:map_id>/comments/<int:comment_id>")
def delete_comment(map_id: int, comment_id: int):
    mind_map = services.get_map(map_id)
    if mind_map is None:
        return _not_found("map")
    comment = services.get_comment(comment_id)
    if comment is None or comment.map_id != mind_map.id:
        return _not_found("comment")
    services.delete_comment(comment)
    payload = services.serialize_map(mind_map)
    payload["deleted"] = comment_id
    return jsonify(payload)


@bp.post("/maps/<int:map_id>/nodes")
def create_node(map_id: int):
    mind_map = services.get_map(map_id)
    if mind_map is None:
        return _not_found("map")
    try:
        node = services.create_node(mind_map, _payload())
    except ServiceError as exc:
        return jsonify({"error": str(exc)}), 400
    # The whole map comes back so the client never needs a second round trip.
    payload = services.serialize_map(mind_map)
    payload["node"] = node.to_dict()
    return jsonify(payload), 201


@bp.patch("/maps/<int:map_id>/nodes/positions")
def update_positions(map_id: int):
    mind_map = services.get_map(map_id)
    if mind_map is None:
        return _not_found("map")
    try:
        services.update_positions(mind_map, _payload().get("items") or [])
    except (TypeError, ValueError):
        return jsonify({"error": "invalid payload"}), 400
    return jsonify(services.serialize_map(mind_map))


@bp.patch("/nodes/<int:node_id>")
def update_node(node_id: int):
    node = services.get_node(node_id)
    if node is None:
        return _not_found("node")
    try:
        services.update_node(node, _payload())
    except ServiceError as exc:
        return jsonify({"error": str(exc)}), 400
    except (TypeError, ValueError):
        return jsonify({"error": "invalid payload"}), 400
    payload = services.serialize_map(node.map)
    payload["node"] = node.to_dict()
    return jsonify(payload)


@bp.post("/nodes/<int:node_id>/flip")
def flip_node(node_id: int):
    node = services.get_node(node_id)
    if node is None:
        return _not_found("node")
    try:
        services.flip_node(node)
    except ServiceError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(services.serialize_map(node.map))


@bp.delete("/nodes/<int:node_id>")
def delete_node(node_id: int):
    node = services.get_node(node_id)
    if node is None:
        return _not_found("node")
    mind_map = node.map
    removed = services.delete_node(node)
    payload = services.serialize_map(mind_map)
    payload["removed"] = removed
    return jsonify(payload)


@bp.post("/maps/<int:map_id>/arrange")
def arrange(map_id: int):
    mind_map = services.get_map(map_id)
    if mind_map is None:
        return _not_found("map")
    services.auto_arrange(mind_map)
    return jsonify(services.serialize_map(mind_map))


@bp.post("/maps/<int:map_id>/relayout")
def relayout(map_id: int):
    mind_map = services.get_map(map_id)
    if mind_map is None:
        return _not_found("map")
    positions = services.layout_for_map(mind_map)
    return jsonify(
        {"positions": {str(k): {"x": v[0], "y": v[1]} for k, v in positions.items()}}
    )


@bp.put("/maps/<int:map_id>/tree")
def replace_tree(map_id: int):
    mind_map = services.get_map(map_id)
    if mind_map is None:
        return _not_found("map")
    try:
        services.replace_map_tree(mind_map, _payload())
    except ServiceError as exc:
        return jsonify({"error": str(exc)}), 400
    except (TypeError, ValueError):
        return jsonify({"error": "invalid payload"}), 400
    return jsonify(services.serialize_map(mind_map))


@bp.get("/maps/<int:map_id>/export.json")
def export_json(map_id: int):
    mind_map = services.get_map(map_id)
    if mind_map is None:
        return _not_found("map")
    return jsonify(services.tree_from_nodes(mind_map))


@bp.get("/maps/<int:map_id>/export.opml")
def export_opml(map_id: int):
    mind_map = services.get_map(map_id)
    if mind_map is None:
        return _not_found("map")
    return services.export_opml(mind_map), 200, {"Content-Type": "text/xml; charset=utf-8"}


@bp.post("/maps/import-spec")
def import_spec():
    try:
        mind_map = services.import_spec(_payload())
    except ServiceError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(services.serialize_map(mind_map)), 201


@bp.post("/maps/<int:map_id>/ai/suggest")
def ai_suggest(map_id: int):
    """Ask the AI provider for a suggestion.

    There is no provider in this project: the answer is an honest "not
    configured" instead of an invented suggestion.
    """
    provider = ai_provider()
    if provider is None:
        return (
            jsonify(
                {
                    "error": "ai_not_configured",
                    "message": "No AI provider is configured for this instance.",
                }
            ),
            501,
        )
    return jsonify(provider.suggest(map_id, _payload()))


@bp.post("/maps/import")
def import_map():
    payload = _payload()
    try:
        mind_map = services.import_map(payload)
    except ServiceError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(services.serialize_map(mind_map)), 201
