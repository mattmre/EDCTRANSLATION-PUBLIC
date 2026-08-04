"""Source-bound release artifact and isolated installation checks."""

from __future__ import annotations

import argparse
import configparser
import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import zipfile
from collections.abc import Mapping
from email.parser import BytesParser
from pathlib import Path, PurePosixPath
from typing import Any

import yaml
from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parents[1]
SEMVER = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?$")
REVISION = re.compile(r"^[0-9a-f]{40}$")
INSTALL_PROFILES = {
    "base": (),
    "ct2": ("ct2",),
    "production": ("ct2", "postgres", "kafka"),
}
RELEASE_POLICY_VARIABLES = (
    "RELEASE_AUTHORIZED",
    "RELEASE_REGISTRY",
    "RELEASE_IMAGE_REPOSITORY",
    "RELEASE_REPOSITORY_VISIBILITY",
    "RELEASE_CONTAINER_VISIBILITY",
    "RELEASE_SIGNING_MODE",
    "RELEASE_PACKAGE_MODE",
    "RELEASE_INSTALL_PROFILE",
    "RELEASE_APPROVED_TAG",
    "RELEASE_APPROVED_SOURCE_REVISION",
    "RELEASE_APPROVED_SOURCE_LICENSE",
)
SUPPORTED_RELEASE_POLICY = {
    "RELEASE_AUTHORIZED": "true",
    "RELEASE_REGISTRY": "ghcr.io",
    "RELEASE_REPOSITORY_VISIBILITY": "public",
    "RELEASE_CONTAINER_VISIBILITY": "public",
    "RELEASE_SIGNING_MODE": "sigstore-keyless-oidc",
    "RELEASE_PACKAGE_MODE": "local-artifact-retention",
}
CONSOLE_SCRIPTS = (
    "edc-translation",
    "edc-translation-worker",
    "edc-translation-mcp",
    "edc-translation-mcp-http",
    "edc-translation-data-plane",
)


class _CaseSensitiveConfigParser(configparser.ConfigParser):
    def optionxform(self, optionstr: str) -> str:
        return optionstr


def _run(command: list[str], *, cwd: Path, timeout: int = 300) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    return subprocess.run(
        command,
        cwd=cwd,
        check=True,
        text=True,
        capture_output=True,
        timeout=timeout,
        env=env,
    )


def project_version(root: Path = ROOT) -> str:
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    version = str(project["version"])
    if not SEMVER.fullmatch(version):
        raise ValueError("project version is not deterministic semantic version text")
    return version


def verify_release_tag(tag: str, root: Path = ROOT) -> None:
    expected = f"v{project_version(root)}"
    if tag != expected:
        raise ValueError(f"release tag must exactly match project version: expected {expected}")


def _install_target(path: Path, profile: str) -> str:
    extras = INSTALL_PROFILES.get(profile)
    if extras is None:
        raise ValueError("install profile must be explicitly selected from the supported set")
    target = str(path)
    return target if not extras else f"{target}[{','.join(extras)}]"


def release_policy_errors(
    values: Mapping[str, str],
    *,
    tag: str,
    source_revision: str,
    repository_owner: str,
    repository_visibility: str,
    root: Path = ROOT,
) -> list[str]:
    """Validate explicit operator choices without selecting any on their behalf."""
    errors: list[str] = []
    normalized = {name: str(values.get(name, "")) for name in RELEASE_POLICY_VARIABLES}
    for name in RELEASE_POLICY_VARIABLES:
        if not normalized[name]:
            errors.append(f"{name} must be explicitly set")

    for name, supported in SUPPORTED_RELEASE_POLICY.items():
        if normalized[name] and normalized[name] != supported:
            errors.append(f"{name} selects an unsupported release path")

    profile = normalized["RELEASE_INSTALL_PROFILE"]
    if profile and profile not in INSTALL_PROFILES:
        errors.append("RELEASE_INSTALL_PROFILE selects an unsupported release path")

    owner = repository_owner.strip().casefold()
    expected_image = f"ghcr.io/{owner}/edc-translation" if owner else ""
    if not owner:
        errors.append("repository owner is unavailable")
    elif (
        normalized["RELEASE_IMAGE_REPOSITORY"]
        and normalized["RELEASE_IMAGE_REPOSITORY"] != expected_image
    ):
        errors.append("RELEASE_IMAGE_REPOSITORY selects an unsupported release path")

    approved_visibility = normalized["RELEASE_REPOSITORY_VISIBILITY"]
    if approved_visibility and approved_visibility != repository_visibility.strip():
        errors.append("approved repository visibility does not match repository state")

    approved_tag = normalized["RELEASE_APPROVED_TAG"]
    if approved_tag and approved_tag != tag:
        errors.append("RELEASE_APPROVED_TAG does not match the triggering tag")
    try:
        verify_release_tag(tag, root)
    except ValueError:
        errors.append("triggering tag does not match the source package version")

    if not REVISION.fullmatch(source_revision):
        errors.append("triggering source revision must be a full lowercase Git SHA")
    approved_revision = normalized["RELEASE_APPROVED_SOURCE_REVISION"]
    if approved_revision and approved_revision != source_revision:
        errors.append(
            "RELEASE_APPROVED_SOURCE_REVISION does not match the triggering source revision"
        )

    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    source_license = project.get("license")
    if not isinstance(source_license, str) or not source_license.strip():
        errors.append("source package does not contain an approved SPDX license")
    elif (
        normalized["RELEASE_APPROVED_SOURCE_LICENSE"]
        and normalized["RELEASE_APPROVED_SOURCE_LICENSE"] != source_license.strip()
    ):
        errors.append("RELEASE_APPROVED_SOURCE_LICENSE does not match source metadata")
    return errors


