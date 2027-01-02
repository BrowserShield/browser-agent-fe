#!/usr/bin/env bash
# Pre-cache the GPG passphrase by triggering one signing operation up front.
#
# Why: gpg-agent caches the passphrase for ~10 minutes after first use. If
# the user is about to commit or amend during PR creation, doing this once
# at the start avoids a passphrase prompt mid-flow.
#
# Behavior:
#   - If no signing key is configured, exit 0 (this is fine).
#   - If a signing key is configured, do a no-op clearsign so gpg-agent caches
#     the passphrase. The user sees a pinentry prompt once.
#   - Never fail the script — passphrase caching is best-effort. Log to stderr
#     and exit 0 so the calling skill keeps going.

set -u

SIGNING_KEY="$(git config --get user.signingkey 2>/dev/null || true)"

if [[ -z "${SIGNING_KEY}" ]]; then
  echo "[gpg-precache] no user.signingkey configured; skipping" >&2
  exit 0
fi

# Check whether commit signing is actually enabled. If not, skip.
GPGSIGN="$(git config --get commit.gpgsign 2>/dev/null || true)"
if [[ "${GPGSIGN}" != "true" ]]; then
  echo "[gpg-precache] commit.gpgsign is not true; skipping" >&2
  exit 0
fi

# Probe gpg-agent state. If it already has the passphrase cached, this
# clearsign returns instantly with no prompt.
if echo "precache-$(date +%s)" \
  | gpg --clearsign --local-user "${SIGNING_KEY}" --batch --yes 2>/dev/null \
  | head -c 1 >/dev/null; then
  echo "[gpg-precache] gpg-agent already had passphrase cached" >&2
  exit 0
fi

# Need an interactive prompt — pinentry will pop up.
echo "[gpg-precache] triggering pinentry prompt to cache passphrase..." >&2
if echo "precache-$(date +%s)" \
  | gpg --clearsign --local-user "${SIGNING_KEY}" --yes 2>/dev/null >/dev/null; then
  echo "[gpg-precache] passphrase cached" >&2
else
  echo "[gpg-precache] precache failed (gpg returned non-zero); continuing anyway" >&2
fi

exit 0
