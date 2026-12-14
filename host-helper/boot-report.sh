#!/usr/bin/env bash
set -euo pipefail

OUT_DIR="/var/lib/observer-helper"
STATE_FILE="${OUT_DIR}/boot.json"
TMP_FILE="${OUT_DIR}/boot.json.tmp"

mkdir -p "${OUT_DIR}"

ACTION="${1:-boot}"
TS="$(date -u +"%Y-%m-%dT%H:%M:%SZ")"
BOOT_ID="$(cat /proc/sys/kernel/random/boot_id 2>/dev/null || echo "unknown")"

if [ "${ACTION}" = "shutdown" ]; then
  printf '{"state":"clean_shutdown","boot_id":"%s","timestamp":"%s"}\n' "${BOOT_ID}" "${TS}" > "${TMP_FILE}"
else
  printf '{"state":"running","boot_id":"%s","timestamp":"%s"}\n' "${BOOT_ID}" "${TS}" > "${TMP_FILE}"
fi

chmod 0644 "${TMP_FILE}"
mv "${TMP_FILE}" "${STATE_FILE}"
