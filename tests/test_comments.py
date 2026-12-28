"""Tests for map comments: model, services, API and export/import."""

from datetime import datetime

import pytest

from app import services
from app.extensions import db
from app.models import MapComment


def _add_comment(client, map_id, description):
    return client.post(f"/api/maps/{map_id}/comments", json={"description": description})


# --------------------------------------------------------------------------- #
# Model
# --------------------------------------------------------------------------- #
def test_map_comment_defaults_and_to_dict(db_session):
    mind_map = services.create_map("With comments")
    comment = MapComment(map_id=mind_map.id)
    db_session.add(comment)
    db_session.commit()

    assert comment.description == ""
    assert comment.created_at is not None
    data = comment.to_dict()
    assert data["id"] == comment.id
    assert data["map_id"] == mind_map.id
    assert data["description"] == ""
    assert data["created_at"] == comment.created_at.isoformat()


def test_deleting_a_map_cascades_its_comments(db_session, sample_map):
    services.add_comment(sample_map, {"description": "Remember this"})
    assert db_session.query(MapComment).count() == 1

    services.delete_map(sample_map)

    assert db_session.query(MapComment).count() == 0


# --------------------------------------------------------------------------- #
# Services
# --------------------------------------------------------------------------- #
def test_add_comment_trims_and_persists(db_session, sample_map):
    comment = services.add_comment(sample_map, {"description": "  Buy milk  "})

    assert comment.id is not None
    assert comment.map_id == sample_map.id
    assert comment.description == "Buy milk"
    assert comment.created_at is not None
    assert [c.id for c in sample_map.comments] == [comment.id]


@pytest.mark.parametrize("description", ["", "   ", "x" * 501])
def test_add_comment_rejects_blank_or_too_long(db_session, sample_map, description):
    with pytest.raises(services.ServiceError):
        services.add_comment(sample_map, {"description": description})

    assert db_session.query(MapComment).count() == 0


def test_add_comment_accepts_the_maximum_length(db_session, sample_map):
    comment = services.add_comment(sample_map, {"description": "x" * 500})

    assert len(comment.description) == 500


def test_list_comments_returns_newest_first(db_session, sample_map):
    older = services.add_comment(sample_map, {"description": "Older"})
    newer = services.add_comment(sample_map, {"description": "Newer"})
    older.created_at = datetime(2026, 1, 1, 10, 0, 0)
    newer.created_at = datetime(2026, 1, 2, 10, 0, 0)
    db_session.commit()

    assert [c.description for c in services.list_comments(sample_map)] == ["Newer", "Older"]


def test_list_comments_breaks_timestamp_ties_by_id(db_session, sample_map):
    first = services.add_comment(sample_map, {"description": "First"})
    second = services.add_comment(sample_map, {"description": "Second"})
    stamp = datetime(2026, 1, 1, 10, 0, 0)
    first.created_at = stamp
    second.created_at = stamp
    db_session.commit()

    assert [c.id for c in services.list_comments(sample_map)] == [second.id, first.id]


def test_delete_comment_removes_only_that_comment(db_session, sample_map):
    keep = services.add_comment(sample_map, {"description": "Keep"})
    drop = services.add_comment(sample_map, {"description": "Drop"})

    services.delete_comment(drop)

    assert [c.id for c in services.list_comments(sample_map)] == [keep.id]


def test_serialize_map_includes_comments_newest_first(db_session, sample_map):
    older = services.add_comment(sample_map, {"description": "Older"})
    newer = services.add_comment(sample_map, {"description": "Newer"})
    older.created_at = datetime(2026, 1, 1, 10, 0, 0)
    newer.created_at = datetime(2026, 1, 2, 10, 0, 0)
    db_session.commit()

    payload = services.serialize_map(sample_map)

    assert [c["description"] for c in payload["comments"]] == ["Newer", "Older"]
    assert payload["comments"][0]["created_at"] == "2026-01-02T10:00:00"