def metadata_gate(root: Path = ROOT) -> list[str]:
    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    project = pyproject["project"]
    version = project_version(root)
    chart = yaml.safe_load((root / "helm/edc-translation/Chart.yaml").read_text(encoding="utf-8"))
    values = yaml.safe_load((root / "helm/edc-translation/values.yaml").read_text(encoding="utf-8"))
    errors: list[str] = []
    requirements = [
        *project.get("dependencies", []),
        *pyproject.get("build-system", {}).get("requires", []),
        *[
            requirement
            for group in project.get("optional-dependencies", {}).values()
            for requirement in group
        ],
    ]
    parsed_requirements: list[Requirement] = []
    invalid_requirement = False
    for item in requirements:
        try:
            parsed_requirements.append(Requirement(str(item)))
        except InvalidRequirement:
            invalid_requirement = True
    if invalid_requirement:
        errors.append("project/build requirements must be valid PEP 508 requirements")
    if any(requirement.url is not None for requirement in parsed_requirements):
        errors.append("direct-URL project/build requirements are forbidden")
    if str(chart.get("version")) != version or str(chart.get("appVersion")) != version:
        errors.append("Helm chart and application versions must match project.version")
    if str(values.get("image", {}).get("tag")) != version:
        errors.append("default image tag must match project.version")
    runtime_version_path = root / "edc_translation" / "version.py"
    if runtime_version_path.is_symlink() or not runtime_version_path.is_file():
        errors.append("packaged runtime version source is missing")
    else:
        runtime_versions = re.findall(
            r'^VERSION = "([^"]+)"$',
            runtime_version_path.read_text(encoding="utf-8"),
            flags=re.MULTILINE,
        )
        if runtime_versions != [version]:
            errors.append("packaged runtime version must match project.version")

    ansible_path = root / "ansible" / "group_vars" / "all.yml"
    if ansible_path.is_symlink() or not ansible_path.is_file():
        errors.append("Ansible release defaults are missing")
    else:
        ansible = yaml.safe_load(ansible_path.read_text(encoding="utf-8"))
        if not isinstance(ansible, dict) or not isinstance(
            ansible.get("edc_image"), dict
        ):
            errors.append("Ansible release defaults are invalid")
        elif str(ansible["edc_image"].get("tag")) != version:
            errors.append("Ansible default image tag must match project.version")

    openapi_path = root / "docs" / "api" / "openapi.json"
    if openapi_path.is_symlink() or not openapi_path.is_file():
        errors.append("checked-in OpenAPI release artifact is missing")
    else:
        try:
            openapi = json.loads(openapi_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            errors.append("checked-in OpenAPI release artifact is invalid")
        else:
            if not isinstance(openapi, dict) or not isinstance(
                openapi.get("info"), dict
            ):
                errors.append("checked-in OpenAPI release artifact is invalid")
            elif str(openapi["info"].get("version")) != version:
                errors.append("OpenAPI version must match project.version")

    changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    if "## [Unreleased]" not in changelog:
        errors.append("CHANGELOG.md must retain an Unreleased section")
    if f"## [{version}]" not in changelog:
        errors.append(f"CHANGELOG.md must contain a released [{version}] heading")
    release_notes_path = root / "docs" / "releases" / f"v{version}.md"
    if release_notes_path.is_symlink() or not release_notes_path.is_file():
        errors.append(f"final release notes are missing for v{version}")
    else:
        release_notes = release_notes_path.read_text(encoding="utf-8")
        if f"v{version}" not in release_notes:
            errors.append("final release notes must identify project.version")
        if "NOT RELEASED" in release_notes or "FINAL VALIDATION PENDING" in release_notes:
            errors.append("final release notes still contain a pre-release marker")
    license_expression = project.get("license")
    license_files = project.get("license-files")
    if not isinstance(license_expression, str) or not license_expression.strip():
        errors.append("project.license must contain the approved SPDX expression")
    if not isinstance(license_files, list) or not license_files:
        errors.append("project.license-files must identify the approved source license")
    else:
        selected = [path for pattern in license_files for path in root.glob(str(pattern))]
        if not selected:
            errors.append("project.license-files did not match a source license")
        if any(path.is_symlink() or not path.is_file() for path in selected):
            errors.append("every project.license-files entry must be a regular source file")
        elif isinstance(license_expression, str) and not any(
            f"SPDX-License-Identifier: {license_expression.strip()}" in path.read_text(encoding="utf-8")
            for path in selected
        ):
            errors.append("source license must bind the project SPDX expression")
    for field in ("name", "description", "readme", "requires-python", "urls"):
        if not project.get(field):
            errors.append(f"project metadata missing {field}")
    return errors


def _safe_member_names(names: list[str]) -> None:
    normalized: set[str] = set()
    for name in names:
        pure = PurePosixPath(name)
        if (
            pure.is_absolute()
            or ".." in pure.parts
            or not pure.parts
            or "\\" in name
            or ":" in pure.parts[0]
        ):
            raise ValueError(f"archive contains unsafe path: {name}")
        key = "/".join(pure.parts).casefold()
        if key in normalized:
            raise ValueError(f"archive contains duplicate normalized path: {name}")
        normalized.add(key)


def _artifact_metadata(path: Path) -> Any:
    if path.suffix == ".whl":
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                mode = (info.external_attr >> 16) & 0xFFFF
                file_type = stat.S_IFMT(mode)
                if file_type and not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
                    raise ValueError(
                        f"wheel contains a link or special entry: {info.filename}"
                    )
            names = archive.namelist()
            _safe_member_names(names)
            metadata_names = [
                name
                for name in names
                if len(PurePosixPath(name).parts) == 2
                and PurePosixPath(name).parent.name.endswith(".dist-info")
                and PurePosixPath(name).name == "METADATA"
            ]
            if len(metadata_names) != 1:
                raise ValueError("wheel must contain exactly one METADATA file")
            metadata = BytesParser().parsebytes(archive.read(metadata_names[0]))
    elif path.name.endswith(".tar.gz"):
        with tarfile.open(path, "r:gz") as archive:
            members = archive.getmembers()
            _safe_member_names([member.name for member in members])
            if any(not (member.isfile() or member.isdir()) for member in members):
                raise ValueError("sdist must contain only regular files and directories")
            metadata_members = [
                member
                for member in members
                if len(PurePosixPath(member.name).parts) == 2
                and PurePosixPath(member.name).name == "PKG-INFO"
            ]
            if len(metadata_members) != 1:
                raise ValueError("sdist must contain exactly one PKG-INFO")
            stream = archive.extractfile(metadata_members[0])
            if stream is None:
                raise ValueError("sdist PKG-INFO is not a regular file")
            metadata = BytesParser().parsebytes(stream.read())
    else:
        raise ValueError(f"unexpected release artifact: {path.name}")
    return metadata


def _normalized_requirements(values: list[str]) -> set[str]:
    requirements = {str(Requirement(value)) for value in values}
    if any(Requirement(value).url is not None for value in values):
        raise ValueError("artifact metadata contains a direct-URL requirement")
    return requirements


def _verify_packaging_metadata(metadata: Any, *, root: Path) -> None:
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]
    actual = metadata.get_all("Requires-Dist", [])
    expected = list(project.get("dependencies", []))
    for extra, requirements in project.get("optional-dependencies", {}).items():
        for requirement in requirements:
            separator = " and " if ";" in requirement else "; "
            expected.append(f'{requirement}{separator}extra == "{extra}"')
    if _normalized_requirements(actual) != _normalized_requirements(expected):
        raise ValueError("artifact dependencies do not match project metadata")
    expected_license = project.get("license")
    actual_license = metadata.get("License-Expression")
    if (str(actual_license) if actual_license else None) != expected_license:
        raise ValueError("artifact SPDX license does not match project metadata")
    expected_license_files = sorted(
        path.name
        for pattern in project.get("license-files", [])
        for path in root.glob(str(pattern))
    )
    if sorted(metadata.get_all("License-File", [])) != expected_license_files:
        raise ValueError("artifact license files do not match project metadata")


