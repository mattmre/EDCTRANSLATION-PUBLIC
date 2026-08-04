from __future__ import annotations

import hashlib
import io
import json
import stat
import subprocess
import tarfile
import zipfile
import shutil
from pathlib import Path

import pytest
from email.parser import BytesParser

import scripts.release_artifacts as release


def _artifacts(directory: Path, version: str | None = None) -> None:
    version = version or release.project_version()
    wheel = directory / f"edc_translation-{version}-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr(
            f"edc_translation-{version}.dist-info/METADATA",
            f"Metadata-Version: 2.4\nName: edc-translation\nVersion: {version}\n",
        )
        archive.writestr("edc_translation/__init__.py", "")
    sdist = directory / f"edc_translation-{version}.tar.gz"
    payload = f"Metadata-Version: 2.4\nName: edc-translation\nVersion: {version}\n".encode()
    with tarfile.open(sdist, "w:gz") as archive:
        info = tarfile.TarInfo(f"edc_translation-{version}/PKG-INFO")
        info.size = len(payload)
        archive.addfile(info, io.BytesIO(payload))


def _manifest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict:
    _artifacts(tmp_path)
    monkeypatch.setattr(release, "_validate_source", lambda *_args: None)
    monkeypatch.setattr(release, "_verify_artifact_inventory", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(release, "_verify_packaging_metadata", lambda *_args, **_kwargs: None)
    return release.artifact_manifest(tmp_path, revision="a" * 40)


def _wheel(path: Path, distribution: str, version: str) -> None:
    metadata_root = distribution.replace("-", "_")
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            f"{metadata_root}-{version}.dist-info/METADATA",
            f"Metadata-Version: 2.4\nName: {distribution}\nVersion: {version}\n",
        )


def _approved_policy(root: Path) -> dict[str, str]:
    (root / "pyproject.toml").write_text(
        "[project]\n"
        'name = "edc-translation"\n'
        'version = "1.0.0"\n'
        'license = "MIT"\n',
        encoding="utf-8",
    )
    return {
        "RELEASE_AUTHORIZED": "true",
        "RELEASE_REGISTRY": "ghcr.io",
        "RELEASE_IMAGE_REPOSITORY": "ghcr.io/example/edc-translation",
        "RELEASE_REPOSITORY_VISIBILITY": "public",
        "RELEASE_CONTAINER_VISIBILITY": "public",
        "RELEASE_SIGNING_MODE": "sigstore-keyless-oidc",
        "RELEASE_PACKAGE_MODE": "local-artifact-retention",
        "RELEASE_INSTALL_PROFILE": "production",
        "RELEASE_APPROVED_TAG": "v1.0.0",
        "RELEASE_APPROVED_SOURCE_REVISION": "a" * 40,
        "RELEASE_APPROVED_SOURCE_LICENSE": "MIT",
    }


