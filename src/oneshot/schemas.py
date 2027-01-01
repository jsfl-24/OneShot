from datetime import UTC, datetime
from enum import Enum
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    Field,
    StrictBool,
    StringConstraints,
    field_validator,
    model_validator,
)


class ServiceDiagnostic(BaseModel):
    id: str
    label: str
    status: Literal["ready", "unavailable"]
    detail: str


class DiagnosticsResponse(BaseModel):
    services: list[ServiceDiagnostic]

# --- Enums ---

class ShotType(str, Enum):
    EXTREME_WIDE = "Extreme Wide"
    WIDE = "Wide"
    MEDIUM_WIDE = "Medium Wide"
    MEDIUM = "Medium"
    MEDIUM_CLOSE_UP = "Medium Close-Up"
    CLOSE_UP = "Close-Up"
    EXTREME_CLOSE_UP = "Extreme Close-Up"


class CameraAngle(str, Enum):
    EYE_LEVEL = "Eye Level"
    HIGH_ANGLE = "High Angle"
    LOW_ANGLE = "Low Angle"
    BIRDS_EYE = "Bird's Eye"
    DUTCH_ANGLE = "Dutch Angle"
    WORMS_EYE = "Worm's Eye"


class CameraMovement(str, Enum):
    STATIC = "Static"
    PAN = "Pan"
    TILT = "Tilt"
    DOLLY = "Dolly"
    TRACK = "Track"
    CRANE = "Crane"
    HANDHELD = "Handheld"


class ShotStatus(str, Enum):
    DRAFT = "draft"
    APPROVED = "approved"


# --- Project ---

class ProjectCreate(BaseModel):
    name: str
    description: str | None = None


class ProjectRead(BaseModel):
    id: int
    name: str
    description: str | None = None
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None = None


class ProjectRename(BaseModel):
    name: str = Field(min_length=1)
    description: str | None = None

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class ProjectSummary(ProjectRead):
    screenplay_count: int
    scene_count: int
    analyzed_scene_count: int
    shot_count: int
    scenes_with_shots: int


ProductionName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
ProductionText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
ProductionMinutes = Annotated[int, Field(strict=True, ge=0, le=1440)]


class ProductionWindow(BaseModel, extra="forbid"):
    start: AwareDatetime
    end: AwareDatetime

    @model_validator(mode="after")
    def validate_order(self):
        if self.end <= self.start:
            raise ValueError("The availability window must end after it starts.")
        return self


class ProductionActor(BaseModel, extra="forbid"):
    name: ProductionName
    characters: list[ProductionName] = Field(max_length=500)
    availability: list[ProductionWindow] | None = Field(max_length=500)


class ProductionLocation(BaseModel, extra="forbid"):
    name: ProductionName
    group: ProductionText
    availability: list[ProductionWindow] | None = Field(max_length=500)
    night_windows: list[ProductionWindow] | None = Field(max_length=500)


class ProductionEquipment(BaseModel, extra="forbid"):
    name: ProductionName
    availability: list[ProductionWindow] | None = Field(max_length=500)


class ProductionScene(BaseModel, extra="forbid"):
    scene_id: Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]
    minutes: ProductionMinutes
    setup_minutes: ProductionMinutes
    travel_minutes: ProductionMinutes
    look_change_minutes: ProductionMinutes
    looks: dict[ProductionName, ProductionText] = Field(max_length=500)
    equipment: list[ProductionName] = Field(default_factory=list, max_length=500)


ProductionCost = Annotated[int, Field(strict=True, ge=0, le=1_000_000_000_000)]


class ProductionBudget(BaseModel, extra="forbid"):
    cast_crew: ProductionCost | None = None
    locations: ProductionCost | None = None
    equipment: ProductionCost | None = None
    other: ProductionCost | None = None


class ProductionDay(BaseModel, extra="forbid"):
    id: ProductionName
    name: ProductionName
    call: AwareDatetime
    scene_ids: list[Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]] = Field(max_length=2000)
    confirmed: StrictBool
    checklist: list[Annotated[str, StringConstraints(min_length=1, max_length=4096)]] = Field(
        default_factory=list, max_length=10000,
    )
    budget: ProductionBudget | None = None


