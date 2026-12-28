"""Database models: mind maps and their node trees."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .extensions import db


def utcnow() -> datetime:
    """Naive UTC timestamp, portable across SQLite and MySQL."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class MindMap(db.Model):
    """A mind map document."""

    __tablename__ = "mind_maps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="Untitled map")
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(nullable=False, default=utcnow, onupdate=utcnow)
    viewport_x: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    viewport_y: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    viewport_zoom: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)

    nodes: Mapped[list["Node"]] = relationship(
        "Node",
        back_populates="map",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )
    comments: Mapped[list["MapComment"]] = relationship(
        "MapComment",
        back_populates="map",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )

    @property
    def node_count(self) -> int:
        """How many nodes the map holds.

        The index template reads this attribute, so it has to live on the
        model and not only in the serialized dictionary.
        """
        return len(self.nodes)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "viewport_x": self.viewport_x,
            "viewport_y": self.viewport_y,
            "viewport_zoom": self.viewport_zoom,
            "node_count": self.node_count,
        }

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<MindMap id={self.id} title={self.title!r}>"


class Node(db.Model):
    """A single node of a mind map tree."""

    __tablename__ = "nodes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    map_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("mind_maps.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    parent_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("nodes.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    text: Mapped[str] = mapped_column(String(500), nullable=False, default="New idea")
    color: Mapped[str] = mapped_column(String(32), nullable=False, default="#FFFFFF")
    text_color: Mapped[str] = mapped_column(String(32), nullable=False, default="#1F2933")
    edge_color: Mapped[str] = mapped_column(String(32), nullable=False, default="#9AA5B1")
    pos_x: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    pos_y: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    pinned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    side: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    y_offset: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    collapsed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # --- task and note metadata ------------------------------------------- #
    type: Mapped[str] = mapped_column(String(16), nullable=False, default="node")
    checked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    due_date: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    metric: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    frequency: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    selected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    note: Mapped[str] = mapped_column(String(1000), nullable=False, default="")
    url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    attachment: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    image: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    # 0 means "use the size of the level".
    font_size: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    # 0 means "use the weight of the level".
    font_weight: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # A plain id (no foreign key): the node this one is related to.
    relation_to: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    relation_label: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(nullable=False, default=utcnow, onupdate=utcnow)

    map: Mapped["MindMap"] = relationship("MindMap", back_populates="nodes")
    parent: Mapped["Node | None"] = relationship(
        "Node",
        remote_side=[id],
        back_populates="children",
    )
    children: Mapped[list["Node"]] = relationship(
        "Node",
        back_populates="parent",
        passive_deletes=True,
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "map_id": self.map_id,
            "parent_id": self.parent_id,
            "text": self.text,
            "color": self.color,
            "text_color": self.text_color,
            "edge_color": self.edge_color,
            "pos_x": self.pos_x,
            "pos_y": self.pos_y,
            "pinned": self.pinned,
            "side": self.side,
            "y_offset": self.y_offset,
            "collapsed": self.collapsed,
            "sort_order": self.sort_order,
            "type": self.type,
            "checked": self.checked,
            "due_date": self.due_date,
            "metric": self.metric,
            "frequency": self.frequency,
            "selected": self.selected,
            "note": self.note,
            "url": self.url,
            "attachment": self.attachment,
            "image": self.image,
            "font_size": self.font_size,
            "font_weight": self.font_weight,
            "relation_to": self.relation_to,
            "relation_label": self.relation_label,
        }

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<Node id={self.id} text={self.text!r} parent={self.parent_id}>"


class MapComment(db.Model):
    """A brief reminder attached to a mind map."""

    __tablename__ = "map_comments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    map_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("mind_maps.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=utcnow)

    map: Mapped["MindMap"] = relationship("MindMap", back_populates="comments")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "map_id": self.map_id,
            "description": self.description,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<MapComment id={self.id} map={self.map_id}>"