def test_release_subprocesses_drop_python_import_overrides(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: dict[str, str] = {}

    def fake_run(*_args, **kwargs):
        captured.update(kwargs["env"])
        return subprocess.CompletedProcess([], 0, stdout="", stderr="")

    monkeypatch.setenv("PYTHONHOME", "/untrusted/home")
    monkeypatch.setenv("PYTHONPATH", "/untrusted/path")
    monkeypatch.setattr(release.subprocess, "run", fake_run)

    release._run(["python", "-V"], cwd=tmp_path)

    assert "PYTHONHOME" not in captured
    assert "PYTHONPATH" not in captured
    assert captured["PIP_DISABLE_PIP_VERSION_CHECK"] == "1"


def test_manifest_is_sorted_checksummed_and_reproducible(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    version = release.project_version()
    first = _manifest(tmp_path, monkeypatch)
    second = release.artifact_manifest(tmp_path, revision="a" * 40)
    assert first == second
    assert [item["name"] for item in first["artifacts"]] == [
        f"edc_translation-{version}-py3-none-any.whl",
        f"edc_translation-{version}.tar.gz",
    ]
    digest_input = dict(first)
    digest = digest_input.pop("manifest_sha256")
    canonical = json.dumps(digest_input, sort_keys=True, separators=(",", ":")).encode()
    assert digest == hashlib.sha256(canonical).hexdigest()


@pytest.mark.parametrize("revision", ["short", "A" * 40, "g" * 40])
def test_source_revision_requires_full_lowercase_sha(
    tmp_path: Path, revision: str
) -> None:
    with pytest.raises(ValueError, match="full lowercase"):
        release._validate_source(tmp_path, tmp_path / "dist", revision)


def test_source_revision_must_match_head(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        release,
        "_run",
        lambda *_args, **_kwargs: type("Result", (), {"stdout": "b" * 40 + "\n"})(),
    )
    with pytest.raises(ValueError, match="checked-out HEAD"):
        release._validate_source(tmp_path, tmp_path / "dist", "a" * 40)


def test_manifest_rejects_extra_file(tmp_path: Path, monkeypatch) -> None:
    _artifacts(tmp_path)
    (tmp_path / "notes.txt").write_text("unexpected")
    monkeypatch.setattr(release, "_validate_source", lambda *_args: None)
    with pytest.raises(ValueError, match="exactly one wheel"):
        release.artifact_manifest(tmp_path, revision="a" * 40)


def test_manifest_rejects_symlink_entry(tmp_path: Path, monkeypatch) -> None:
    _artifacts(tmp_path)
    try:
        (tmp_path / "linked.whl").symlink_to(tmp_path / "edc_translation-0.1.0-py3-none-any.whl")
    except OSError:
        pytest.skip("symlinks unavailable")
    monkeypatch.setattr(release, "_validate_source", lambda *_args: None)
    with pytest.raises(ValueError, match="link or non-file"):
        release.artifact_manifest(tmp_path, revision="a" * 40)


def test_manifest_rejects_artifact_metadata_version_mismatch(tmp_path: Path, monkeypatch) -> None:
    _artifacts(tmp_path, "9.9.9")
    monkeypatch.setattr(release, "_validate_source", lambda *_args: None)
    monkeypatch.setattr(release, "_verify_artifact_inventory", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(release, "_verify_packaging_metadata", lambda *_args, **_kwargs: None)
    with pytest.raises(ValueError, match="name/version"):
        release.artifact_manifest(tmp_path, revision="a" * 40)


def test_archive_rejects_traversal_and_normalized_duplicates(tmp_path: Path) -> None:
    wheel = tmp_path / "bad.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("../escape", "x")
        archive.writestr("x.dist-info/METADATA", "Name: edc-translation\nVersion: 0.1.0\n")
    with pytest.raises(ValueError, match="unsafe path"):
        release._artifact_metadata(wheel)


def test_wheel_rejects_symlink_entry(tmp_path: Path) -> None:
    wheel = tmp_path / "bad.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        link = zipfile.ZipInfo("edc_translation/linked.py")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(link, "../outside.py")
        archive.writestr(
            "x.dist-info/METADATA",
            "Name: edc-translation\nVersion: 0.1.0\n",
        )
    with pytest.raises(ValueError, match="link or special"):
        release._artifact_metadata(wheel)


def test_wheel_metadata_allows_nested_vendored_dist_info(tmp_path: Path) -> None:
    wheel = tmp_path / "setuptools-shaped.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr(
            "setuptools-83.0.0.dist-info/METADATA",
            "Name: setuptools\nVersion: 83.0.0\n",
        )
        archive.writestr(
            "setuptools/_vendor/wheel-0.46.3.dist-info/METADATA",
            "Name: wheel\nVersion: 0.46.3\n",
        )

    metadata = release._artifact_metadata(wheel)

    assert metadata["Name"] == "setuptools"
    assert metadata["Version"] == "83.0.0"


def test_wheel_metadata_rejects_multiple_top_level_dist_info(tmp_path: Path) -> None:
    wheel = tmp_path / "ambiguous.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("first-1.0.dist-info/METADATA", "Name: first\nVersion: 1.0\n")
        archive.writestr(
            "second-1.0.dist-info/METADATA", "Name: second\nVersion: 1.0\n"
        )

    with pytest.raises(ValueError, match="exactly one METADATA"):
        release._artifact_metadata(wheel)


def test_wheel_inventory_rejects_arbitrary_top_level_payload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname="edc-translation"\nversion="0.1.0"\nscripts={}\n',
        encoding="utf-8",
    )
    wheel = tmp_path / "bad.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        for name in (
            "METADATA", "WHEEL", "entry_points.txt", "top_level.txt", "RECORD"
        ):
            archive.writestr(f"edc_translation-0.1.0.dist-info/{name}", "")
        archive.writestr("unexpected.py", "PAYLOAD = True\n")
    monkeypatch.setattr(release, "_tracked_package_files", lambda *_args: [])
    with pytest.raises(ValueError, match="unexpected payload"):
        release._verify_artifact_inventory(wheel, root=tmp_path, revision="a" * 40)


