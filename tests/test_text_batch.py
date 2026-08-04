from __future__ import annotations

import json
from pathlib import Path

import pytest

from edc_translation.client import TranslationClient
from edc_translation.service import (
    get_text_file_batch_log_text,
    get_text_file_batch_logs,
    get_text_file_batch_outputs,
    get_text_file_batch_status,
    save_text_file_batch_log,
    submit_text_file_batch_job,
)
from edc_translation.text_batch import (
    TextFileBatchRepository,
    detect_text_encoding,
    read_text_file,
    write_text_file,
)


def test_detect_text_encoding_handles_utf8_utf16_and_ansi(tmp_path: Path):
    utf8 = tmp_path / "utf8.txt"
    utf16 = tmp_path / "utf16.txt"
    ansi = tmp_path / "ansi.txt"
    utf8.write_text("Hello café", encoding="utf-8")
    utf16.write_text("Hello café", encoding="utf-16")
    ansi.write_bytes("Hello café".encode("cp1252"))

    assert detect_text_encoding(utf8.read_bytes()).encoding == "utf-8"
    assert detect_text_encoding(utf16.read_bytes()).encoding == "utf-16"

    decoded = read_text_file(ansi)
    assert decoded.text == "Hello café"
    assert decoded.encoding in {"cp1252", "cp1250", "latin-1"}


def test_text_file_batch_translates_folder_and_writes_outputs(tmp_path: Path):
    source = tmp_path / "input"
    nested = source / "nested"
    output = tmp_path / "output"
    nested.mkdir(parents=True)
    (source / "utf8.txt").write_text("Hello.", encoding="utf-8")
    (nested / "utf16.txt").write_text("World.", encoding="utf-16")
    (source / "ansi.txt").write_bytes("Café.".encode("cp1252"))
    repository = TextFileBatchRepository()

    job = submit_text_file_batch_job(
        source_path=source,
        output_dir=output,
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        output_encoding="utf-16",
        repository=repository,
        run_async=False,
    )

    assert job["status"] == "succeeded"
    assert job["total_files"] == 3
    assert job["processed_files"] == 3
    assert job["failed_files"] == 0
    assert (output / "utf8.txt").read_text(encoding="utf-16") == "Hello. [en->fr]"
    assert (output / "nested" / "utf16.txt").read_text(encoding="utf-16") == (
        "World. [en->fr]"
    )
    assert (output / "ansi.txt.translation-bundle.json").is_file()

    status = get_text_file_batch_status(job["job_id"], repository=repository)
    logs = get_text_file_batch_logs(job["job_id"], repository=repository)
    outputs = get_text_file_batch_outputs(job["job_id"], repository=repository)
    manifest = json.loads(Path(status["manifest_path"]).read_text(encoding="utf-8"))

    assert status["terminal"] is True
    assert any("Converted file" in entry["message"] for entry in logs["logs"])
    assert len(outputs["files"]) == 3
    assert manifest["job_id"] == job["job_id"]
    assert manifest["status"] == "succeeded"
    assert manifest["manifest_path"] == status["manifest_path"]


def test_text_file_batch_auto_detects_source_language_and_saves_log(tmp_path: Path):
    source = tmp_path / "input"
    output = tmp_path / "output"
    source.mkdir()
    (source / "english.txt").write_text("Hello world.", encoding="utf-8")
    repository = TextFileBatchRepository()

    job = submit_text_file_batch_job(
        source_path=source,
        output_dir=output,
        source_language="auto",
        target_language="fr",
        provider_id="deterministic_ci",
        repository=repository,
        run_async=False,
    )
    outputs = get_text_file_batch_outputs(job["job_id"], repository=repository)
    log_text = get_text_file_batch_log_text(job["job_id"], repository=repository)
    saved = save_text_file_batch_log(
        job["job_id"],
        log_path=output / "custom.log",
        repository=repository,
    )

    assert outputs["files"][0]["effective_source_language"] == "en"
    assert outputs["files"][0]["language_detection"]["provider"] in {
        "heuristic",
        "ascii-default",
        "facebook-fasttext-lid",
    }
    assert "Detected source language en" in log_text
    assert Path(saved["log_path"]).read_text(encoding="utf-8") == log_text


def test_text_file_batch_rejects_auto_target_language(tmp_path: Path):
    source = tmp_path / "input"
    output = tmp_path / "output"
    source.mkdir()
    (source / "english.txt").write_text("Hello world.", encoding="utf-8")
    repository = TextFileBatchRepository()

    job = submit_text_file_batch_job(
        source_path=source,
        output_dir=output,
        source_language="auto",
        target_language="auto",
        provider_id="deterministic_ci",
        repository=repository,
        run_async=False,
    )

    assert job["status"] == "failed"
    assert "target_language=auto is not supported" in job["error"]["message"]


