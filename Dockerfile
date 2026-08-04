FROM cgr.dev/chainguard/python:latest-dev@sha256:bee63d1fd86c4b31dd2df85bb383be142e8067486e3d469265edb850af93e8e4 AS builder

WORKDIR /home/nonroot/app
COPY --chown=65532:65532 pyproject.toml README.md ./
COPY --chown=65532:65532 requirements/container-*-py314.lock ./requirements/
COPY --chown=65532:65532 edc_translation ./edc_translation
COPY --chown=65532:65532 schemas ./schemas
COPY --chown=65532:65532 container/apply_cpython_htmlparser_cve_2026_15308.py /tmp/

# The pinned Wolfi Python package predates CPython's 3.14 security backport.
# Build an isolated stdlib overlay and verify it byte-for-byte against the
# upstream fixed parser from commit 07efb08123ba9367a7107325adb9d5626dca1ca9.
RUN python /tmp/apply_cpython_htmlparser_cve_2026_15308.py \
      /usr/lib/python3.14/html /home/nonroot/stdlib-overlays/html

RUN python -m venv /home/nonroot/venv
# Install a hash-locked Python 3.14/Linux profile, then install the source tree
# without dependency resolution or an isolated build environment.
ARG EDC_TRANSLATION_INSTALL_PROFILE
RUN case "$EDC_TRANSLATION_INSTALL_PROFILE" in \
      base) lock=requirements/container-base-py314.lock ;; \
      ct2) lock=requirements/container-ct2-py314.lock ;; \
      production) lock=requirements/container-production-py314.lock ;; \
      *) echo "missing or unsupported install profile" >&2; exit 2 ;; \
    esac && \
    /home/nonroot/venv/bin/pip install --no-cache-dir --require-hashes -r "$lock" && \
    /home/nonroot/venv/bin/pip install --no-cache-dir --no-deps --no-build-isolation .

FROM cgr.dev/chainguard/python:latest@sha256:ce9aaca1f826f7f963cd031e98f8c19f993b1843096d395ea919b646e72cb8de

COPY --from=builder --chown=65532:65532 /home/nonroot/venv /home/nonroot/venv
COPY --from=builder --chown=65532:65532 /home/nonroot/stdlib-overlays /home/nonroot/stdlib-overlays
ENV PATH="/home/nonroot/venv/bin:$PATH" \
    PYTHONPATH="/home/nonroot/stdlib-overlays"
WORKDIR /app
USER 65532

# The upstream runtime launches Python by default. Clear that entrypoint so
# Compose and Kubernetes can select API, worker, MCP, or data-plane commands.
ENTRYPOINT []
EXPOSE 8080
CMD ["python", "-m", "uvicorn", "edc_translation.api:app", "--host", "0.0.0.0", "--port", "8080"]
