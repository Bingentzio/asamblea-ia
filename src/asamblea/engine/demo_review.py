"""A whole review with the demo connection, in an in-memory database.

Used by ``asamblea demo`` and handy as an example of how to drive the engine
from another program.
"""

from __future__ import annotations

from pathlib import Path

from asamblea.engine import minutes, reviews, workspaces
from asamblea.engine.bootstrap import open_database
from asamblea.engine.connections import list_connections
from asamblea.engine.runner import ReviewRunner


def run_demo_review(folder: Path, question: str, speaker_ids: list[str], rounds: int = 2) -> str:
    """Returns the Markdown minutes."""
    conn, _ = open_database(":memory:")
    try:
        workspace = workspaces.list_workspaces(conn)[0]
        demo = list_connections(conn, workspace.id)[0]
        project = workspaces.create_project(
            conn, workspace.id, "Demo", folders=[folder], default_connection_id=demo.id
        )
        review_id = reviews.convene(
            conn,
            reviews.ConveneRequest(
                project_id=project.id,
                question=question,
                review_type="code_review",
                agenda=[reviews.AgendaItemInput(title=question)],
                speaker_ids=speaker_ids,
                connection_id=demo.id,
                rounds=rounds,
                pause_between_rounds=False,
                # Without anyone to ask: the reading goes straight on to the assembly.
                assembly_after_reading=True,
            ),
        )
        state = ReviewRunner(conn).run(review_id)
        if state.status != "minutes_draft":
            raise RuntimeError(f"Demo review stopped: {state.status} {state.stop_reason}")
        return minutes.get_minutes(conn, review_id)["markdown"]
    finally:
        conn.close()