class ProductionTake(BaseModel, extra="forbid"):
    shot_ref: ProductionName
    number: Annotated[int, Field(strict=True, ge=1, le=9999)]
    result: Literal["usable", "preferred", "retake"]
    note: ProductionText | None = None


class ProductionSceneProgress(BaseModel, extra="forbid"):
    scene_id: Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]
    status: Literal["to_shoot", "in_progress", "complete"] = "to_shoot"
    takes: list[ProductionTake] = Field(default_factory=list, max_length=2000)

    @model_validator(mode="after")
    def validate_take_numbers(self):
        keys = {(" ".join(take.shot_ref.casefold().split()), take.number) for take in self.takes}
        if len(keys) != len(self.takes):
            raise ValueError("Take numbers must be unique per shot or slate reference in a scene.")
        return self


class ProductionDocument(BaseModel, extra="forbid"):
    actors: list[ProductionActor] = Field(default_factory=list, max_length=500)
    locations: list[ProductionLocation] = Field(default_factory=list, max_length=500)
    scenes: list[ProductionScene] = Field(default_factory=list, max_length=2000)
    days: list[ProductionDay] = Field(default_factory=list, max_length=1000)
    equipment: list[ProductionEquipment] = Field(default_factory=list, max_length=500)
    budget_currency: Literal["USD", "EUR", "GBP", "INR", "CAD", "AUD"] | None = None
    scene_progress: list[ProductionSceneProgress] = Field(default_factory=list, max_length=2000)

    @model_validator(mode="after")
    def validate_unique_entries(self):
        def normalized(value: str) -> str:
            return " ".join(value.casefold().split())

        equipment_names = {normalized(item.name): item.name for item in self.equipment}
        unique = {
            "Actor names": [normalized(actor.name) for actor in self.actors],
            "Characters assigned to actors": [normalized(name) for actor in self.actors for name in actor.characters],
            "Location names": [normalized(location.name) for location in self.locations],
            "Scene details": [scene.scene_id for scene in self.scenes],
            "Scene progress": [scene.scene_id for scene in self.scene_progress],
            "Shoot day IDs": [day.id for day in self.days],
            "Scene assignments": [scene_id for day in self.days for scene_id in day.scene_ids],
            "Equipment names": [normalized(item.name) for item in self.equipment],
        }
        for label, values in unique.items():
            if len(values) != len(set(values)):
                raise ValueError(f"{label} must be unique.")
        for scene in self.scenes:
            assigned = [normalized(name) for name in scene.equipment]
            if len(assigned) != len(set(assigned)) or any(name not in equipment_names for name in assigned):
                raise ValueError("Assign distinct equipment from this schedule to each scene.")
            scene.equipment = [equipment_names[name] for name in assigned]
        if self.budget_currency is None and any(
            day.budget is not None and day.budget.model_dump(exclude_none=True) for day in self.days
        ):
            raise ValueError("Choose a budget currency before entering costs.")
        return self


class ProductionState(BaseModel, extra="forbid"):
    version: int = Field(strict=True, ge=0, le=2**63 - 1)
    schedule: ProductionDocument


class CallSheetActorCall(BaseModel, extra="forbid"):
    name: ProductionName
    time: AwareDatetime


class CallSheetLook(BaseModel, extra="forbid"):
    name: ProductionName
    look: ProductionText


class CallSheetScene(BaseModel, extra="forbid"):
    scene_id: Annotated[int, Field(strict=True, ge=1)]
    start: AwareDatetime
    end: AwareDatetime
    location: ProductionName
    cast: list[CallSheetLook] = Field(max_length=500)
    exterior_night: StrictBool


class CallSheetRequest(BaseModel, extra="forbid"):
    version: Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)]
    day_id: ProductionName
    time_zone: ProductionName
    call: AwareDatetime
    wrap: AwareDatetime
    actor_calls: list[CallSheetActorCall] = Field(max_length=500)
    scenes: list[CallSheetScene] = Field(min_length=1, max_length=2000)


# --- Film Bible and scene breakdown ---

BibleCategory = Literal[
    "character", "location", "prop", "wardrobe", "vehicle", "lighting", "background",
    "special_requirement", "visual_style", "cinematography",
]
BibleSourceKind = Literal["manual", "screenplay", "analysis"]
PositiveInteger = Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]
BibleName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
BibleNote = Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]
BibleEvidence = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)
]
BibleRetryKey = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)
]
BreakdownSourceSnapshot = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