# --------------------------------------------------------------------------- #
# API
# --------------------------------------------------------------------------- #
def test_api_add_comment_returns_the_map_and_the_comment(client, sample_map):
    response = _add_comment(client, sample_map.id, "  Call the bank  ")

    assert response.status_code == 201
    payload = response.get_json()
    assert payload["comment"]["description"] == "Call the bank"
    assert payload["comment"]["map_id"] == sample_map.id
    assert payload["comment"]["created_at"]
    assert [c["description"] for c in payload["comments"]] == ["Call the bank"]
    assert len(payload["nodes"]) == 3


@pytest.mark.parametrize("description", ["", "   ", "x" * 501])
def test_api_add_comment_rejects_invalid_descriptions(client, sample_map, description):
    response = _add_comment(client, sample_map.id, description)

    assert response.status_code == 400
    assert "error" in response.get_json()


def test_api_add_comment_on_an_unknown_map_returns_404(client):
    assert _add_comment(client, 4242, "Hello").status_code == 404


def test_api_list_comments(client, sample_map):
    _add_comment(client, sample_map.id, "One")
    _add_comment(client, sample_map.id, "Two")

    response = client.get(f"/api/maps/{sample_map.id}/comments")

    assert response.status_code == 200
    comments = response.get_json()["comments"]
    assert [c["description"] for c in comments] == ["Two", "One"]


def test_api_list_comments_on_an_unknown_map_returns_404(client):
    assert client.get("/api/maps/4242/comments").status_code == 404


def test_api_get_map_includes_comments(client, sample_map):
    _add_comment(client, sample_map.id, "Visible on load")

    payload = client.get(f"/api/maps/{sample_map.id}").get_json()

    assert [c["description"] for c in payload["comments"]] == ["Visible on load"]


def test_api_delete_comment_returns_the_map_and_the_deleted_id(client, sample_map):
    created = _add_comment(client, sample_map.id, "Keep").get_json()["comment"]
    doomed = _add_comment(client, sample_map.id, "Delete me").get_json()["comment"]

    response = client.delete(f"/api/maps/{sample_map.id}/comments/{doomed['id']}")

    assert response.status_code == 200
    payload = response.get_json()
    assert payload["deleted"] == doomed["id"]
    assert [c["id"] for c in payload["comments"]] == [created["id"]]


def test_api_delete_comment_from_another_map_returns_404(client, sample_map):
    other = services.create_map("Other")
    comment = _add_comment(client, sample_map.id, "Mine").get_json()["comment"]

    response = client.delete(f"/api/maps/{other.id}/comments/{comment['id']}")

    assert response.status_code == 404
    assert [c.description for c in services.list_comments(sample_map)] == ["Mine"]


def test_api_delete_unknown_comment_returns_404(client, sample_map):
    assert client.delete(f"/api/maps/{sample_map.id}/comments/4242").status_code == 404


def test_api_delete_comment_on_an_unknown_map_returns_404(client, sample_map):
    comment = _add_comment(client, sample_map.id, "Mine").get_json()["comment"]

    assert client.delete(f"/api/maps/4242/comments/{comment['id']}").status_code == 404


# --------------------------------------------------------------------------- #
# JSON export / import
# --------------------------------------------------------------------------- #
def test_json_export_includes_comments_and_import_round_trips(client, sample_map):
    comment = _add_comment(client, sample_map.id, "Round trip").get_json()["comment"]

    exported = client.get(f"/api/maps/{sample_map.id}/export.json").get_json()
    assert exported["comments"] == [
        {"description": "Round trip", "created_at": comment["created_at"]}
    ]

    response = client.post("/api/maps/import", json=exported)
    assert response.status_code == 201
    imported = response.get_json()
    assert [c["description"] for c in imported["comments"]] == ["Round trip"]
    assert imported["comments"][0]["created_at"] == comment["created_at"]
    assert len(imported["nodes"]) == 3


