-- Frozen SQLite schema from OneShot c13d31b, before M6.6.
CREATE TABLE production_constraints (
    id INTEGER NOT NULL,
    project_id INTEGER NOT NULL,
    scene_id INTEGER,
    location_constraints VARCHAR,
    camera_movement_allowed JSON,
    high_angle_possible BOOLEAN,
    low_angle_possible BOOLEAN,
    available_lenses JSON,
    equipment_constraints VARCHAR,
    director_preferences VARCHAR,
    additional_notes VARCHAR,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(project_id) REFERENCES projects (id),
    FOREIGN KEY(scene_id) REFERENCES scenes (id)
);
CREATE TABLE projects (
    id INTEGER NOT NULL,
    name VARCHAR NOT NULL,
    description VARCHAR,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id)
);
CREATE TABLE scenes (
    id INTEGER NOT NULL,
    screenplay_id INTEGER NOT NULL,
    project_id INTEGER NOT NULL,
    scene_number INTEGER NOT NULL,
    heading VARCHAR NOT NULL,
    location VARCHAR NOT NULL,
    time_of_day VARCHAR,
    raw_text VARCHAR NOT NULL,
    characters JSON,
    actions JSON,
    dialogue JSON,
    narrative_context VARCHAR,
    analyzed BOOLEAN NOT NULL,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(screenplay_id) REFERENCES screenplays (id),
    FOREIGN KEY(project_id) REFERENCES projects (id)
);
CREATE TABLE screenplays (
    id INTEGER NOT NULL,
    project_id INTEGER NOT NULL,
    filename VARCHAR NOT NULL,
    format VARCHAR NOT NULL,
    source_path VARCHAR NOT NULL,
    extracted_text VARCHAR NOT NULL,
    one_liner VARCHAR,
    genre VARCHAR,
    story_abstract VARCHAR,
    characters JSON,
    analyzed BOOLEAN NOT NULL,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(project_id) REFERENCES projects (id)
);
CREATE TABLE shots (
    id INTEGER NOT NULL,
    scene_id INTEGER NOT NULL,
    shot_number INTEGER NOT NULL,
    shot_type VARCHAR NOT NULL,
    camera_angle VARCHAR NOT NULL,
    lens VARCHAR NOT NULL,
    camera_movement VARCHAR NOT NULL,
    duration INTEGER NOT NULL,
    characters JSON,
    dialogue VARCHAR,
    action VARCHAR NOT NULL,
    visual_description VARCHAR NOT NULL,
    continuity_notes VARCHAR,
    director_notes VARCHAR,
    status VARCHAR NOT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(scene_id) REFERENCES scenes (id)
);
CREATE INDEX ix_production_constraints_project_id ON production_constraints (project_id);
CREATE INDEX ix_production_constraints_scene_id ON production_constraints (scene_id);
CREATE INDEX ix_scenes_project_id ON scenes (project_id);
CREATE INDEX ix_scenes_screenplay_id ON scenes (screenplay_id);
CREATE INDEX ix_screenplays_project_id ON screenplays (project_id);
CREATE INDEX ix_shots_scene_id ON shots (scene_id);