def _entry_points(data: bytes) -> dict[str, str]:
    parser = _CaseSensitiveConfigParser()
    parser.read_string(data.decode("utf-8"))
    return dict(parser.items("console_scripts")) if parser.has_section("console_scripts") else {}


def _validate_revision(root: Path, revision: str) -> None:
    if not REVISION.fullmatch(revision):
        raise ValueError("source revision must be a full lowercase commit SHA")
    head = _run(["git", "rev-parse", "HEAD"], cwd=root).stdout.strip()
    if revision != head:
        raise ValueError("source revision must match the checked-out HEAD")


def _validate_source(root: Path, directory: Path, revision: str) -> None:
    _validate_revision(root, revision)
    _run(["git", "diff", "--quiet", "HEAD", "--"], cwd=root)
    untracked = _run(["git", "ls-files", "--others", "--exclude-standard"], cwd=root).stdout.splitlines()
    allowed = directory.resolve()
    unexpected = [name for name in untracked if not (root / name).resolve().is_relative_to(allowed)]
    if unexpected:
        raise ValueError("source tree contains untracked files outside artifact directory")


def _export_clean_revision(root: Path, revision: str, destination: Path) -> None:
    """Export only committed bytes for revision into a new directory."""
    destination.mkdir(parents=True, exist_ok=False)
    result = subprocess.run(
        ["git", "archive", "--format=tar", revision],
        cwd=root,
        check=True,
        capture_output=True,
        timeout=120,
    )
    with tarfile.open(fileobj=io.BytesIO(result.stdout), mode="r:") as archive:
        members = archive.getmembers()
        _safe_member_names([member.name for member in members])
        if any(not (member.isfile() or member.isdir()) for member in members):
            raise ValueError("git archive contains a link or special entry")
        archive.extractall(destination, filter="data")