def _unique_bible_aliases(aliases: list[BibleName]) -> list[BibleName]:
    if len({alias.casefold() for alias in aliases}) != len(aliases):
        raise ValueError("Aliases must be distinct.")
    return aliases


BibleAliases = Annotated[list[BibleName], Field(max_length=32), AfterValidator(_unique_bible_aliases)]


def _utc_bible_timestamp(timestamp: datetime) -> datetime:
    if timestamp.tzinfo is None:
        return timestamp.replace(tzinfo=UTC)
    return timestamp.astimezone(UTC)


BibleTimestamp = Annotated[datetime, AfterValidator(_utc_bible_timestamp)]


class FilmBibleEntryFields(BaseModel, extra="forbid"):
    category: BibleCategory
    name: BibleName
    aliases: BibleAliases = Field(default_factory=list)
    description: BibleNote | None = None


class SceneElementFields(BaseModel, extra="forbid"):
    quantity: PositiveInteger | None = None
    notes: BibleNote | None = None
    source_kind: BibleSourceKind = "manual"
    evidence: BibleEvidence | None = None


class SceneElementCreateForScene(SceneElementFields):
    scene_id: PositiveInteger
    expected_source_snapshot: BreakdownSourceSnapshot | None = Field(default=None, exclude=True)


class FilmBibleEntryCreate(FilmBibleEntryFields):
    first_link: SceneElementCreateForScene | None = None
    retry_key: BibleRetryKey | None = None

    @model_validator(mode="after")
    def require_link_retry_key(self):
        if self.first_link is not None and self.retry_key is None:
            raise ValueError("Provide a retry key when creating an entry with a scene link.")
        return self


class FilmBibleEntryUpdate(BaseModel, extra="forbid"):
    expected_version: PositiveInteger
    category: BibleCategory | None = None
    name: BibleName | None = None
    aliases: BibleAliases | None = None
    description: BibleNote | None = None

    @field_validator("category", "name", "aliases", mode="before")
    @classmethod
    def reject_null_content(cls, value: object) -> object:
        if value is None:
            raise ValueError("This field cannot be null.")
        return value


class SceneElementAttach(SceneElementFields):
    entry_id: PositiveInteger
    expected_source_snapshot: BreakdownSourceSnapshot | None = Field(default=None, exclude=True)


class BibleSuggestion(BaseModel, extra="forbid"):
    category: BibleCategory
    name: BibleName
    quantity: PositiveInteger | None
    evidence: BibleEvidence | None
    inferred: bool
    source_kind: Literal["screenplay", "analysis"]


class BibleSuggestions(BaseModel):
    source_snapshot: BreakdownSourceSnapshot
    candidates: list[BibleSuggestion]


class BreakdownFact(BaseModel):
    entry_id: PositiveInteger
    entry_version: PositiveInteger
    category: BibleCategory
    name: str
    description: str | None
    link_id: PositiveInteger | None
    link_version: PositiveInteger | None
    quantity: PositiveInteger | None
    notes: str | None
    evidence: str | None


BreakdownExclusionReason = Literal[
    "entry_draft", "link_draft", "needs_review", "location_conflict", "scene_override",
    "context_limit",
]


class BreakdownExclusion(BaseModel):
    entry_id: PositiveInteger
    link_id: PositiveInteger | None
    category: BibleCategory
    name: str
    reason: BreakdownExclusionReason


class BreakdownContextLocation(BaseModel):
    name: str | None
    setting: Literal["INT", "EXT"] | None
    time_of_day: str | None


class BreakdownSceneContext(BaseModel):
    scene_id: PositiveInteger
    screenplay_id: PositiveInteger
    scene_number: int
    heading: str
    location: BreakdownContextLocation
    facts: list[BreakdownFact]
    excluded: list[BreakdownExclusion]
    truncated: bool


class BreakdownContext(BaseModel):
    scene: BreakdownSceneContext
    comparison: BreakdownSceneContext | None


class BreakdownAffectedShot(BaseModel):
    id: PositiveInteger
    scene_id: PositiveInteger
    ref: str
    status: ShotStatus
    storyboard: bool