def test_artifact_metadata_rejects_direct_url_requirement(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname="edc-translation"\nversion="0.1.0"\n'
        'dependencies=["demo @ https://example.test/demo.whl"]\n',
        encoding="utf-8",
    )
    metadata = BytesParser().parsebytes(
        b"Name: edc-translation\nVersion: 0.1.0\n"
        b"Requires-Dist: demo @ https://example.test/demo.whl\n"
    )
    with pytest.raises(ValueError, match="direct-URL"):
        release._verify_packaging_metadata(metadata, root=tmp_path)


def test_sdist_inventory_rejects_arbitrary_extra_file(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname="edc-translation"\nversion="0.1.0"\n', encoding="utf-8"
    )
    (tmp_path / "README.md").write_text("release\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "-c", "user.email=test@example.test", "-c", "user.name=Test", "commit", "-qm", "source"],
        cwd=tmp_path,
        check=True,
    )
    revision = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=tmp_path, check=True, text=True, capture_output=True
    ).stdout.strip()
    names = {
        "PKG-INFO", "setup.cfg", "edc_translation.egg-info/PKG-INFO",
        "edc_translation.egg-info/SOURCES.txt",
        "edc_translation.egg-info/dependency_links.txt",
        "edc_translation.egg-info/entry_points.txt",
        "edc_translation.egg-info/requires.txt",
        "edc_translation.egg-info/top_level.txt",
        "unexpected.sh",
    }
    sdist = tmp_path / "bad.tar.gz"
    with tarfile.open(sdist, "w:gz") as archive:
        for name in {"README.md", "pyproject.toml"} | names:
            payload = (tmp_path / name).read_bytes() if (tmp_path / name).is_file() else b""
            info = tarfile.TarInfo(f"edc_translation-0.1.0/{name}")
            info.size = len(payload)
            archive.addfile(info, io.BytesIO(payload))
    with pytest.raises(ValueError, match="unexpected or missing"):
        release._verify_artifact_inventory(sdist, root=tmp_path, revision=revision)


