# prism-ai-lint as a container: lint the configuration of the mounted directory.
#   docker run --rm -v "$PWD:/w" chrys4/prism-ai-lint .
# The image installs the wheel built by the release workflow (dist/*.whl).
# python:3.13-slim, pinned by digest
FROM python@sha256:2d44738ebf4ce5f63b9d9ea871e9c7cfdc0426f7b0c97cac915fd88ded1d86bb

LABEL org.opencontainers.image.title="prism-ai-lint" \
      org.opencontainers.image.description="Linter, fixer and guard for AI coding-agent configuration." \
      org.opencontainers.image.source="https://github.com/chrysa/prism-ai-lint" \
      org.opencontainers.image.licenses="Apache-2.0"

# uv native (UV-STANDARD): the wheel is installed as a uv tool, with the
# image's own Python; the uv binary is dropped once the install is done.
# pip is removed too: the linter has no runtime dependency, and pip's vendored
# libraries (urllib3, msgpack...) were the only Python packages with known CVEs.
COPY dist/*.whl /tmp/dist/
COPY --from=ghcr.io/astral-sh/uv:0.13.15-python3.14-trixie-slim /usr/local/bin/uv /tmp/uv/uv
RUN UV_NO_CACHE=1 UV_PYTHON_DOWNLOADS=never UV_TOOL_DIR=/opt/uv-tools UV_TOOL_BIN_DIR=/usr/local/bin \
       /tmp/uv/uv tool install --python /usr/local/bin/python3 /tmp/dist/*.whl \
    && rm -rf /tmp/dist /tmp/uv \
    && /usr/local/bin/python3 -m pip uninstall --yes --root-user-action=ignore pip \
    && useradd --create-home --uid 10001 lint

USER lint
WORKDIR /w

# A one-shot CLI, not a service: there is nothing to probe.
HEALTHCHECK NONE

ENTRYPOINT ["prism-ai-lint"]
CMD ["--help"]