class GenerationReview(BaseModel):
    scene_id: PositiveInteger
    plan_id: PositiveInteger | None
    plan_name: str
    status: Literal["unknown", "current", "stale"]
    reasons: list[str]


class BreakdownChangeReview(BreakdownContext):
    script_changed: bool
    cross_revision: bool
    affected_shots: list[BreakdownAffectedShot]
    generation_review: list[GenerationReview]


class SceneElementUpdate(BaseModel, extra="forbid"):
    expected_version: PositiveInteger
    quantity: PositiveInteger | None = None
    notes: BibleNote | None = None
    source_kind: BibleSourceKind | None = None
    evidence: BibleEvidence | None = None

    @field_validator("source_kind", mode="before")
    @classmethod
    def reject_null_source(cls, value: object) -> object:
        if value is None:
            raise ValueError("Source kind cannot be null.")
        return value


class FilmBibleEntryBackup(FilmBibleEntryFields, from_attributes=True):
    id: PositiveInteger
    status: Literal["draft"]
    version: PositiveInteger
    created_at: BibleTimestamp
    updated_at: BibleTimestamp


class SceneElementBackup(SceneElementFields, from_attributes=True):
    id: PositiveInteger
    scene_id: PositiveInteger
    entry_id: PositiveInteger
    source_snapshot: Annotated[str, StringConstraints(min_length=1, max_length=128)] | None
    status: Literal["draft"]
    version: PositiveInteger
    created_at: BibleTimestamp
    updated_at: BibleTimestamp


class FilmBibleEntryBackupV3(FilmBibleEntryBackup):
    status: Literal["draft", "approved"]


class SceneElementBackupV3(SceneElementBackup):
    status: Literal["draft", "approved"]
    approved_entry_version: PositiveInteger | None

    @model_validator(mode="after")
    def validate_approval(self):
        if (self.status == "approved") != (self.approved_entry_version is not None):
            raise ValueError("Confirmed scene links must record an approved entry version.")
        return self


class FilmBibleEntryRead(FilmBibleEntryBackupV3):
    project_id: PositiveInteger


class SceneElementRead(SceneElementBackupV3):
    screenplay_id: PositiveInteger
    scene_number: PositiveInteger
    scene_heading: str
    evidence_valid: bool
    needs_review: bool
    current_source_snapshot: str | None


class FilmBibleEntryDetail(FilmBibleEntryRead):
    usage: list[SceneElementRead]


class FilmBibleApprove(BaseModel, extra="forbid"):
    expected_version: PositiveInteger


class SceneElementConfirm(FilmBibleApprove):
    expected_entry_version: PositiveInteger
    expected_source_snapshot: Annotated[str, StringConstraints(min_length=1, max_length=128)] | None


class CarryScenePair(BaseModel, extra="forbid"):
    original_scene_id: PositiveInteger
    revision_scene_id: PositiveInteger


class BreakdownCarryPreviewRequest(BaseModel, extra="forbid"):
    original_screenplay_id: PositiveInteger
    revision_screenplay_id: PositiveInteger
    scenes: list[CarryScenePair] = Field(min_length=1)


class BreakdownCarryRequest(BreakdownCarryPreviewRequest):
    snapshot: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    link_ids: list[PositiveInteger] = Field(min_length=1)


class CarryLinkPreview(BaseModel):
    id: int
    entry_id: int
    name: str
    notes: str | None
    quantity: int | None
    evidence: str | None
    evidence_lost: bool


class CarryScenePreview(CarryScenePair):
    changed: bool
    occupied: bool
    links: list[CarryLinkPreview]


class BreakdownCarryPreview(BaseModel):
    snapshot: str
    scenes: list[CarryScenePreview]


# --- Project assets ---

AssetTargetKind = Literal["bible_entry", "shot", "storyboard"]
AssetMediaType = Literal[
    "image/png", "image/jpeg", "image/webp", "image/gif",
    "audio/mpeg", "audio/wav", "audio/ogg", "audio/flac",
    "application/pdf", "text/plain",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
]
AssetName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]


class AssetRename(BaseModel, extra="forbid"):
    name: AssetName


class AssetLinkCreate(BaseModel, extra="forbid"):
    target_kind: AssetTargetKind
    target_id: PositiveInteger


class AssetLinkRead(AssetLinkCreate):
    id: PositiveInteger
    label: str


