#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ "${1:-}" == "--help" ]]; then
  cat <<'HELP'
Usage: scripts/run-security.sh

Menjalankan S1-S4 sebanyak SECURITY_RUNS untuk K0/K1/K2 dengan kubectl
server-side dry-run. Hasil resumable ditulis ke results/security.csv.
HELP
  exit 0
fi
[[ $# == 0 ]] || { printf 'Argumen tidak dikenal: %s\n' "$*" >&2; exit 2; }
# shellcheck source=common.sh
source "$SCRIPT_DIR/common.sh"

need kubectl
need jq
need_config LEGIT_K0 LEGIT_K1 LEGIT_K2
[[ "$SECURITY_RUNS" =~ ^[1-9][0-9]*$ ]] || die "SECURITY_RUNS harus integer positif"
for ref in "$LEGIT_K0" "$LEGIT_K1" "$LEGIT_K2"; do validate_digest_ref "$ref"; done

security_images="$RESULTS_DIR/security-images.env"
[[ -f "$security_images" ]] || die "Jalankan scripts/prepare-security.sh terlebih dahulu"
# shellcheck source=/dev/null
source "$security_images"
for name in S2_K0 S2_K1 S2_K2 S3_K1 S3_K2 S4_K1 S4_K2; do
  [[ -n "${!name:-}" ]] || die "$name tidak ditemukan di $security_images"
  validate_digest_ref "${!name}"
done

output="$RESULTS_DIR/security.csv"
csv_init "$output" 'timestamp,condition,scenario,run,image_ref,result,reason,kubectl_ms'

scenario_image() {
  local condition="$1" scenario="$2"
  if [[ "$scenario" == S1 ]]; then
    condition_image "$condition"
  elif [[ "$condition" == K0 ]]; then
    printf '%s' "$S2_K0"
  else
    local var="${scenario}_${condition}"
    printf '%s' "${!var}"
  fi
}

for condition in K0 K1 K2; do
  namespace="$(condition_namespace "$condition")"
  for scenario in S1 S2 S3 S4; do
    image="$(scenario_image "$condition" "$scenario")"
    for ((run = 1; run <= SECURITY_RUNS; run++)); do
      pattern="\"$condition\",\"$scenario\",\"$run\","
      if csv_has "$output" "$pattern"; then
        continue
      fi
      pod_name="imgsign-sec-${condition,,}-${scenario,,}-${run}"
      timestamp="$(now_ms)"
      create_pod_dry_run "$namespace" "$pod_name" "$image"
      csv_append "$output" "$timestamp" "$condition" "$scenario" "$run" \
        "$image" "$KUBECTL_DECISION" "$KUBECTL_REASON" "$KUBECTL_MS"
      printf '%s %s run %s: %s (%s ms)\n' \
        "$condition" "$scenario" "$run" "$KUBECTL_DECISION" "$KUBECTL_MS"
    done
  done
done

printf '\nRingkasan false negative / false positive:\n'
for condition in K0 K1 K2; do
  awk -F, -v condition="\"$condition\"" '
    NR > 1 && $2 == condition {
      if ($3 != "\"S1\"" && $6 == "\"allowed\"") fn++
      if ($3 == "\"S1\"" && $6 == "\"denied\"") fp++
      total++
    }
    END { printf "%s: false_negative=%d false_positive=%d (n=%d)\n", condition, fn, fp, total }
  ' "$output"
done