def test_text_file_batch_match_source_output_encoding(tmp_path: Path):
    source = tmp_path / "input"
    output = tmp_path / "output"
    source.mkdir()
    (source / "source.txt").write_text("Hello.", encoding="utf-16")
    repository = TextFileBatchRepository()

    job = submit_text_file_batch_job(
        source_path=source,
        output_dir=output,
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        output_encoding="match-source",
        repository=repository,
        run_async=False,
    )
    outputs = get_text_file_batch_outputs(job["job_id"], repository=repository)

    assert outputs["files"][0]["output_encoding"] == "utf-16"
    assert (output / "source.txt").read_text(encoding="utf-16") == "Hello. [en->fr]"


def test_translation_client_supports_text_file_batch(tmp_path: Path):
    source = tmp_path / "input"
    output = tmp_path / "output"
    source.mkdir()
    (source / "one.txt").write_text("Hello.", encoding="utf-8")
    client = TranslationClient()

    job = client.submit_text_file_batch(
        source_path=source,
        output_dir=output,
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        run_async=False,
    )

    assert client.get_text_file_batch_status(job["job_id"])["status"] == "succeeded"
    assert client.get_text_file_batch_outputs(job["job_id"])["files"][0]["status"] == (
        "succeeded"
    )
    assert any(
        entry["message"] == "Batch translation completed"
        for entry in client.get_text_file_batch_logs(job["job_id"])["logs"]
    )
    assert "Batch translation completed" in client.get_text_file_batch_log_text(
        job["job_id"]
    )
    saved = client.save_text_file_batch_log(job["job_id"], log_path=output / "client.log")
    assert Path(saved["log_path"]).is_file()


def test_write_text_file_refuses_final_component_symlink(tmp_path: Path):
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    jail = tmp_path / "jail"
    jail.mkdir()
    leaf = jail / "out.txt"
    leaf.symlink_to(outside)

    with pytest.raises(ValueError, match="symlink"):
        write_text_file(
            leaf,
            "pwned",
            output_encoding="utf-8",
            source_encoding="utf-8",
            confine_root=jail,
        )
    assert outside.read_text(encoding="utf-8") == "secret"


def test_write_text_file_refuses_intermediate_symlink_dir(tmp_path: Path):
    outside = tmp_path / "outside"
    outside.mkdir()
    outside_marker = outside / "a.txt"
    outside_marker.write_text("keep", encoding="utf-8")
    jail = tmp_path / "jail"
    out = jail / "out"
    out.mkdir(parents=True)
    sub = out / "sub"
    sub.symlink_to(outside)
    target = sub / "a.txt"

    with pytest.raises(ValueError, match="intermediate symlink"):
        write_text_file(
            target,
            "pwned",
            output_encoding="utf-8",
            source_encoding="utf-8",
            confine_root=jail,
        )
    assert outside_marker.read_text(encoding="utf-8") == "keep"
    assert not (outside / "a.txt").read_text(encoding="utf-8") == "pwned"
    assert outside_marker.read_text(encoding="utf-8") == "keep"


def test_write_text_file_openat_blocks_intermediate_swap_after_mkdir(tmp_path: Path):
    """Static plant of intermediate symlink after parent dirs exist (open race class).

    Simulates the post-mkdir TOCTOU: path components look like a normal nested
    write under confine_root, but an intermediate dir is already a symlink.
    openat(O_NOFOLLOW) must fail closed and not write outside.
    """
    outside = tmp_path / "outside"
    outside.mkdir()
    jail = tmp_path / "jail"
    out = jail / "out"
    out.mkdir(parents=True)
    # Legitimate nested dir first (as mkdir would create), then swap to symlink.
    nested = out / "nested"
    nested.mkdir()
    nested.rmdir()
    nested.symlink_to(outside)
    target = nested / "translated.txt"

    with pytest.raises(ValueError, match="symlink"):
        write_text_file(
            target,
            "escaped-content",
            output_encoding="utf-8",
            source_encoding="utf-8",
            confine_root=jail,
        )
    assert list(outside.iterdir()) == []


def test_write_text_file_confined_happy_path(tmp_path: Path):
    jail = tmp_path / "jail"
    nested = jail / "out" / "nested"
    target = nested / "ok.txt"
    encoding = write_text_file(
        target,
        "hello",
        output_encoding="utf-8",
        source_encoding="utf-8",
        confine_root=jail,
    )
    assert encoding == "utf-8"
    assert target.read_text(encoding="utf-8") == "hello"


