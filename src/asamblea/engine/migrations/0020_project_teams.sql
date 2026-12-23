-- The teams a project uses, one of them the usual: its members come chosen when convening.
CREATE TABLE project_team (
    project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    team_id    INTEGER NOT NULL REFERENCES team(id) ON DELETE CASCADE,
    is_usual   INTEGER NOT NULL DEFAULT 0 CHECK (is_usual IN (0, 1)),
    PRIMARY KEY (project_id, team_id)
);
CREATE UNIQUE INDEX project_team_usual ON project_team (project_id) WHERE is_usual = 1;