class AssetMetadata(BaseModel):
    id: PositiveInteger
    name: AssetName
    filename: AssetName
    media_type: AssetMediaType
    byte_size: Annotated[int, Field(strict=True, ge=1, le=16 * 1024 * 1024)]


class AssetRead(AssetMetadata):
    project_id: PositiveInteger
    missing: bool
    links: list[AssetLinkRead]


class AssetBackup(AssetMetadata, extra="forbid"):
    created_at: BibleTimestamp
    source: str


class AssetLinkBackup(AssetLinkCreate):
    asset_id: PositiveInteger


class _ProjectBackupFields(BaseModel):
    project: ProjectCreate
    screenplays: list[dict]
    scenes: list[dict]
    shots: list[dict]
    constraints: list[dict]

    @model_validator(mode="before")
    @classmethod
    def require_integer_backup_version(cls, value: object) -> object:
        if isinstance(value, dict) and "version" in value and type(value["version"]) is not int:
            raise ValueError("Backup version must be an integer.")
        return value

    @model_validator(mode="before")
    @classmethod
    def require_asset_backup_version(cls, value: object) -> object:
        if isinstance(value, dict) and value.get("version") != 4 and (
            "assets" in value or "asset_links" in value
        ):
            raise ValueError("Project assets require backup version 4.")
        return value


class ProjectBackup(_ProjectBackupFields):
    version: Literal[1]

    @model_validator(mode="before")
    @classmethod
    def reject_mislabeled_catalogue(cls, value: object) -> object:
        if isinstance(value, dict) and {"bible_entries", "scene_elements"}.intersection(value):
            raise ValueError("Film Bible records require backup version 2 or newer.")
        return value


class ProjectBackupV2(_ProjectBackupFields):
    version: Literal[2]
    bible_entries: list[FilmBibleEntryBackup]
    scene_elements: list[SceneElementBackup]


class ProjectBackupV3(_ProjectBackupFields):
    version: Literal[3]
    bible_entries: list[FilmBibleEntryBackupV3]
    scene_elements: list[SceneElementBackupV3]


class ProjectBackupV4(_ProjectBackupFields):
    version: Literal[4]
    bible_entries: list[FilmBibleEntryBackupV3]
    scene_elements: list[SceneElementBackupV3]
    assets: list[AssetBackup]
    asset_links: list[AssetLinkBackup]


ProjectBackupDocument = Annotated[
    ProjectBackup | ProjectBackupV2 | ProjectBackupV3 | ProjectBackupV4,
    Field(discriminator="version"),
]


# --- Screenplay ---

class ScreenplayUpload(BaseModel):
    filename: str
    content: str  # raw extracted text


class ScreenplayAnalysisResult(BaseModel):
    one_liner: str
    genre: str
    story_abstract: str
    characters: list[str]


class ScreenplayResponse(BaseModel):
    id: int
    project_id: int
    filename: str
    format: str
    source_path: str
    one_liner: str | None = None
    genre: str | None = None
    story_abstract: str | None = None
    characters: list[str] = []
    analyzed: bool = False
    created_at: datetime


# --- Scene ---

class SceneAnalysisResult(BaseModel):
    characters: list[str]
    actions: list[str]
    dialogue: list[str]
    narrative_context: str


class Scene(BaseModel):
    id: str
    scene_number: int
    heading: str
    location: str
    time_of_day: str | None = None
    characters: list[str] = []
    actions: list[str] = []
    dialogue: list[str] = []
    narrative_context: str | None = None


class LocationUpdate(BaseModel, extra="forbid"):
    main_location: str | None
    setting: Literal["INT", "EXT"] | None

    @model_validator(mode="after")
    def validate_pair(self):
        if self.main_location is not None:
            self.main_location = self.main_location.strip()
            if not any(c.isalnum() for c in self.main_location):
                raise ValueError("Enter a main location")
        if (self.main_location is None) != (self.setting is None):
            raise ValueError("Set or reset both main location and setting")
        return self


class SceneRead(BaseModel):
    """Detected scene block from Phase 2 extraction (pre-analysis)."""

    id: int
    screenplay_id: int
    main_location: str
    setting: Literal["INT", "EXT"] | None
    requires_establishing: bool
    location_unresolved: bool
    scene_number: int
    director_order: int | None = None
    heading: str
    location: str
    time_of_day: str | None = None
    raw_text: str
    characters: list[str] = []
    actions: list[str] = []
    dialogue: list[str] = []
    narrative_context: str | None = None
    analyzed: bool = False


