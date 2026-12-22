-- Phase 1: workspaces, projects, tags, profiles and connections.

CREATE TABLE workspace (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    created_at  TEXT NOT NULL
);

-- Only the reference to a credential is stored here, never the secret itself.
CREATE TABLE connection (
    id              INTEGER PRIMARY KEY,
    workspace_id    INTEGER NOT NULL REFERENCES workspace (id) ON DELETE CASCADE,
    name            TEXT NOT NULL,
    kind            TEXT NOT NULL CHECK (kind IN ('demo', 'claude_api', 'openai_api', 'claude_code')),
    model           TEXT NOT NULL DEFAULT '',
    credential_ref  TEXT,
    config          TEXT NOT NULL DEFAULT '{}',
    created_at      TEXT NOT NULL,
    UNIQUE (workspace_id, name)
);

CREATE TABLE project (
    id                     INTEGER PRIMARY KEY,
    workspace_id           INTEGER NOT NULL REFERENCES workspace (id) ON DELETE CASCADE,
    name                   TEXT NOT NULL,
    context                TEXT NOT NULL DEFAULT '',
    default_connection_id  INTEGER REFERENCES connection (id) ON DELETE SET NULL,
    created_at             TEXT NOT NULL,
    UNIQUE (workspace_id, name)
);

-- Profile packs (for example "games") enabled for a project.
CREATE TABLE project_pack (
    project_id  INTEGER NOT NULL REFERENCES project (id) ON DELETE CASCADE,
    pack        TEXT NOT NULL,
    PRIMARY KEY (project_id, pack)
);

-- Fixed tags come from catalog/tags.yaml; the rest are created on the fly.
CREATE TABLE tag (
    slug        TEXT PRIMARY KEY,
    label       TEXT NOT NULL,
    is_fixed    INTEGER NOT NULL DEFAULT 0 CHECK (is_fixed IN (0, 1)),
    created_at  TEXT NOT NULL
);

-- Built-in profiles are loaded from profiles/*.yaml on every start and are read-only.
-- Copies and custom profiles live only here and are never overwritten by an update.
CREATE TABLE profile (
    id                 TEXT PRIMARY KEY,
    name               TEXT NOT NULL,
    role               TEXT NOT NULL DEFAULT '',
    category           TEXT NOT NULL,
    pack               TEXT,
    concerns           TEXT NOT NULL DEFAULT '',
    review_focus       TEXT NOT NULL DEFAULT '[]',
    experience         TEXT NOT NULL DEFAULT '',
    stubbornness       TEXT NOT NULL DEFAULT 'medium' CHECK (stubbornness IN ('low', 'medium', 'high')),
    sources            TEXT NOT NULL DEFAULT '[]',
    face_seed          TEXT NOT NULL,
    image_path         TEXT,
    is_builtin         INTEGER NOT NULL DEFAULT 0 CHECK (is_builtin IN (0, 1)),
    is_retired         INTEGER NOT NULL DEFAULT 0 CHECK (is_retired IN (0, 1)),
    source_profile_id  TEXT REFERENCES profile (id) ON DELETE SET NULL,
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL
);

CREATE TABLE profile_tag (
    profile_id  TEXT NOT NULL REFERENCES profile (id) ON DELETE CASCADE,
    tag_slug    TEXT NOT NULL REFERENCES tag (slug) ON DELETE CASCADE,
    PRIMARY KEY (profile_id, tag_slug)
);

CREATE INDEX profile_tag_by_tag ON profile_tag (tag_slug);