def test_save_batch_log_rejects_path_outside_job_output_even_under_batch_root(
    tmp_path: Path,
):
    """log_path may not target sibling trees under BATCH_ROOT (C10 dual fence)."""
    from edc_translation.text_batch import save_batch_log

    batch = tmp_path / "batch"
    source = batch / "in"
    output = batch / "out"
    sibling = batch / "other"
    source.mkdir(parents=True)
    output.mkdir(parents=True)
    sibling.mkdir(parents=True)
    (source / "a.txt").write_text("Hello.", encoding="utf-8")
    victim = sibling / "important.txt"
    victim.write_text("KEEP", encoding="utf-8")
    repository = TextFileBatchRepository()

    job = submit_text_file_batch_job(
        source_path=source,
        output_dir=output,
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        batch_root=batch,
        repository=repository,
        run_async=False,
        write_translation_bundles=False,
        write_manifest=False,
    )
    assert job["status"] == "succeeded"
    live = repository.get(job["job_id"])

    with pytest.raises(ValueError, match="job output_dir"):
        save_batch_log(live, log_path=victim)
    assert victim.read_text(encoding="utf-8") == "KEEP"

    # Happy path under job output still works with batch_root pin.
    saved = save_batch_log(live, log_path=output / "translation-batch.log")
    assert Path(saved).is_file()
    assert Path(saved).read_text(encoding="utf-8").startswith("20")


def test_save_batch_log_default_rejects_output_dir_rebind_outside_batch_root(
    tmp_path: Path,
):
    from edc_translation.text_batch import save_batch_log

    batch = tmp_path / "batch"
    outside = tmp_path / "outside"
    source = batch / "in"
    output = batch / "out"
    source.mkdir(parents=True)
    output.mkdir(parents=True)
    outside.mkdir(parents=True)
    (source / "a.txt").write_text("Hello.", encoding="utf-8")
    repository = TextFileBatchRepository()

    job = submit_text_file_batch_job(
        source_path=source,
        output_dir=output,
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        batch_root=batch,
        repository=repository,
        run_async=False,
        write_translation_bundles=False,
        write_manifest=False,
    )
    live = repository.get(job["job_id"])
    real = batch / "out.real"
    output.rename(real)
    output.symlink_to(outside)

    # C11: symlink rebind of output_dir is refused before resolve (also covers
    # outside landing). Message may be rebind refuse or escaped batch_root.
    with pytest.raises(ValueError, match="rebind|symlink|escaped batch_root"):
        save_batch_log(live)
    assert not (outside / "translation-batch.log").exists()


def test_save_batch_log_rejects_in_jail_sibling_rebind_of_output_dir(
    tmp_path: Path,
):
    """Dual fence dest must not slide to a sibling under BATCH_ROOT (C11)."""
    from edc_translation.text_batch import save_batch_log

    batch = tmp_path / "batch"
    source = batch / "in"
    output = batch / "out"
    sibling = batch / "other"
    source.mkdir(parents=True)
    output.mkdir(parents=True)
    sibling.mkdir(parents=True)
    (source / "a.txt").write_text("Hello.", encoding="utf-8")
    victim = sibling / "important.txt"
    victim.write_text("KEEP", encoding="utf-8")
    repository = TextFileBatchRepository()

    job = submit_text_file_batch_job(
        source_path=source,
        output_dir=output,
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        batch_root=batch,
        repository=repository,
        run_async=False,
        write_translation_bundles=False,
        write_manifest=False,
    )
    live = repository.get(job["job_id"])
    real = batch / "out.real"
    output.rename(real)
    output.symlink_to(sibling)

    with pytest.raises(ValueError, match="rebind|symlink"):
        save_batch_log(live)
    assert not (sibling / "translation-batch.log").exists()
    assert victim.read_text(encoding="utf-8") == "KEEP"

    with pytest.raises(ValueError, match="rebind|symlink|job output_dir"):
        save_batch_log(live, log_path="planted.log")
    assert not (sibling / "planted.log").exists()
    assert victim.read_text(encoding="utf-8") == "KEEP"


