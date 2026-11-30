#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ "${1:-}" == "--help" ]]; then
  cat <<'HELP'
Usage: scripts/prepare-security.sh

Membuat image S2 (tanpa signature), S3 (signed dengan key penyerang), dan S4
(signature image sah disalin ke image yang dimodifikasi) untuk K1 dan K2.
Digest disimpan di results/security-images.env. K0 memakai S2_K1.
Butuh imgsign, podman atau docker, serta akses push ke IMAGE_REPOSITORY.
HELP
  exit 0
fi
[[ $# == 0 ]] || { printf 'Argumen tidak dikenal: %s\n' "$*" >&2; exit 2; }
# shellcheck source=common.sh
source "$SCRIPT_DIR/common.sh"

need imgsign
need jq
need_config LEGIT_K1 LEGIT_K2 IMAGE_REPOSITORY
validate_digest_ref "$LEGIT_K1"
validate_digest_ref "$LEGIT_K2"
[[ "$LEGIT_K1" == "${IMAGE_REPOSITORY}"@sha256:* ]] ||
  die "LEGIT_K1 harus berada di IMAGE_REPOSITORY agar signature dapat disalin"
[[ "$LEGIT_K2" == "${IMAGE_REPOSITORY}"@sha256:* ]] ||
  die "LEGIT_K2 harus berada di IMAGE_REPOSITORY agar signature dapat disalin"

container_tool="${CONTAINER_TOOL:-auto}"
if [[ "$container_tool" == auto ]]; then
  if command -v podman >/dev/null 2>&1; then
    container_tool=podman
  elif command -v docker >/dev/null 2>&1; then
    container_tool=docker
  else
    die "Butuh podman atau docker untuk membuat image uji"
  fi
fi
[[ "$container_tool" == podman || "$container_tool" == docker ]] ||
  die "CONTAINER_TOOL harus podman, docker, atau auto"
need "$container_tool"

if [[ -n "$REGISTRY_USER" || -n "$REGISTRY_TOKEN" ]]; then
  need_config REGISTRY_USER REGISTRY_TOKEN
  registry_host="${IMAGE_REPOSITORY%%/*}"
  if [[ "$container_tool" == podman ]]; then
    printf '%s' "$REGISTRY_TOKEN" |
      podman login "$registry_host" --username "$REGISTRY_USER" --password-stdin >/dev/null
  else
    printf '%s' "$REGISTRY_TOKEN" |
      docker login "$registry_host" --username "$REGISTRY_USER" --password-stdin >/dev/null
  fi
fi

refs_file="$RESULTS_DIR/security-images.env"
touch "$refs_file"
# shellcheck source=/dev/null
source "$refs_file"
tmp_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_dir"' EXIT

store_ref() {
  local key="$1" ref="$2"
  validate_digest_ref "$ref"
  printf '%s=%q\n' "$key" "$ref" >> "$refs_file"
  printf -v "$key" '%s' "$ref"
  export "$key"
}

resolve_digest() {
  local tag="$1" pub="$2" algorithm="$3" report="$4" error_file="$5"
  local rc repository digest
  set +e
  imgsign verify-detail --alg "$algorithm" --pub "$pub" "$tag" >"$report" 2>"$error_file"
  rc=$?
  set -e
  if ! jq -e '(.repository | type == "string" and length > 0) and
    (.digest | type == "string" and test("^sha256:[0-9a-f]{64}$"))' "$report" >/dev/null 2>&1; then
    cat "$error_file" >&2
    die "Tidak dapat resolve digest untuk $tag (imgsign exit $rc)"
  fi
  repository="$(jq -r '.repository' "$report")"
  digest="$(jq -r '.digest' "$report")"
  printf '%s@%s' "$repository" "$digest"
}

build_variant() {
  local condition="$1" scenario="$2" base="$3" tag="$4" context="$tmp_dir/context-$condition-$scenario"
  mkdir -p "$context"
  printf 'FROM %s\nLABEL attack=%s\n' "$base" "${scenario,,}" > "$context/Containerfile"
  if [[ "$container_tool" == podman ]]; then
    podman build --format docker --tag "$tag" --file "$context/Containerfile" "$context"
    podman push "$tag" "docker://$tag"
  else
    docker build --tag "$tag" --file "$context/Containerfile" "$context"
    docker push "$tag"
  fi
}

create_variant() {
  local condition="$1" scenario="$2" base="$3" algorithm="$4" public_key="$5"
  local key="${scenario}_${condition}" existing tag report error_file ref
  existing="${!key:-}"
  if [[ -n "$existing" ]]; then
    validate_digest_ref "$existing"
    printf '%s sudah ada, dilewati: %s\n' "$key" "$existing"
    return
  fi

  tag="${IMAGE_REPOSITORY}:${SECURITY_TAG_PREFIX}-${condition,,}-${scenario,,}"
  build_variant "$condition" "$scenario" "$base" "$tag"
  case "$scenario" in
    S2) ;;
    S3)
      imgsign keygen --alg "$algorithm" --out-dir "$tmp_dir/attacker-$condition"
      imgsign sign --alg "$algorithm" --key "$tmp_dir/attacker-$condition/priv.pem" "$tag"
      ;;
    S4)
      imgsign copy-signature --from "$base" --to "$tag"
      ;;
    *) die "Skenario tidak dikenal: $scenario" ;;
  esac
  report="$tmp_dir/${key}.json"
  error_file="$tmp_dir/${key}.err"
  ref="$(resolve_digest "$tag" "$public_key" "$algorithm" "$report" "$error_file")"
  store_ref "$key" "$ref"
  printf '%s=%s\n' "$key" "$ref"
}

create_variant K1 S2 "$LEGIT_K1" ecdsa "$K1_PUBLIC_KEY"
create_variant K1 S3 "$LEGIT_K1" ecdsa "$K1_PUBLIC_KEY"
create_variant K1 S4 "$LEGIT_K1" ecdsa "$K1_PUBLIC_KEY"
create_variant K2 S2 "$LEGIT_K2" mldsa65 "$K2_PUBLIC_KEY"
create_variant K2 S3 "$LEGIT_K2" mldsa65 "$K2_PUBLIC_KEY"
create_variant K2 S4 "$LEGIT_K2" mldsa65 "$K2_PUBLIC_KEY"

if [[ -z "${S2_K0:-}" ]]; then
  store_ref S2_K0 "$S2_K1"
fi
printf 'Digest image keamanan tersimpan di %s\n' "$refs_file"