def build_release_artifacts(
    directory: Path, *, revision: str, root: Path = ROOT
) -> None:
    """Build distributions from a fresh export of the asserted clean HEAD."""
    root = root.resolve()
    directory = directory.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    if any(directory.iterdir()):
        raise ValueError("release artifact directory must be empty before build")
    _validate_source(root, directory, revision)
    with tempfile.TemporaryDirectory(prefix="edc-release-export-") as raw:
        export = Path(raw) / "source"
        _export_clean_revision(root, revision, export)
        _run(
            [sys.executable, "-m", "build", "--outdir", str(directory)],
            cwd=export,
            timeout=600,
        )


def _tracked_package_files(root: Path, revision: str) -> list[str]:
    return sorted(
        path.replace("\\", "/")
        for path in _run(
            [
                "git",
                "ls-tree",
                "-r",
                "--name-only",
                revision,
                "--",
                "edc_translation",
            ],
            cwd=root,
        ).stdout.splitlines()
        if path
    )


def _verify_artifact_inventory(path: Path, *, root: Path, revision: str) -> None:
    """Bind packaged application files byte-for-byte to committed source."""
    tracked = _tracked_package_files(root, revision)
    expected = {
        name: subprocess.run(
            ["git", "show", f"{revision}:{name}"],
            cwd=root,
            check=True,
            capture_output=True,
            timeout=30,
        ).stdout
        for name in tracked
    }
    def content_matches(name: str, packaged_bytes: bytes) -> bool:
        source_bytes = expected[name]
        if Path(name).suffix.casefold() in {".py", ".json", ".html", ".txt"}:
            return packaged_bytes.replace(b"\r\n", b"\n") == source_bytes.replace(
                b"\r\n", b"\n"
            )
        return packaged_bytes == source_bytes

    if path.suffix == ".whl":
        with zipfile.ZipFile(path) as wheel_archive:
            wheel_files = {
                name for name in wheel_archive.namelist() if not name.endswith("/")
            }
            packaged = {
                name for name in wheel_files if name.startswith("edc_translation/")
            }
            if packaged != set(tracked):
                raise ValueError("wheel package inventory does not match tracked source")
            dist_info = f"edc_translation-{project_version(root)}.dist-info"
            allowed_metadata = {
                f"{dist_info}/METADATA",
                f"{dist_info}/WHEEL",
                f"{dist_info}/entry_points.txt",
                f"{dist_info}/top_level.txt",
                f"{dist_info}/RECORD",
            }
            project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
            license_payloads = {
                f"{dist_info}/licenses/{path.name}"
                for pattern in project.get("license-files", [])
                for path in root.glob(str(pattern))
            }
            if wheel_files != set(tracked) | allowed_metadata | license_payloads:
                raise ValueError("wheel contains an unexpected payload file")
            for name in expected:
                if not content_matches(name, wheel_archive.read(name)):
                    raise ValueError(
                        f"wheel content does not match source revision: {name}"
                    )
            expected_scripts = {
                str(name): str(value) for name, value in project.get("scripts", {}).items()
            }
            if _entry_points(wheel_archive.read(f"{dist_info}/entry_points.txt")) != expected_scripts:
                raise ValueError("wheel console entry points do not match project metadata")
        return
    with tarfile.open(path, "r:gz") as source_archive:
        sdist_files = {
            member.name: member
            for member in source_archive.getmembers()
            if member.isfile()
        }
        roots = {PurePosixPath(name).parts[0] for name in sdist_files}
        if len(roots) != 1:
            raise ValueError("sdist must contain one root directory")
        prefix = next(iter(roots))
        packaged = {
            "/".join(PurePosixPath(name).parts[1:])
            for name in sdist_files
            if len(PurePosixPath(name).parts) > 1
            and PurePosixPath(name).parts[1] == "edc_translation"
        }
        if packaged != set(tracked):
            raise ValueError("sdist package inventory does not match tracked source")
        for name in expected:
            stream = source_archive.extractfile(sdist_files[f"{prefix}/{name}"])
            if stream is None or not content_matches(name, stream.read()):
                raise ValueError(
                    f"sdist content does not match source revision: {name}"
                )
        project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        bound_source = {"README.md", "pyproject.toml"} | set(tracked)
        bound_source |= {
            path.relative_to(root).as_posix()
            for pattern in project.get("license-files", [])
            for path in root.glob(str(pattern))
        }
        bound_source |= {
            name
            for name in _run(
                ["git", "ls-tree", "-r", "--name-only", revision, "--", "tests"],
                cwd=root,
            ).stdout.splitlines()
            if Path(name).suffix == ".py" and len(PurePosixPath(name).parts) == 2
        }
        generated = {
            "PKG-INFO",
            "setup.cfg",
            "edc_translation.egg-info/PKG-INFO",
            "edc_translation.egg-info/SOURCES.txt",
            "edc_translation.egg-info/dependency_links.txt",
            "edc_translation.egg-info/entry_points.txt",
            "edc_translation.egg-info/requires.txt",
            "edc_translation.egg-info/top_level.txt",
        }
        relative_files = {
            "/".join(PurePosixPath(name).parts[1:]) for name in sdist_files
        }
        if relative_files != bound_source | generated:
            raise ValueError("sdist contains an unexpected or missing payload file")
        for name in bound_source:
            stream = source_archive.extractfile(sdist_files[f"{prefix}/{name}"])
            source_bytes = subprocess.run(
                ["git", "show", f"{revision}:{name}"], cwd=root, check=True, capture_output=True
            ).stdout
            if stream is None or stream.read().replace(b"\r\n", b"\n") != source_bytes.replace(b"\r\n", b"\n"):
                raise ValueError(f"sdist source content does not match revision: {name}")


