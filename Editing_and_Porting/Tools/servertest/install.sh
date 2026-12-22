#!/bin/sh
# Interactive: SteamCMD asks for the password and Steam Guard code itself, so
# neither is ever passed as an argument, stored in the repo or logged.
set -eu
: "${STEAM_USER:?Set STEAM_USER, e.g. make server-install STEAM_USER=name}"
exec /opt/steamcmd/steamcmd.sh +force_install_dir /arma3 +login "$STEAM_USER" \
    +app_update 233780 -beta "${STEAM_BRANCH:-creatordlc}" validate +quit