def test_fresh_export_excludes_planted_ignored_build_content(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Release Test"], cwd=repo, check=True)
    (repo / ".gitignore").write_text("build/\n", encoding="utf-8")
    package = repo / "edc_translation"
    package.mkdir()
    (package / "__init__.py").write_text("VALUE = 'tracked'\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "source"], cwd=repo, check=True)
    planted = repo / "build" / "lib" / "edc_translation"
    planted.mkdir(parents=True)
    (planted / "stale.py").write_text("MALICIOUS = True\n", encoding="utf-8")
    revision = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()
    export = tmp_path / "export"

    release._export_clean_revision(repo, revision, export)

    assert (export / "edc_translation" / "__init__.py").is_file()
    assert not (export / "build").exists()


def test_public_metadata_gate_is_ready_with_spdx_and_version_identity() -> None:
    """Tip-coupled: MIT SPDX + version surfaces make metadata_gate ready."""
    version = release.project_version()
    errors = release.metadata_gate()
    assert errors == []
    # Version identity is satisfied on tip.
    assert version == "1.2.0"
    project = __import__("tomllib").loads(
        (release.ROOT / "pyproject.toml").read_text(encoding="utf-8")
    )["project"]
    assert project.get("license") == "MIT"
    assert "LICENSE" in (project.get("license-files") or [])
    license_text = (release.ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "SPDX-License-Identifier: MIT" in license_text


@pytest.mark.parametrize(
    ("relative_path", "needle_template", "replacement", "message"),
    [
        (
            "edc_translation/version.py",
            'VERSION = "{version}"',
            'VERSION = "9.9.9"',
            "packaged runtime version must match project.version",
        ),
        (
            "ansible/group_vars/all.yml",
            'tag: "{version}"',
            'tag: "9.9.9"',
            "Ansible default image tag must match project.version",
        ),
        (
            "docs/api/openapi.json",
            '"version": "{version}"',
            '"version": "9.9.9"',
            "OpenAPI version must match project.version",
        ),
    ],
)
def test_metadata_gate_rejects_release_surface_version_drift(
    tmp_path: Path,
    relative_path: str,
    needle_template: str,
    replacement: str,
    message: str,
) -> None:
    version = release.project_version()
    needle = needle_template.format(version=version)
    required = (
        "pyproject.toml",
        "CHANGELOG.md",
        "helm/edc-translation/Chart.yaml",
        "helm/edc-translation/values.yaml",
        "edc_translation/version.py",
        "ansible/group_vars/all.yml",
        "docs/api/openapi.json",
    )
    for name in required:
        destination = tmp_path / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(name), destination)

    target = tmp_path / relative_path
    source = target.read_text(encoding="utf-8")
    assert source.count(needle) == 1
    target.write_text(source.replace(needle, replacement), encoding="utf-8")

    assert message in release.metadata_gate(tmp_path)


def test_metadata_gate_rejects_prerelease_notes_as_final_notes(tmp_path: Path) -> None:
    version = release.project_version()
    required = (
        "pyproject.toml",
        "CHANGELOG.md",
        "helm/edc-translation/Chart.yaml",
        "helm/edc-translation/values.yaml",
        "edc_translation/version.py",
        "ansible/group_vars/all.yml",
        "docs/api/openapi.json",
    )
    for name in required:
        destination = tmp_path / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(name), destination)
    notes = tmp_path / "docs" / "releases" / f"v{version}.md"
    notes.parent.mkdir(parents=True, exist_ok=True)
    notes.write_text(f"# v{version} - NOT RELEASED\n", encoding="utf-8")

    assert "final release notes still contain a pre-release marker" in (
        release.metadata_gate(tmp_path)
    )


def test_release_tag_must_exactly_match_project_version() -> None:
    version = release.project_version()
    release.verify_release_tag(f"v{version}")
    for invalid in (version, f"v{version}.1", f"v0{version}", f"v{version}-rc1"):
        with pytest.raises(ValueError, match="must exactly match"):
            release.verify_release_tag(invalid)


def test_release_policy_accepts_only_complete_explicit_current_path(
    tmp_path: Path,
) -> None:
    values = _approved_policy(tmp_path)
    assert release.release_policy_errors(
        values,
        tag="v1.0.0",
        source_revision="a" * 40,
        repository_owner="Example",
        repository_visibility="public",
        root=tmp_path,
    ) == []


@pytest.mark.parametrize(
    ("name", "value", "message"),
    [
        ("RELEASE_AUTHORIZED", "false", "unsupported release path"),
        ("RELEASE_REGISTRY", "", "must be explicitly set"),
        ("RELEASE_REGISTRY", "registry.example", "unsupported release path"),
        ("RELEASE_SIGNING_MODE", "", "must be explicitly set"),
        ("RELEASE_SIGNING_MODE", "key-file", "unsupported release path"),
        ("RELEASE_PACKAGE_MODE", "", "must be explicitly set"),
        ("RELEASE_PACKAGE_MODE", "pypi", "unsupported release path"),
        ("RELEASE_REPOSITORY_VISIBILITY", "", "must be explicitly set"),
        ("RELEASE_REPOSITORY_VISIBILITY", "private", "unsupported release path"),
        ("RELEASE_CONTAINER_VISIBILITY", "", "must be explicitly set"),
        ("RELEASE_CONTAINER_VISIBILITY", "private", "unsupported release path"),
        ("RELEASE_INSTALL_PROFILE", "", "must be explicitly set"),
        ("RELEASE_INSTALL_PROFILE", "custom", "unsupported release path"),
        ("RELEASE_APPROVED_TAG", "v1.0.1", "does not match the triggering tag"),
        (
            "RELEASE_APPROVED_SOURCE_REVISION",
            "b" * 40,
            "does not match the triggering source revision",
        ),
        (
            "RELEASE_APPROVED_SOURCE_LICENSE",
            "Apache-2.0",
            "does not match source metadata",
        ),
        (
            "RELEASE_IMAGE_REPOSITORY",
            "ghcr.io/other/edc-translation",
            "unsupported release path",
        ),
    ],
)
def test_release_policy_fails_closed_for_missing_or_unsupported_choices(
    tmp_path: Path, name: str, value: str, message: str
) -> None:
    values = _approved_policy(tmp_path)
    values[name] = value
    errors = release.release_policy_errors(
        values,
        tag="v1.0.0",
        source_revision="a" * 40,
        repository_owner="Example",
        repository_visibility="public",
        root=tmp_path,
    )
    assert any(name in error and message in error for error in errors)


def test_release_policy_binds_approved_visibility_to_live_repository_state(
    tmp_path: Path,
) -> None:
    values = _approved_policy(tmp_path)
    errors = release.release_policy_errors(
        values,
        tag="v1.0.0",
        source_revision="a" * 40,
        repository_owner="Example",
        repository_visibility="private",
        root=tmp_path,
    )
    assert "approved repository visibility does not match repository state" in errors


@pytest.mark.parametrize("name", release.RELEASE_POLICY_VARIABLES)
def test_release_policy_rejects_noncanonical_whitespace(
    tmp_path: Path, name: str
) -> None:
    values = _approved_policy(tmp_path)
    values[name] = f" {values[name]} "
    errors = release.release_policy_errors(
        values,
        tag="v1.0.0",
        source_revision="a" * 40,
        repository_owner="Example",
        repository_visibility="public",
        root=tmp_path,
    )
    assert any(name in error for error in errors)


def test_release_policy_rejects_noncanonical_triggering_source_revision(
    tmp_path: Path,
) -> None:
    values = _approved_policy(tmp_path)
    values["RELEASE_APPROVED_SOURCE_REVISION"] = "abcdef0"
    errors = release.release_policy_errors(
        values,
        tag="v1.0.0",
        source_revision="abcdef0",
        repository_owner="Example",
        repository_visibility="public",
        root=tmp_path,
    )
    assert "triggering source revision must be a full lowercase Git SHA" in errors


@pytest.mark.parametrize(
    ("needle", "replacement"),
    [
        (
            '"fastapi>=0.100",',
            '"fastapi>=0.100",\n  "runtime-direct @ ssh://example.test/runtime.whl",',
        ),
        (
            '"build>=1.2,<2",',
            '"build>=1.2,<2",\n  "optional-direct @ ftp://example.test/optional.whl",',
        ),
        (
            'requires = ["setuptools>=68"]',
            'requires = ["setuptools>=68", "backend-direct @ ../backend.whl"]',
        ),
    ],
)
def test_metadata_gate_rejects_every_direct_requirement_category(
    tmp_path: Path, needle: str, replacement: str
) -> None:
    for name in ("pyproject.toml", "CHANGELOG.md"):
        shutil.copy2(Path(name), tmp_path / name)
    chart = tmp_path / "helm" / "edc-translation"
    chart.mkdir(parents=True)
    for name in ("Chart.yaml", "values.yaml"):
        shutil.copy2(Path("helm/edc-translation") / name, chart / name)
    pyproject = tmp_path / "pyproject.toml"
    source = pyproject.read_text(encoding="utf-8")
    assert needle in source
    pyproject.write_text(source.replace(needle, replacement, 1), encoding="utf-8")

    assert "direct-URL project/build requirements are forbidden" in release.metadata_gate(
        tmp_path
    )


def test_metadata_gate_rejects_invalid_requirement_syntax(tmp_path: Path) -> None:
    for name in ("pyproject.toml", "CHANGELOG.md"):
        shutil.copy2(Path(name), tmp_path / name)
    chart = tmp_path / "helm" / "edc-translation"
    chart.mkdir(parents=True)
    for name in ("Chart.yaml", "values.yaml"):
        shutil.copy2(Path("helm/edc-translation") / name, chart / name)
    pyproject = tmp_path / "pyproject.toml"
    source = pyproject.read_text(encoding="utf-8")
    pyproject.write_text(
        source.replace('"fastapi>=0.100",', '"fastapi>=0.100",\n  "invalid ???",', 1),
        encoding="utf-8",
    )

    assert "project/build requirements must be valid PEP 508 requirements" in (
        release.metadata_gate(tmp_path)
    )


@pytest.mark.parametrize(
    ("profile", "suffix"),
    [
        ("base", ""),
        ("ct2", "[ct2]"),
        ("production", "[ct2,postgres,kafka]"),
    ],
)
def test_install_profiles_map_to_fixed_extras(
    tmp_path: Path, profile: str, suffix: str
) -> None:
    assert release._install_target(tmp_path, profile) == f"{tmp_path}{suffix}"
    with pytest.raises(ValueError, match="explicitly selected"):
        release._install_target(tmp_path, "ct2,arbitrary")


def test_wheelhouse_manifest_is_sorted_hashed_and_deterministic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wheelhouse = tmp_path / "wheelhouse"
    wheelhouse.mkdir()
    _wheel(wheelhouse / "zeta-2.0-py3-none-any.whl", "zeta", "2.0")
    _wheel(wheelhouse / "Alpha-1.0-py3-none-any.whl", "Alpha", "1.0")
    monkeypatch.setattr(release, "_validate_revision", lambda *_args: None)

    first = release.wheelhouse_manifest(
        wheelhouse, profile="production", revision="a" * 40
    )
    second = release.wheelhouse_manifest(
        wheelhouse, profile="production", revision="a" * 40
    )

    assert first == second
    assert [item["name"] for item in first["wheels"]] == [
        "Alpha-1.0-py3-none-any.whl",
        "zeta-2.0-py3-none-any.whl",
    ]
    assert [item["distribution"] for item in first["wheels"]] == ["alpha", "zeta"]
    assert all(len(item["sha256"]) == 64 for item in first["wheels"])
    unsigned = dict(first)
    digest = unsigned.pop("manifest_sha256")
    canonical = json.dumps(unsigned, sort_keys=True, separators=(",", ":")).encode()
    assert digest == hashlib.sha256(canonical).hexdigest()


@pytest.mark.parametrize("mutation", ["modify", "add", "delete"])
def test_wheelhouse_manifest_rejects_post_manifest_mutation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mutation: str
) -> None:
    wheelhouse = tmp_path / "wheelhouse"
    wheelhouse.mkdir()
    first_wheel = wheelhouse / "alpha-1.0-py3-none-any.whl"
    _wheel(first_wheel, "alpha", "1.0")
    _wheel(wheelhouse / "zeta-2.0-py3-none-any.whl", "zeta", "2.0")
    monkeypatch.setattr(release, "_validate_revision", lambda *_args: None)
    manifest_path = tmp_path / "wheelhouse-manifest.json"
    manifest_path.write_text(
        json.dumps(
            release.wheelhouse_manifest(
                wheelhouse, profile="production", revision="a" * 40
            )
        ),
        encoding="utf-8",
    )

    if mutation == "modify":
        with zipfile.ZipFile(first_wheel, "a") as archive:
            archive.writestr("payload.txt", "changed")
    elif mutation == "add":
        _wheel(wheelhouse / "new-3.0-py3-none-any.whl", "new", "3.0")
    else:
        first_wheel.unlink()

    with pytest.raises(ValueError, match="do not match the retained manifest"):
        release.verify_wheelhouse_manifest(
            wheelhouse, manifest_path, profile="production"
        )