def artifact_manifest(directory: Path, *, revision: str, root: Path = ROOT) -> dict[str, Any]:
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("release artifact directory must be a regular directory")
    directory = directory.resolve()
    _validate_source(root.resolve(), directory, revision)
    entries = sorted(directory.iterdir(), key=lambda value: value.name.casefold())
    if any(path.is_symlink() or not path.is_file() for path in entries):
        raise ValueError("release artifact directory contains a link or non-file entry")
    normalized = [path.name.casefold() for path in entries]
    if len(normalized) != len(set(normalized)):
        raise ValueError("release artifact names collide after normalization")
    wheels = [path for path in entries if path.suffix == ".whl"]
    sdists = [path for path in entries if path.name.endswith(".tar.gz")]
    if len(entries) != 2 or len(wheels) != 1 or len(sdists) != 1:
        raise ValueError("release requires exactly one wheel and one source distribution")
    version = project_version(root)
    artifacts = []
    for path in entries:
        metadata = _artifact_metadata(path)
        name, artifact_version = str(metadata["Name"]), str(metadata["Version"])
        _verify_packaging_metadata(metadata, root=root)
        _verify_artifact_inventory(path, root=root, revision=revision)
        if name.casefold().replace("_", "-") != "edc-translation" or artifact_version != version:
            raise ValueError("artifact metadata name/version does not match project metadata")
        expected_prefix = f"edc_translation-{version}-"
        if path.suffix == ".whl" and not (
            path.name.startswith(expected_prefix) and path.name.endswith(".whl")
        ):
            raise ValueError("wheel filename version does not match project metadata")
        if path.name.endswith(".tar.gz") and path.name not in {
            f"edc_translation-{version}.tar.gz",
            f"edc-translation-{version}.tar.gz",
        }:
            raise ValueError("sdist filename version does not match project metadata")
        raw = path.read_bytes()
        artifacts.append({"name": path.name, "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest()})
    manifest: dict[str, Any] = {
        "schema_version": "edc-release-artifacts-v1",
        "project": "edc-translation",
        "version": version,
        "source_revision": revision,
        "artifacts": artifacts,
    }
    canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    manifest["manifest_sha256"] = hashlib.sha256(canonical).hexdigest()
    return manifest


def _wheelhouse_files(directory: Path) -> list[Path]:
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("wheelhouse must be a regular directory")
    entries = sorted(directory.iterdir(), key=lambda value: value.name.casefold())
    if not entries:
        raise ValueError("wheelhouse must contain at least one wheel")
    if any(path.is_symlink() or not path.is_file() for path in entries):
        raise ValueError("wheelhouse contains a link or non-file entry")
    normalized = [path.name.casefold() for path in entries]
    if len(normalized) != len(set(normalized)):
        raise ValueError("wheelhouse names collide after normalization")
    if any(path.suffix.casefold() != ".whl" for path in entries):
        raise ValueError("wheelhouse may contain only wheel files")
    return entries


def build_offline_wheelhouse(
    directory: Path, *, profile: str, root: Path = ROOT
) -> None:
    install_target = _install_target(root, profile)
    if directory.exists():
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError("wheelhouse output must be a regular directory")
        if any(directory.iterdir()):
            raise ValueError("wheelhouse output directory must be empty before build")
    else:
        directory.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="edc-wheelhouse-builder-") as raw:
        builder = Path(raw) / "venv"
        _run([sys.executable, "-m", "venv", str(builder)], cwd=root)
        python = builder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        _run(
            [
                str(python),
                "-m",
                "pip",
                "wheel",
                "--wheel-dir",
                str(directory),
                "setuptools>=68",
                "wheel",
                install_target,
            ],
            cwd=root,
            timeout=600,
        )
    _wheelhouse_files(directory)


def wheelhouse_manifest(
    directory: Path, *, profile: str, revision: str, root: Path = ROOT
) -> dict[str, Any]:
    _install_target(root, profile)
    _validate_revision(root.resolve(), revision)
    wheels = []
    for path in _wheelhouse_files(directory):
        metadata = _artifact_metadata(path)
        name = str(metadata.get("Name", "")).strip()
        version = str(metadata.get("Version", "")).strip()
        if not name or not version:
            raise ValueError(f"wheel metadata is missing name or version: {path.name}")
        raw = path.read_bytes()
        wheels.append(
            {
                "distribution": canonicalize_name(name),
                "version": version,
                "name": path.name,
                "size": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
            }
        )
    manifest: dict[str, Any] = {
        "schema_version": "edc-release-wheelhouse-v1",
        "project": "edc-translation",
        "source_revision": revision,
        "install_profile": profile,
        "wheels": wheels,
    }
    canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    manifest["manifest_sha256"] = hashlib.sha256(canonical).hexdigest()
    return manifest


def verify_wheelhouse_manifest(
    directory: Path, manifest_path: Path, *, profile: str, root: Path = ROOT
) -> None:
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise ValueError("wheelhouse manifest must be a regular local file")
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError("wheelhouse manifest is not valid JSON") from exc
    if not isinstance(payload, dict):
        raise ValueError("wheelhouse manifest must be a JSON object")
    unsigned = dict(payload)
    recorded_digest = unsigned.pop("manifest_sha256", None)
    canonical = json.dumps(unsigned, sort_keys=True, separators=(",", ":")).encode()
    if recorded_digest != hashlib.sha256(canonical).hexdigest():
        raise ValueError("wheelhouse manifest checksum mismatch")
    if payload.get("schema_version") != "edc-release-wheelhouse-v1":
        raise ValueError("wheelhouse manifest schema is unsupported")
    if payload.get("install_profile") != profile:
        raise ValueError("wheelhouse manifest install profile mismatch")
    revision = payload.get("source_revision")
    if not isinstance(revision, str):
        raise ValueError("wheelhouse manifest source revision is invalid")
    expected = wheelhouse_manifest(
        directory, profile=profile, revision=revision, root=root
    )
    if payload != expected:
        raise ValueError("wheelhouse contents do not match the retained manifest")


def _installed_version(python: Path) -> str:
    return _run(
        [str(python), "-c", "import importlib.metadata as m; print(m.version('edc-translation'))"],
        cwd=python.parent,
    ).stdout.strip()


def installed_artifact_smoke(
    artifact: Path,
    *,
    wheelhouse: Path,
    wheelhouse_manifest_path: Path,
    profile: str,
    previous: Path | None = None,
) -> None:
    if (
        artifact.is_symlink()
        or not artifact.is_file()
        or wheelhouse.is_symlink()
        or not wheelhouse.is_dir()
    ):
        raise ValueError("artifacts and wheelhouse must be regular local paths")
    if wheelhouse_manifest_path.is_symlink() or not wheelhouse_manifest_path.is_file():
        raise ValueError("wheelhouse manifest must be a regular local file")
    if previous is not None and (previous.is_symlink() or not previous.is_file()):
        raise ValueError("previous artifact must be a regular local file")
    artifact = artifact.resolve(strict=True)
    wheelhouse = wheelhouse.resolve(strict=True)
    wheelhouse_manifest_path = wheelhouse_manifest_path.resolve(strict=True)
    if previous is not None:
        previous = previous.resolve(strict=True)
    verify_wheelhouse_manifest(
        wheelhouse, wheelhouse_manifest_path, profile=profile
    )
    candidate_version = str(_artifact_metadata(artifact)["Version"])
    with tempfile.TemporaryDirectory(prefix="edc-release-smoke-") as raw:
        isolated_cwd = Path(raw)
        venv = isolated_cwd / "venv"
        _run([sys.executable, "-m", "venv", str(venv)], cwd=isolated_cwd)
        python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        install_base = [
            str(python),
            "-m",
            "pip",
            "install",
            "--no-index",
            "--no-cache-dir",
            "--find-links",
            str(wheelhouse),
            "--timeout",
            "5",
        ]
        if previous is not None:
            previous_version = str(_artifact_metadata(previous)["Version"])
            _run([*install_base, _install_target(previous, profile)], cwd=isolated_cwd)
            if _installed_version(python) != previous_version:
                raise RuntimeError("previous artifact installed version mismatch")
        _run(
            [
                *install_base,
                "--upgrade",
                "--force-reinstall",
                _install_target(artifact, profile),
            ],
            cwd=isolated_cwd,
        )
        if _installed_version(python) != candidate_version:
            raise RuntimeError("candidate artifact installed version mismatch")
        _run([str(python), "-c", "import edc_translation"], cwd=isolated_cwd)
        fixture = isolated_cwd / "document-bundle-v1.json"
        translated = isolated_cwd / "translation-bundle-v1.json"
        shutil.copy2(
            ROOT / "tests/fixtures/edc_contracts/document-bundle-v1.valid.json",
            fixture,
        )
        console_script = python.parent / (
            "edc-translation.exe" if os.name == "nt" else "edc-translation"
        )
        _run(
            [
                str(console_script),
                "translate",
                str(fixture),
                "--target",
                "fr",
                "--provider",
                "deterministic_ci",
                "--out",
                str(translated),
            ],
            cwd=isolated_cwd,
        )
        translation_probe = """
import json
import pathlib
import sys
from edc_translation.contracts import validate_translation_bundle

payload = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
validate_translation_bundle(payload)
assert payload["engine_provider"]["id"] == "deterministic_ci"
assert payload["document_id"] == "doc-fixture-001"
"""
        _run(
            [str(python), "-c", translation_probe, str(translated)],
            cwd=isolated_cwd,
        )
        record_probe = (
            "import csv,importlib.metadata as m,pathlib; d=m.distribution('edc-translation'); "
            "p=pathlib.Path(d.locate_file('')); r=next(d.locate_file(x) for x in d.files if str(x).endswith('.dist-info/RECORD')); "
            "print('\\n'.join(str((p/pathlib.PurePosixPath(row[0])).resolve()) for row in csv.reader(open(r,encoding='utf-8')) if row))"
        )
        installed_paths = set(_run([str(python), "-c", record_probe], cwd=isolated_cwd).stdout.splitlines())
        record_paths_file = isolated_cwd / "installed-record-paths.txt"
        record_paths_file.write_text(
            "\n".join(sorted(installed_paths)), encoding="utf-8"
        )
        _run([str(python), "-m", "pip", "uninstall", "-y", "edc-translation"], cwd=isolated_cwd)
        command_names = repr(CONSOLE_SCRIPTS)
        absence_probe = f"""
import importlib.metadata as metadata
import importlib.util
import pathlib
import sys

assert importlib.util.find_spec("edc_translation") is None
try:
    metadata.distribution("edc-translation")
except metadata.PackageNotFoundError:
    pass
else:
    raise AssertionError("distribution metadata remains")
scripts = pathlib.Path(sys.executable).parent
assert all(not (scripts / (name + (".exe" if sys.platform == "win32" else ""))).exists() for name in {command_names})
recorded = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
assert all(not pathlib.Path(value).exists() for value in recorded)
"""
        _run([str(python), "-c", absence_probe, str(record_paths_file)], cwd=isolated_cwd)


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check-metadata")
    tag = sub.add_parser("check-tag")
    tag.add_argument("tag")
    policy = sub.add_parser("check-policy")
    policy.add_argument("--tag", required=True)
    policy.add_argument("--source-revision", required=True)
    policy.add_argument("--repository-owner", required=True)
    policy.add_argument("--repository-visibility", required=True)
    build = sub.add_parser("build")
    build.add_argument("directory", type=Path)
    build.add_argument("--revision", required=True)
    manifest = sub.add_parser("manifest")
    manifest.add_argument("directory", type=Path)
    manifest.add_argument("--revision", required=True)
    manifest.add_argument("--output", type=Path, required=True)
    wheelhouse = sub.add_parser("wheelhouse")
    wheelhouse.add_argument("directory", type=Path)
    wheelhouse.add_argument("--install-profile", required=True)
    wheelhouse_inventory = sub.add_parser("wheelhouse-manifest")
    wheelhouse_inventory.add_argument("directory", type=Path)
    wheelhouse_inventory.add_argument("--install-profile", required=True)
    wheelhouse_inventory.add_argument("--revision", required=True)
    wheelhouse_inventory.add_argument("--output", type=Path, required=True)
    smoke = sub.add_parser("smoke")
    smoke.add_argument("artifact", type=Path)
    smoke.add_argument("--wheelhouse", type=Path, required=True)
    smoke.add_argument("--wheelhouse-manifest", type=Path, required=True)
    smoke.add_argument("--install-profile", required=True)
    smoke.add_argument("--previous", type=Path)
    args = parser.parse_args()
    if args.command == "check-metadata":
        errors = metadata_gate()
        print(json.dumps({"ready": not errors, "errors": errors}, indent=2))
        return 0 if not errors else 2
    if args.command == "check-tag":
        try:
            verify_release_tag(args.tag)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        return 0
    if args.command == "check-policy":
        values = {name: os.environ.get(name, "") for name in RELEASE_POLICY_VARIABLES}
        errors = release_policy_errors(
            values,
            tag=args.tag,
            source_revision=args.source_revision,
            repository_owner=args.repository_owner,
            repository_visibility=args.repository_visibility,
        )
        print(json.dumps({"ready": not errors, "errors": errors}, indent=2))
        return 0 if not errors else 2
    if args.command == "build":
        build_release_artifacts(args.directory, revision=args.revision)
        return 0
    if args.command == "manifest":
        payload = artifact_manifest(args.directory, revision=args.revision)
        args.output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return 0
    if args.command == "wheelhouse":
        build_offline_wheelhouse(
            args.directory, profile=args.install_profile
        )
        return 0
    if args.command == "wheelhouse-manifest":
        payload = wheelhouse_manifest(
            args.directory,
            profile=args.install_profile,
            revision=args.revision,
        )
        args.output.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        return 0
    installed_artifact_smoke(
        args.artifact,
        wheelhouse=args.wheelhouse,
        wheelhouse_manifest_path=args.wheelhouse_manifest,
        profile=args.install_profile,
        previous=args.previous,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