def test_worker_refuses_in_jail_sibling_rebind_of_output_dir(tmp_path: Path):
    """Worker must not write translation outputs into a sibling after rebind."""
    batch = tmp_path / "batch"
    source = batch / "in"
    output = batch / "out"
    sibling = batch / "other"
    source.mkdir(parents=True)
    output.mkdir(parents=True)
    sibling.mkdir(parents=True)
    (source / "a.txt").write_text("Hello.", encoding="utf-8")
    (sibling / "keep.txt").write_text("KEEP", encoding="utf-8")
    repository = TextFileBatchRepository()

    # Pin via create, then rebind before synchronous run by using a custom flow:
    # submit with run_async=False after rebind requires intercepting between pin
    # and worker — rebind the path after a first successful job's pin pattern by
    # calling the worker helper with settings that point at a rebound path.
    from edc_translation.text_batch import _run_text_file_batch_job

    pinned_source = str(source.resolve())
    pinned_output = str(output.resolve())
    pinned_batch = str(batch.resolve())
    # Create job shell with pinned settings, then rebind before run.
    job = repository.create(
        source_path=pinned_source,
        output_dir=pinned_output,
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        settings={
            "input_encoding": "utf-8",
            "output_encoding": "utf-8",
            "recursive": True,
            "file_extensions": [".txt"],
            "allow_nc_licensed": False,
            "certified": False,
            "tenant_id": "standalone",
            "glossary_ids": [],
            "instruction_set_id": None,
            "write_translation_bundles": False,
            "write_manifest": False,
            "continue_on_error": True,
            "persistence": "process_local_in_memory",
            "language_detection": "test",
            "pinned_source_path": pinned_source,
            "pinned_output_dir": pinned_output,
            "batch_root": pinned_batch,
        },
    )
    real = batch / "out.real"
    output.rename(real)
    output.symlink_to(sibling)

    _run_text_file_batch_job(
        job_id=job.job_id,
        source_path=pinned_source,
        output_dir=pinned_output,
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        settings=job.settings,
        repository=repository,
    )
    finished = repository.get(job.job_id)
    assert finished.status == "failed"
    assert not (sibling / "a.txt").exists()
    assert (sibling / "keep.txt").read_text(encoding="utf-8") == "KEEP"


def test_submit_refuses_output_dir_symlink_into_sibling_under_batch_root(
    tmp_path: Path,
):
    """Plant-at-submit output_dir symlink must not pin into a co-tenant tree (C12)."""
    batch = tmp_path / "batch"
    a_out = batch / "tenantA" / "out"
    b_in = batch / "tenantB" / "in"
    b_out = batch / "tenantB" / "out"
    a_out.mkdir(parents=True)
    b_in.mkdir(parents=True)
    (a_out / "keep.txt").write_text("KEEP_A", encoding="utf-8")
    (b_in / "b.txt").write_text("Hello from B.", encoding="utf-8")
    b_out.symlink_to(a_out)
    repository = TextFileBatchRepository()

    with pytest.raises(ValueError, match="rebind|symlink"):
        submit_text_file_batch_job(
            source_path=b_in,
            output_dir=b_out,
            source_language="en",
            target_language="fr",
            provider_id="deterministic_ci",
            batch_root=batch,
            repository=repository,
            run_async=False,
            write_translation_bundles=True,
            write_manifest=True,
        )
    assert (a_out / "keep.txt").read_text(encoding="utf-8") == "KEEP_A"
    assert not (a_out / "b.txt").exists()
    assert not list(a_out.glob("*.translation-bundle.json"))


def test_submit_refuses_intermediate_symlink_output_path(tmp_path: Path):
    """Intermediate dir symlink on output_dir must not pin into sibling (C12)."""
    batch = tmp_path / "batch"
    a_out = batch / "A" / "out"
    b_in = batch / "B" / "in"
    b_mid = batch / "B" / "mid"
    a_out.mkdir(parents=True)
    b_in.mkdir(parents=True)
    (a_out / "keep.txt").write_text("KEEP", encoding="utf-8")
    (b_in / "b.txt").write_text("Bee.", encoding="utf-8")
    b_mid.symlink_to(batch / "A")
    out_via = b_mid / "out"
    repository = TextFileBatchRepository()

    with pytest.raises(ValueError, match="rebind|symlink"):
        submit_text_file_batch_job(
            source_path=b_in,
            output_dir=out_via,
            source_language="en",
            target_language="fr",
            provider_id="deterministic_ci",
            batch_root=batch,
            repository=repository,
            run_async=False,
            write_translation_bundles=False,
            write_manifest=False,
        )
    assert (a_out / "keep.txt").read_text(encoding="utf-8") == "KEEP"
    assert not (a_out / "b.txt").exists()


def test_submit_refuses_source_path_symlink_into_sibling(tmp_path: Path):
    """source_path symlink must not pin reads of a co-tenant source tree (C12)."""
    batch = tmp_path / "batch"
    a_in = batch / "tenantA" / "in"
    b_in = batch / "tenantB" / "in"
    b_out = batch / "tenantB" / "out"
    a_in.mkdir(parents=True)
    b_out.mkdir(parents=True)
    (a_in / "secret.txt").write_text("TenantA-secret.", encoding="utf-8")
    b_in.symlink_to(a_in)
    repository = TextFileBatchRepository()

    with pytest.raises(ValueError, match="rebind|symlink"):
        submit_text_file_batch_job(
            source_path=b_in,
            output_dir=b_out,
            source_language="en",
            target_language="fr",
            provider_id="deterministic_ci",
            batch_root=batch,
            repository=repository,
            run_async=False,
            write_translation_bundles=False,
            write_manifest=False,
        )
    assert list(b_out.iterdir()) == []