def test_wheelhouse_rejects_non_wheel_and_symlink_entries(tmp_path: Path) -> None:
    wheelhouse = tmp_path / "wheelhouse"
    wheelhouse.mkdir()
    wheel = wheelhouse / "alpha-1.0-py3-none-any.whl"
    _wheel(wheel, "alpha", "1.0")
    (wheelhouse / "notes.txt").write_text("unexpected", encoding="utf-8")
    with pytest.raises(ValueError, match="only wheel files"):
        release._wheelhouse_files(wheelhouse)

    (wheelhouse / "notes.txt").unlink()
    try:
        (wheelhouse / "linked.whl").symlink_to(wheel)
    except OSError:
        pytest.skip("symlinks unavailable")
    with pytest.raises(ValueError, match="link or non-file"):
        release._wheelhouse_files(wheelhouse)


def test_wheelhouse_rejects_case_colliding_names(tmp_path: Path) -> None:
    wheelhouse = tmp_path / "wheelhouse"
    wheelhouse.mkdir()
    _wheel(wheelhouse / "Demo-1.0-py3-none-any.whl", "demo", "1.0")
    _wheel(wheelhouse / "demo-1.0-py3-none-any.WHL", "demo", "1.0")
    if len(list(wheelhouse.iterdir())) < 2:
        pytest.skip("filesystem does not permit case-colliding names")
    with pytest.raises(ValueError, match="collide after normalization"):
        release._wheelhouse_files(wheelhouse)


