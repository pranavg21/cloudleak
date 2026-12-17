# Offline CloudLeak container. Run with --network=none --read-only.
#
# The image installs a wheel from dist/ instead of building from source. The release workflow passes the
# exact wheel it published to PyPI, after verifying its build-provenance attestation. To build locally:
#   python -m pip install build && python -m build --wheel && docker build -t cloudleak .
# The base image is pinned by digest (python:3.12.16-slim-trixie); Dependabot proposes updates.
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
LABEL org.opencontainers.image.title="cloudleak" \
      org.opencontainers.image.description="Offline audit for AWS, Azure, GCP and FOCUS billing exports" \
      org.opencontainers.image.licenses="Apache-2.0" \
      org.opencontainers.image.source="https://github.com/pranavg21/cloudleak"
COPY dist/*.whl /tmp/wheel/
RUN set -eu; set -- /tmp/wheel/*.whl; \
    [ "$#" -eq 1 ] || { echo "expected exactly one wheel in dist/, found $#" >&2; exit 1; }; \
    pip install --no-cache-dir "$1" && rm -rf /tmp/wheel \
 && useradd --create-home --uid 10001 cloudleak
USER 10001
ENV CLOUDLEAK_TEMP_DIR=/tmp PYTHONDONTWRITEBYTECODE=1
WORKDIR /work
ENTRYPOINT ["cloudleak"]
CMD ["--help"]