def test_import_json_normalises_aware_timestamps_to_naive_utc(client):
    response = client.post(
        "/api/maps/import",
        json={
            "title": "Timestamps",
            "root": {"text": "Root"},
            "comments": [
                {"description": "Aware", "created_at": "2026-01-02T03:04:05+02:00"},
                {"description": "Zulu", "created_at": "2026-01-02T03:04:05Z"},
                {"description": "Naive", "created_at": "2026-01-02T03:04:05"},
            ],
        },
    )

    assert response.status_code == 201
    comments = {c["description"]: c["created_at"] for c in response.get_json()["comments"]}
    assert comments["Aware"] == "2026-01-02T01:04:05"
    assert comments["Zulu"] == "2026-01-02T03:04:05"
    assert comments["Naive"] == "2026-01-02T03:04:05"


def test_import_json_skips_malformed_comments_and_falls_back_to_now(client):
    response = client.post(
        "/api/maps/import",
        json={
            "title": "Robust",
            "root": {"text": "Root"},
            "comments": [
                "not a dict",
                {"description": "   "},
                {"description": "x" * 501},
                {"description": "No timestamp"},
                {"description": "Bad timestamp", "created_at": "not-a-date"},
            ],
        },
    )

    assert response.status_code == 201
    comments = response.get_json()["comments"]
    assert sorted(c["description"] for c in comments) == ["Bad timestamp", "No timestamp"]
    assert all(c["created_at"] for c in comments)


def test_import_json_ignores_a_non_list_comments_field(client):
    response = client.post(
        "/api/maps/import",
        json={"title": "Bad comments", "root": {"text": "Root"}, "comments": "nope"},
    )

    assert response.status_code == 201
    assert response.get_json()["comments"] == []


# --------------------------------------------------------------------------- #
# OPML export / import
# --------------------------------------------------------------------------- #
def test_opml_export_includes_comments_and_import_round_trips(client, sample_map):
    comment = _add_comment(client, sample_map.id, "OPML reminder").get_json()["comment"]

    response = client.get(f"/api/maps/{sample_map.id}/export.opml")
    assert response.status_code == 200
    xml = response.data.decode()
    assert "<comments>" in xml
    assert 'description="OPML reminder"' in xml
    assert f'created_at="{comment["created_at"]}"' in xml

    parsed = services.parse_opml(xml)
    assert parsed["comments"] == [
        {"description": "OPML reminder", "created_at": comment["created_at"]}
    ]

    imported = client.post("/api/maps/import", json={"opml": xml})
    assert imported.status_code == 201
    payload = imported.get_json()
    assert [c["description"] for c in payload["comments"]] == ["OPML reminder"]
    assert payload["comments"][0]["created_at"] == comment["created_at"]
    assert len(payload["nodes"]) == 3


def test_parse_opml_without_comments_returns_an_empty_list():
    xml = (
        "<opml version='2.0'><head><title>Plain</title></head>"
        "<body><outline text='Root'/></body></opml>"
    )

    parsed = services.parse_opml(xml)

    assert parsed["comments"] == []


def test_import_opml_skips_malformed_comments(client):
    xml = (
        "<opml version='2.0'><head><title>OPML</title>"
        "<comments>"
        "<comment description='' created_at='2026-01-01T00:00:00'/>"
        "<comment description='Valid' created_at='2026-01-02T03:04:05+02:00'/>"
        "<comment description='Too long' created_at='2026-01-01T00:00:00'/>"
        "</comments></head>"
        "<body><outline text='Root'/></body></opml>"
    )
    # Make the third comment exceed the 500 character limit.
    xml = xml.replace("Too long", "x" * 501)

    response = client.post("/api/maps/import", json={"opml": xml})

    assert response.status_code == 201
    comments = response.get_json()["comments"]
    assert [c["description"] for c in comments] == ["Valid"]
    assert comments[0]["created_at"] == "2026-01-02T01:04:05"