def test_smoke_uses_offline_forced_upgrade_and_checks_both_versions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    previous_dir = tmp_path / "previous"
    candidate_dir = tmp_path / "candidate"
    wheelhouse = tmp_path / "wheelhouse"
    previous_dir.mkdir()
    candidate_dir.mkdir()
    wheelhouse.mkdir()
    _artifacts(previous_dir, "0.0.9")
    _artifacts(candidate_dir, "0.1.0")
    previous = next(previous_dir.glob("*.whl"))
    candidate = next(candidate_dir.glob("*.tar.gz"))
    wheelhouse_manifest_path = tmp_path / "wheelhouse-manifest.json"
    wheelhouse_manifest_path.write_text("{}", encoding="utf-8")
    commands: list[list[str]] = []
    versions = iter(("0.0.9\n", "0.1.0\n"))

    def fake_run(command, *, cwd, timeout=300):
        del cwd, timeout
        commands.append(command)
        stdout = ""
        if "m.version('edc-translation')" in command[-1]:
            stdout = next(versions)
        return type("Result", (), {"stdout": stdout})()

    monkeypatch.setattr(release, "_run", fake_run)
    monkeypatch.setattr(release, "verify_wheelhouse_manifest", lambda *_args, **_kwargs: None)
    monkeypatch.chdir(tmp_path.parent)
    release.installed_artifact_smoke(
        candidate.relative_to(tmp_path.parent),
        wheelhouse=wheelhouse.relative_to(tmp_path.parent),
        wheelhouse_manifest_path=wheelhouse_manifest_path.relative_to(tmp_path.parent),
        profile="base",
        previous=previous.relative_to(tmp_path.parent),
    )

    installs = [command for command in commands if "install" in command]
    assert len(installs) == 2
    assert all(
        "--no-index" in command
        and "--no-cache-dir" in command
        and "--find-links" in command
        for command in installs
    )
    assert all(
        Path(command[command.index("--find-links") + 1]).is_absolute()
        and Path(command[-1].split("[", 1)[0]).is_absolute()
        for command in installs
    )
    assert "--upgrade" in installs[1] and "--force-reinstall" in installs[1]
    assert any(
        "edc-translation" in Path(command[0]).name
        and "translate" in command
        and "deterministic_ci" in command
        for command in commands
    )
    assert any("validate_translation_bundle" in command[-2] for command in commands)
    assert any("pip" in command and "uninstall" in command for command in commands)
