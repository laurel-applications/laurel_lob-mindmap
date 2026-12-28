"""Flask CLI commands."""

from __future__ import annotations

import click
from flask.cli import with_appcontext

from . import services


@click.command("seed-mi-vida")
def seed_mi_vida() -> None:
    """Import the bundled Mi vida map when the database has no maps."""
    map_id = services.seed_mi_vida_if_empty()
    if map_id is None:
        click.echo("Nothing seeded: the database already holds a map.")
        return
    click.echo(f"Seeded the Mi vida map with id {map_id}.")


@click.command("create-schema")
@with_appcontext
def create_schema_command() -> None:
    """Create the tables of the database (the manual migration).

    The application never migrates the database on its own: this command is
    the way to prepare a fresh database, and it is always a deliberate step.
    """
    from flask import current_app

    from . import create_schema as create

    create(current_app._get_current_object())
    click.echo("The schema of the database is ready.")