class SceneListResponse(BaseModel):
    screenplay_id: int
    total_scenes: int
    scenes: list[SceneRead]


class RevisionScenePair(BaseModel):
    original_scene_id: int
    revision_scene_id: int


class RevisionCarryRequest(BaseModel):
    original_screenplay_id: int
    scenes: list[RevisionScenePair] = Field(min_length=1)


class SceneOrderUpdate(BaseModel):
    scene_ids: list[int]


class SceneResponse(BaseModel):
    scenes: list[Scene]
    screenplay_id: str


# --- Production Constraints ---

class ConstraintValues(BaseModel):
    location_constraints: str | None = None
    camera_movement_allowed: list[CameraMovement] | None = None
    high_angle_possible: StrictBool | None = None
    low_angle_possible: StrictBool | None = None
    available_lenses: list[str] | None = None
    equipment_constraints: str | None = None
    director_preferences: str | None = None
    additional_notes: str | None = None


class ProductionConstraints(ConstraintValues, extra="forbid"):
    """Director input. Empty lists explicitly remove a restriction."""

    @field_validator("available_lenses")
    @classmethod
    def validate_lenses(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        if any(not lens.strip() for lens in values):
            raise ValueError("Each lens must be nonblank")
        return [lens.strip() for lens in values]


class ProjectConstraintsUpdate(ProductionConstraints):
    confirm: StrictBool = False


class SceneConstraintsSummary(BaseModel):
    scene_id: int
    scene_number: int
    screenplay_id: int
    overrides: dict


class ConstraintsRead(ConstraintValues):
    confirmed: bool
    missing_fields: list[str]
    overrides: dict
    scene_overrides: list[SceneConstraintsSummary] = Field(default_factory=list)


# --- Shot ---

def shot_ref(scene_number: int, shot_number: int) -> str:
    """Human-readable shot identifier, e.g. \"Scene 01 - Shot 03\"."""
    return f"Scene {scene_number:02d} - Shot {shot_number:02d}"


class AIShotData(BaseModel):
    """Structured LLM output for a single shot (before ids/status are assigned)."""

    is_establishing: StrictBool
    shot_type: ShotType
    camera_angle: CameraAngle
    lens: str = Field(min_length=1)
    camera_movement: CameraMovement
    duration: int = Field(ge=1, le=120)  # seconds, AI-suggested; always filmmaker-editable later
    characters: list[str] = []
    dialogue: str | None = None
    action: str = Field(min_length=1)
    visual_description: str = Field(min_length=1)
    continuity_notes: str | None = None
    director_notes: str | None = None


class OpeningReview(BaseModel, extra="forbid"):
    version: str
    first_shot_id: int | None
    new_shot: AIShotData | None = None


class OpeningState(BaseModel):
    version: str
    first_shot_id: int | None
    reason: str | None
    approved: bool


class Shot(BaseModel):
    id: int
    scene_id: int
    created_at: datetime | None = None
    scene_number: int  # for display only; derived from the linked scene
    shot_number: int
    position: int
    is_establishing: bool | None
    shot_type: ShotType
    camera_angle: CameraAngle
    lens: str
    camera_movement: CameraMovement
    duration: int  # seconds
    characters: list[str] = []
    dialogue: str | None = None
    action: str
    visual_description: str
    continuity_notes: str | None = None
    director_notes: str | None = None
    lighting_notes: str | None = None
    status: ShotStatus = ShotStatus.DRAFT
    ref: str = ""  # "Scene 01 - Shot 01"; filled by the service
    constraint_warnings: list[str] = Field(default_factory=list)


class ShotUndoRequest(BaseModel):
    before: list[Shot]
    expected: list[Shot]


class ShotListResponse(BaseModel):
    shots: list[Shot]
    scene_id: int
    scene_number: int
    scene_heading: str
    warnings: list[str] = []


class ReplacementPreviewRequest(BaseModel, extra="forbid"):
    scene_id: int | None = None
    screenplay_id: int | None = None

    @model_validator(mode="after")
    def require_one_target(self):
        if (self.scene_id is None) == (self.screenplay_id is None):
            raise ValueError("Specify exactly one of scene_id and screenplay_id")
        return self


class ReplacementScene(BaseModel):
    scene_id: int
    scene_number: int
    edited_count: int
    unknown_count: int


class ReplacementPreview(BaseModel):
    snapshot_id: str
    scenes: list[ReplacementScene]


class ShotBatchGenerateRequest(BaseModel):
    constraints: ProductionConstraints | None = None
    replace_existing: bool = False
    confirmed_snapshot_id: str | None = None

    @model_validator(mode="after")
    def require_replacement_for_confirmation(self):
        if self.confirmed_snapshot_id is not None and not self.replace_existing:
            raise ValueError("Confirmation requires replace_existing=true")
        return self


class ShotGenerateRequest(ShotBatchGenerateRequest):
    scene_id: int


class ShotReorderRequest(BaseModel):
    shot_ids: list[int]


class ShotUpdate(BaseModel):
    is_establishing: StrictBool | None = None
    shot_type: ShotType | None = None
    camera_angle: CameraAngle | None = None
    lens: str | None = None
    camera_movement: CameraMovement | None = None
    duration: int | None = None
    characters: list[str] | None = None
    dialogue: str | None = None
    action: str | None = None
    visual_description: str | None = None
    continuity_notes: str | None = None
    director_notes: str | None = None
    status: ShotStatus | None = None


SHOT_PRESETS = {
    "wide-24-static": (
        "Wide · 24 mm · Static",
        ShotUpdate(shot_type=ShotType.WIDE, camera_angle=CameraAngle.EYE_LEVEL,
                   camera_movement=CameraMovement.STATIC, lens="24mm"),
    ),
    "medium-35-handheld": (
        "Medium · 35 mm · Handheld",
        ShotUpdate(shot_type=ShotType.MEDIUM, camera_angle=CameraAngle.EYE_LEVEL,
                   camera_movement=CameraMovement.HANDHELD, lens="35mm"),
    ),
    "close-up-85-static": (
        "Close-Up · 85 mm · Static",
        ShotUpdate(shot_type=ShotType.CLOSE_UP, camera_angle=CameraAngle.EYE_LEVEL,
                   camera_movement=CameraMovement.STATIC, lens="85mm"),
    ),
}


class ShotPresetRead(BaseModel):
    key: str
    label: str


class ShotDraftUpdate(ShotUpdate):
    lighting_notes: str | None = None

    @field_validator("lighting_notes", "director_notes")
    @classmethod
    def normalize_notes(cls, value: str | None) -> str | None:
        return (value or "").strip() or None


class ShotDraftEditRequest(BaseModel):
    shot_ids: list[int] = Field(min_length=1)
    changes: ShotDraftUpdate | None = None
    preset: str | None = None

    @field_validator("changes", mode="before")
    @classmethod
    def validate_change(cls, value):
        fields = {
            "shot_type", "camera_angle", "lens", "camera_movement", "duration", "action",
            "visual_description", "lighting_notes", "director_notes",
        }
        if not isinstance(value, dict) or len(value) != 1 or value.keys() - fields:
            raise ValueError("Choose exactly one editable shot table field.")
        return value

    @model_validator(mode="after")
    def validate_edit(self):
        if (self.changes is None) == (self.preset is None):
            raise ValueError("Choose a single field change or a camera preset.")
        if self.preset is not None and self.preset not in SHOT_PRESETS:
            raise ValueError("Choose a known camera preset.")
        return self

    def shot_changes(self) -> dict:
        update = SHOT_PRESETS[self.preset][1] if self.preset is not None else self.changes
        assert update is not None
        return update.model_dump(exclude_unset=True)


class ShotPlanName(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class ShotPlanRead(ShotPlanName, from_attributes=True):
    id: int


# --- Storyboard ---

class StoryboardPromptText(BaseModel, extra="forbid"):
    prompt: str = Field(min_length=1, max_length=2000, pattern=r"\S")
    negative_prompt: str | None = Field(default=None, max_length=1000)


class StoryboardPrompt(StoryboardPromptText):
    shot_id: int


class StoryboardImage(BaseModel):
    shot_id: str
    prompt: str
    image_path: str
