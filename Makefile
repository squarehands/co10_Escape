# Containerised entry points for the Escape build/test toolchain.
#
# Everything runs inside Docker. Do not invoke escapebuild directly on a host --
# host Python versions drift, and baselines are byte-comparisons that only hold
# if every contributor builds in the same environment.

IMAGE       := co10-escape-tools
REPO_ROOT   := $(shell pwd)
# Resolved on the host because a git worktree's .git points outside the mount.
# Overridable (make COMMIT=abc1234) for environments without a usable checkout.
COMMIT      ?= $(shell git rev-parse --short HEAD 2>/dev/null || echo unknown)
FILTER      ?=
OUT         ?= /repo/Build
BASELINE    ?= /repo/.baselines/all.json

# --no-cache-dir keeps layers small; the toolchain has no pip dependencies.
DOCKER_RUN  := docker run --rm \
	-v "$(REPO_ROOT)":/repo \
	-e ESCAPE_COMMIT="$(COMMIT)" \
	-w /repo/Editing_and_Porting/Tools \
	$(IMAGE)

.PHONY: help image build build-all list check-configs reach baseline-record baseline-check server-image server-install server-test server-selftest shell clean

help:
	@echo "Containerised Escape toolchain (all targets run in Docker)"
	@echo
	@echo "  make image             Build the toolchain image"
	@echo "  make list              List mission targets       [FILTER=...]"
	@echo "  make check-configs     Validate configs (seconds, no build)"
	@echo "  make reach             SQF reachability + declaration defects"
	@echo "  make build             Build missions             [FILTER=...]"
	@echo "  make build-all         Build every mission combo"
	@echo "  make baseline-record   Record golden-master hashes [FILTER=...]"
	@echo "  make baseline-check    Verify against baseline     [FILTER=...]"
	@echo "  make server-install    Download the Arma 3 server   STEAM_USER=..."
	@echo "  make server-test       Run a mission on that server [FILTER= MODE=full|init CDLC=]"
	@echo "  make server-selftest   Check the log judging, no Arma needed"
	@echo "  make shell             Interactive shell in the image"
	@echo
	@echo "  FILTER matches island class, mod, or mission name."
	@echo "  Example: make build FILTER=Cam_Lao_Nam"

image:
	docker build -t $(IMAGE) "$(REPO_ROOT)"

list: image
	$(DOCKER_RUN) -m escapebuild.build --repo /repo --list $(if $(FILTER),--filter "$(FILTER)",)

check-configs: image
	$(DOCKER_RUN) -m escapebuild.checkconfigs --repo /repo

reach: image
	$(DOCKER_RUN) -m escapebuild.reach --repo /repo $(if $(CHECK),--check,)

build: image
	$(DOCKER_RUN) -m escapebuild.build --repo /repo --out "$(OUT)" $(if $(FILTER),--filter "$(FILTER)",)

build-all: image
	$(DOCKER_RUN) -m escapebuild.build --repo /repo --out "$(OUT)"

baseline-record: image
	$(DOCKER_RUN) -m escapebuild.baseline record --repo /repo \
		--out "$(BASELINE)" $(if $(FILTER),--filter "$(FILTER)",)

baseline-check: image
	$(DOCKER_RUN) -m escapebuild.baseline check --repo /repo \
		--in "$(BASELINE)" $(if $(FILTER),--filter "$(FILTER)",)

# --- Arma 3 server test. Game files and the Steam session stay in Docker volumes.
SERVER_IMAGE  := co10-escape-server
SERVER_RUN    := docker run --rm --platform linux/amd64 -v co10-escape-arma3:/arma3
STEAM_BRANCH  ?= creatordlc
MODE          ?= full
CDLC          ?= vn
SERVER_FILTER := $(if $(FILTER),$(FILTER),Cam_Lao_Nam)

server-image:
	docker build --platform linux/amd64 -t $(SERVER_IMAGE) "$(REPO_ROOT)/Editing_and_Porting/Tools/servertest"

server-install: server-image
	$(SERVER_RUN) -it -v co10-escape-steam:/root -e STEAM_USER="$(STEAM_USER)" -e STEAM_BRANCH="$(STEAM_BRANCH)" \
		-v "$(REPO_ROOT)/Editing_and_Porting/Tools/servertest/install.sh":/install.sh:ro $(SERVER_IMAGE) sh /install.sh

# No network: the test needs none, and the mission would otherwise report statistics.
server-test: image server-image
	$(DOCKER_RUN) -m escapebuild.servertest prepare --filter "$(SERVER_FILTER)" --mode $(MODE)
	$(SERVER_RUN) --network none -v "$(REPO_ROOT)":/repo -w /repo/Editing_and_Porting/Tools $(SERVER_IMAGE) \
		python3 -m escapebuild.servertest run --mode $(MODE) --mods "$(CDLC)"

server-selftest: image
	$(DOCKER_RUN) -m escapebuild.servertest selftest

shell: image
	docker run --rm -it -v "$(REPO_ROOT)":/repo -e ESCAPE_COMMIT="$(COMMIT)" \
		-w /repo --entrypoint /bin/bash $(IMAGE)

clean:
	rm -rf "$(REPO_ROOT)/Build" "$(REPO_ROOT)/.baseline-tmp"
