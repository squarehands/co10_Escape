#!/usr/bin/env bash
# PreToolUse(Bash) guard: the Escape build toolchain runs in Docker, never on a host.
#
# Baselines are byte-comparisons. They only hold if every build happens in the
# same environment, so a stray host-Python build can silently invalidate a
# comparison rather than failing loudly. This blocks that path.
#
# Reads the hook payload on stdin; emits a deny decision as JSON, or nothing.
set -uo pipefail

cmd=$(jq -r '.tool_input.command // empty' 2>/dev/null)
[ -z "$cmd" ] && exit 0

# Already containerised, or going through the Makefile which containerises for us.
if printf '%s' "$cmd" | grep -qE '(^|[;&|(]|[[:space:]])(docker|docker-compose|make)([[:space:]]|$)'; then
  exit 0
fi

# Match invocation only. Merely mentioning a path -- grep, cat, ls -- is fine;
# blocking those would make the repo painful to inspect.
exec_via_python='(^|[;&|(]|[[:space:]])python[0-9.]*[[:space:]]+([^;&|]*[[:space:]])?(-m[[:space:]]+escapebuild|([^[:space:];&|]*/)?(compile|pack_addons)\.py)'
exec_direct='(^|[;&|(]|[[:space:]])\./(compile|pack_addons)\.py'

if printf '%s' "$cmd" | grep -qE "$exec_via_python|$exec_direct"; then
  cat <<'JSON'
{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"Blocked: the Escape build toolchain must run inside Docker, not on the host. Baselines are byte-comparisons and only hold when every build uses the same environment. Use the Makefile targets: 'make build FILTER=...', 'make baseline-record FILTER=...', 'make baseline-check FILTER=...', 'make list', or 'make shell' for an interactive container. See Makefile and Dockerfile at the repo root."}}
JSON
  exit 0
fi

exit 0
