"""Flask CLI commands."""

from __future__ import annotations

import click

from . import services


@click.command("seed-mi-vida")
def seed_mi_vida() -> None:
    """Import the bundled Mi vida map when the database has no maps."""
    map_id = services.seed_mi_vida_if_empty()
    if map_id is None:
        click.echo("Nothing seeded: the database already holds a map.")
        return
    click.echo(f"Seeded the Mi vida map with id {map_id}.")
