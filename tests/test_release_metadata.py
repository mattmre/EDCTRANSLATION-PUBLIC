from __future__ import annotations

import importlib.metadata
import tomllib
from pathlib import Path

import yaml
from packaging.version import Version

from edc_translation.api import app as api_app
from edc_translation.engines.base import EngineTranslation, TranslationEngine
from edc_translation.mcp_http import app as mcp_http_app
from edc_translation.providers import ProviderMetadata
from edc_translation.version import VERSION

ROOT = Path(__file__).resolve().parents[1]


class _VersionProbeEngine(TranslationEngine):
    def translate_text(
        self,
        text: str,
        *,
        source_language: str,
        target_language: str,
    ) -> EngineTranslation:
        return EngineTranslation(translated_text=text)


def test_prerelease_version_is_aligned_across_product_surfaces():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    expected = pyproject["project"]["version"]
    chart = yaml.safe_load(
        (ROOT / "helm" / "edc-translation" / "Chart.yaml").read_text(
            encoding="utf-8"
        )
    )
    values = yaml.safe_load(
        (ROOT / "helm" / "edc-translation" / "values.yaml").read_text(
            encoding="utf-8"
        )
    )
    ansible = yaml.safe_load(
        (ROOT / "ansible" / "group_vars" / "all.yml").read_text(encoding="utf-8")
    )

    assert expected == "1.2.0"
    assert VERSION == expected
    assert Version(importlib.metadata.version("edc-translation")) == Version(expected)
    assert api_app.version == expected
    assert mcp_http_app.version == expected
    assert str(chart["version"]) == expected
    assert str(chart["appVersion"]) == expected
    assert values["image"]["tag"] == expected
    assert ansible["edc_image"]["tag"] == expected
    assert _VersionProbeEngine().runtime_info()["version"] == expected
    assert (
        ProviderMetadata.__dataclass_fields__["runtime_version"].default == expected
    )


def test_v1_release_document_remains_explicitly_unreleased():
    release = (ROOT / "docs" / "releases" / "v1.0.0-draft.md").read_text(
        encoding="utf-8"
    )

    assert "NOT RELEASED" in release
    assert "Only the operator may authorize" in release
    assert "Select and approve the source license" in release
    assert "operator-authorized release CI gate" in release
    assert "Hosted CI green on" not in release


def test_supported_python_range_is_declared_and_exercised_by_local_matrix():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project = pyproject["project"]
    matrix = (ROOT / "scripts" / "local_ci_parity_matrix.sh").read_text(
        encoding="utf-8"
    )
    compatibility = (
        ROOT / "scripts" / "local_python_compatibility.sh"
    ).read_text(encoding="utf-8")

    assert project["requires-python"] == ">=3.11,<3.15"
    for version in ("3.11", "3.12", "3.13", "3.14"):
        assert f"Programming Language :: Python :: {version}" in project["classifiers"]
    assert "run_step mypy python -m mypy" in matrix
    assert "run_step pytest_full pytest -q" in matrix
    assert "run_step python_compatibility scripts/local_python_compatibility.sh" in matrix
    assert "python_compatibility" in matrix.split("REQUIRED_STEPS=(", 1)[1]
    assert "for version in 3.11 3.12 3.13 3.14" in compatibility
    assert 'full_versions=3.11,3.14' in compatibility
    assert 'focused_versions=3.12,3.13' in compatibility
    assert "interpreter.json" in compatibility
    assert "GitHub Actions are intentionally not used" in matrix


def test_base_dev_mypy_allows_absent_optional_runtime_imports():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    overrides = pyproject["tool"]["mypy"]["overrides"]
    ignored_modules = {
        module
        for override in overrides
        if override.get("ignore_missing_imports") is True
        for module in override["module"]
    }

    assert {
        "ctranslate2",
        "fasttext",
        "psycopg",
        "psycopg.*",
        "psycopg_pool",
        "sentencepiece",
    } <= ignored_modules
