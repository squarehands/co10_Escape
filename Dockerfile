# Toolchain image for building and testing co10 Escape missions.
#
# The build tooling is pure Python stdlib, so this image exists mainly to pin an
# interpreter and keep the toolchain off contributors' host machines. Nothing in
# here needs Arma or Windows: mission PBOs are packed by escapebuild/pbo.py.
FROM python:3.12-slim

# git is only used for the {* COMMIT *} fallback. Prefer passing ESCAPE_COMMIT,
# which is what the Makefile and CI do, since git worktrees point outside the
# bind mount and shallow CI checkouts can be detached.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

# Treat the bind-mounted repo as safe; the container user will not own it.
RUN git config --global --add safe.directory '*'

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/repo/Editing_and_Porting/Tools

WORKDIR /repo

ENTRYPOINT ["python3"]
CMD ["-m", "escapebuild.build", "--help"]
