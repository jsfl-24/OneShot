"""Database models (ORM tables).

Kept separate from API schemas in `schemas.py`.
"""

from datetime import UTC, datetime

from sqlalchemy import JSON, Column, Index, text
from sqlmodel import Field, SQLModel


class Project(SQLModel, table=True):
    __tablename__ = "projects"

    id: int | None = Field(default=None, primary_key=True)
    name: str
    description: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    archived_at: datetime | None = None


class ProjectAsset(SQLModel, table=True):
    __tablename__ = "project_assets"
    __table_args__ = ({"sqlite_autoincrement": True},)

    id: int | None = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="projects.id", index=True)
    name: str
    filename: str
    media_type: str
    byte_size: int
    storage_name: str = Field(unique=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class AssetLink(SQLModel, table=True):
    __tablename__ = "asset_links"
    __table_args__ = (
        Index("uq_asset_links_asset_target", "asset_id", "target_kind", "target_id", unique=True),
        Index("ix_asset_links_target", "target_kind", "target_id"),
        {"sqlite_autoincrement": True},
    )

    id: int | None = Field(default=None, primary_key=True)
    asset_id: int = Field(foreign_key="project_assets.id")
    target_kind: str
    target_id: int


class Screenplay(SQLModel, table=True):
    __tablename__ = "screenplays"

    id: int | None = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="projects.id", index=True)
    filename: str
    format: str
    source_path: str
    extracted_text: str
    one_liner: str | None = None
    genre: str | None = None
    story_abstract: str | None = None
    characters: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    analyzed: bool = Field(default=False)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ProductionSchedule(SQLModel, table=True):
    __tablename__ = "production_schedules"

    screenplay_id: int = Field(primary_key=True, foreign_key="screenplays.id")
    version: int
    data: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))


class Scene(SQLModel, table=True):
    __tablename__ = "scenes"
    __table_args__ = (
        Index("ix_scenes_screenplay_order", "screenplay_id", "scene_number", "id"),
    )

    id: int | None = Field(default=None, primary_key=True)
    screenplay_id: int = Field(foreign_key="screenplays.id", index=True)
    project_id: int = Field(foreign_key="projects.id", index=True)
    scene_number: int
    director_order: int | None = None
    heading: str
    location: str
    main_location_override: str | None = None
    setting_override: str | None = None
    time_of_day: str | None = None
    raw_text: str
    characters: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    actions: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    dialogue: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    narrative_context: str | None = None
    analyzed: bool = Field(default=False)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class FilmBibleEntry(SQLModel, table=True):
    __tablename__ = "film_bible_entries"
    __table_args__ = (
        Index("ix_film_bible_entries_project_category", "project_id", "category"),
        Index("uq_film_bible_entries_project_creation_key", "project_id", "creation_key", unique=True),
        {"sqlite_autoincrement": True},
    )

    id: int | None = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="projects.id")
    category: str
    name: str
    aliases: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    description: str | None = None
    status: str = "draft"
    version: int = 1
    creation_key: str | None = None
    creation_payload: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class SceneElement(SQLModel, table=True):
    __tablename__ = "scene_elements"
    __table_args__ = (
        Index("uq_scene_elements_scene_entry", "scene_id", "entry_id", unique=True),
        Index("ix_scene_elements_entry_id", "entry_id"),
        {"sqlite_autoincrement": True},
    )

    id: int | None = Field(default=None, primary_key=True)
    scene_id: int = Field(foreign_key="scenes.id")
    entry_id: int = Field(foreign_key="film_bible_entries.id")
    quantity: int | None = None
    notes: str | None = None
    source_kind: str = "manual"
    evidence: str | None = None
    source_snapshot: str | None = None
    approved_entry_version: int | None = None
    status: str = "draft"
    version: int = 1
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class AlternateShotPlan(SQLModel, table=True):
    __tablename__ = "alternate_shot_plans"
    __table_args__ = ({"sqlite_autoincrement": True},)

    id: int | None = Field(default=None, primary_key=True)
    scene_id: int = Field(foreign_key="scenes.id", index=True)
    name: str
    drafts: list[dict] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    generation_inputs: dict | None = Field(default=None, sa_column=Column(JSON(none_as_null=True)))


class Shot(SQLModel, table=True):
    __tablename__ = "shots"
    __table_args__ = (Index("ix_shots_scene_position", "scene_id", "position", "id"),)

    id: int | None = Field(default=None, primary_key=True)
    scene_id: int = Field(foreign_key="scenes.id", index=True)
    shot_number: int
    position: int = 0
    is_establishing: bool | None = None
    shot_type: str
    camera_angle: str
    lens: str
    camera_movement: str
    duration: int
    characters: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    dialogue: str | None = None
    action: str
    visual_description: str
    continuity_notes: str | None = None
    director_notes: str | None = None
    lighting_notes: str | None = None
    status: str = Field(default="draft")
    # NULL preserves unknown pre-migration history. AI drafts explicitly start False.
    manually_edited: bool | None = None
    generation_inputs: dict | None = Field(default=None, sa_column=Column(JSON(none_as_null=True)))
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ProductionConstraints(SQLModel, table=True):
    __tablename__ = "production_constraints"
    __table_args__ = (
        Index(
            "uq_constraints_default", "project_id",
            unique=True, sqlite_where=text("scene_id IS NULL"),
        ),
        Index(
            "uq_constraints_override", "project_id", "scene_id",
            unique=True, sqlite_where=text("scene_id IS NOT NULL"),
        ),
    )

    # Only explicitly provided fields are stored; NULL fields inherit from the
    # level below during the project -> scene merge.
    id: int | None = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="projects.id", index=True)
    scene_id: int | None = Field(default=None, foreign_key="scenes.id", index=True)
    location_constraints: str | None = None
    camera_movement_allowed: list[str] | None = Field(default=None, sa_column=Column(JSON))
    high_angle_possible: bool | None = None
    low_angle_possible: bool | None = None
    available_lenses: list[str] | None = Field(default=None, sa_column=Column(JSON))
    equipment_constraints: str | None = None
    director_preferences: str | None = None
    additional_notes: str | None = None
    # Only project defaults can be confirmed. Legacy settings require review.
    confirmed_at: datetime | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
