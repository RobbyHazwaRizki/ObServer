#!/usr/bin/env bash
set -euo pipefail

OUT_DIR="/var/lib/observer-helper"
OUT_FILE="${OUT_DIR}/smart.json"
TMP_FILE="${OUT_DIR}/smart.json.tmp"

mkdir -p "${OUT_DIR}"

if ! command -v smartctl >/dev/null 2>&1; then
  printf '{"devices":[]}\n' > "${TMP_FILE}"
  mv "${TMP_FILE}" "${OUT_FILE}"
  exit 0
fi

# Collect SMART JSON for each scanned block device
devices_json="["
first=1
while IFS= read -r dev; do
  [ -z "${dev}" ] && continue
  if raw=$(smartctl -H -A -j "${dev}" 2>/dev/null || true); then
    if [ -n "${raw}" ]; then
      if [ "${first}" -eq 0 ]; then
        devices_json="${devices_json},"
      fi
      devices_json="${devices_json}{\"device\":\"${dev}\",\"data\":${raw}}"
      first=0
    fi
  fi
done < <(smartctl --scan-open | awk '{print $1}')
devices_json="${devices_json}]"

printf '{"devices":%s}\n' "${devices_json}" > "${TMP_FILE}"
chmod 0644 "${TMP_FILE}"
mv "${TMP_FILE}" "${OUT_FILE}"
