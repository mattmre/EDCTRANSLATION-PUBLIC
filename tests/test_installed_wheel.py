from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "edc_contracts" / "document-bundle-v1.valid.json"


def _run(command: list[str], *, cwd: Path, env: dict[str, str] | None = None) -> None:
    result = subprocess.run(
        command,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, (
        f"command failed ({result.returncode}): {command!r}\n"
        f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )


def test_wheel_loads_schemas_and_translates_from_unrelated_cwd(tmp_path: Path):
    source = tmp_path / "source"
    source.mkdir()
    shutil.copy2(ROOT / "pyproject.toml", source / "pyproject.toml")
    shutil.copy2(ROOT / "README.md", source / "README.md")
    shutil.copytree(ROOT / "edc_translation", source / "edc_translation")

    wheelhouse = tmp_path / "wheelhouse"
    wheelhouse.mkdir()
    _run(
        [
            sys.executable,
            "-m",
            "build",
            "--wheel",
            "--outdir",
            str(wheelhouse),
            str(source),
        ],
        cwd=tmp_path,
    )
    wheels = list(wheelhouse.glob("*.whl"))
    assert len(wheels) == 1
    wheel = wheels[0]

    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
    assert "edc_translation/schemas/document-bundle-v1.schema.json" in names
    assert "edc_translation/schemas/translation-bundle-v1.schema.json" in names

    run_dir = tmp_path / "unrelated-cwd"
    run_dir.mkdir()
    output = run_dir / "translation-bundle.json"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(wheel)

    _run(
        [
            sys.executable,
            "-m",
            "edc_translation.cli",
            "translate",
            str(FIXTURE),
            "--target",
            "fr",
            "--provider",
            "deterministic_ci",
            "--out",
            str(output),
        ],
        cwd=run_dir,
        env=env,
    )
    _run(
        [
            sys.executable,
            "-c",
            (
                "import json; import edc_translation; "
                "from pathlib import Path; "
                "from edc_translation.contracts import load_schema, validate_payload; "
                "assert '.whl' in edc_translation.__file__; "
                f"payload=json.loads(Path({str(output)!r}).read_text(encoding='utf-8')); "
                "validate_payload(payload, 'translation-bundle-v1'); "
                "assert load_schema('document-bundle-v1')['title'] "
                "== 'EDC DocumentBundle v1'; "
                "assert payload['engine_provider']['id'] == 'deterministic_ci'"
            ),
        ],
        cwd=run_dir,
        env=env,
    )
