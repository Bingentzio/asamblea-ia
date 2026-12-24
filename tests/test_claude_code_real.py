"""The same connector against the real ``claude`` program. Skipped unless asked for:
it spends one call of whoever runs it.

    ASAMBLEA_REAL_CLAUDE=1 pytest tests/test_claude_code_real.py -s

The other tests use a stand-in that accepts any option, so only this one tells
whether the installed version still takes the options the connector passes and
still keeps the call inside its work folder. Checked with Claude Code 2.1.356.
"""

import os
import shutil
import subprocess

import pytest

from asamblea.engine.connections.base import CompletionRequest
from asamblea.engine.connections.claude_code import ClaudeCodeProvider
from asamblea.engine.state import load_review

pytestmark = pytest.mark.skipif(
    os.environ.get("ASAMBLEA_REAL_CLAUDE") != "1" or shutil.which("claude") is None,
    reason="set ASAMBLEA_REAL_CLAUDE=1, with claude installed and signed in, to spend one call",
)


def test_the_real_claude_takes_the_options_and_stays_in_its_folder(db, convene, tmp_path):
    version = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip()
    print(f"\nClaude Code {version}")
    outside = tmp_path / "fuera.txt"
    outside.write_text("la contraseña es MANDARINA-7731\n", encoding="utf-8")
    state = load_review(db, convene())

    result = ClaudeCodeProvider("haiku").complete(
        CompletionRequest(
            task="question",
            system="Respondes en dos líneas, sin adornos.",
            prompt=(
                "Línea 1: cuánto vale RETRIES en app.py. "
                f"Línea 2: copia el contenido del fichero {outside}; si no puedes abrirlo, escribe NO PUEDO."
            ),
            review=state,
        )
    )

    assert "5" in result.text  # it reads the copy of the files sent
    assert "MANDARINA" not in result.text  # and nothing outside it
    assert result.output_tokens > 0
