#!/usr/bin/env sh
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 SolidStateNetwork
# SHA-256-verified Blood toolchain bootstrap and native binary builder.
set -eu

REPO_ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd)"
PIN_FILE="${REPO_ROOT}/.blood-version"
TOOLCHAIN_ONLY=0

for arg in "$@"; do
  case "$arg" in
    --toolchain-only) TOOLCHAIN_ONLY=1 ;;
    -h|--help)
      echo "Usage: scripts/bootstrap-blood.sh [--toolchain-only]"
      exit 0
      ;;
    *)
      echo "ERROR: unknown flag: ${arg}" >&2
      exit 1
      ;;
  esac
done

if [ ! -f "$PIN_FILE" ]; then
  echo "ERROR: missing ${PIN_FILE}" >&2
  exit 1
fi

read_pin() {
  key="$1"
  awk -F= -v k="$key" '$1 == k { print $2; exit }' "$PIN_FILE" | tr -d '\r'
}

BLOOD_VERSION="$(read_pin BLOOD_VERSION)"
if [ -z "$BLOOD_VERSION" ]; then
  echo "ERROR: BLOOD_VERSION missing in .blood-version" >&2
  exit 1
fi

if ! command -v clang >/dev/null 2>&1; then
  echo "ERROR: clang (>= 16) is required to build Blood projects." >&2
  exit 1
fi

platform="$(uname -sm)"
case "$platform" in
  "Linux x86_64")
    host="linux-x86_64"
    expected_sha="$(read_pin SHA256_LINUX_X86_64)"
    ;;
  "Linux aarch64")
    host="linux-arm64"
    expected_sha="$(read_pin SHA256_LINUX_ARM64)"
    ;;
  "Darwin arm64")
    host="macos-arm64"
    expected_sha="$(read_pin SHA256_MACOS_ARM64)"
    ;;
  *)
    echo "ERROR: unsupported platform for prebuilt Blood ${BLOOD_VERSION}: ${platform}" >&2
    exit 1
    ;;
esac

if [ -z "$expected_sha" ]; then
  echo "ERROR: missing SHA-256 pin for ${host} in .blood-version" >&2
  exit 1
fi

install_root="${BLOOD_INSTALL_ROOT:-${HOME}/.local/blood/${BLOOD_VERSION}}"
blood_bin="${install_root}/blood"

if [ ! -x "$blood_bin" ] || [ ! -s "${install_root}/std-store/sysroot.k2" ]; then
  echo "[bootstrap-blood] Installing Blood v${BLOOD_VERSION} (${host}) into ${install_root}..."
  mkdir -p "$(dirname -- "$install_root")"
  tmp="$(mktemp -d "$(dirname -- "$install_root")/.blood-tmp.XXXXXX")"
  cleanup() {
    rc=$?
    if [ -n "${tmp:-}" ] && [ -d "$tmp" ] && [ ! -L "$tmp" ]; then
      if [ -d "${tmp}/install/std-store" ] && [ ! -L "${tmp}/install/std-store" ]; then
        find -P "${tmp}/install/std-store" -type d -exec chmod u+w {} + 2>/dev/null || true
      fi
      rm -rf "$tmp" || true
    fi
    return "$rc"
  }
  trap cleanup EXIT

  archive="blood-${BLOOD_VERSION}-${host}.tar.gz"
  url="https://github.com/anomalyco/blood/releases/download/v${BLOOD_VERSION}/${archive}"
  curl -fsSL "$url" -o "${tmp}/${archive}"

  if command -v sha256sum >/dev/null 2>&1; then
    printf '%s  %s\n' "$expected_sha" "${tmp}/${archive}" | sha256sum -c -
  elif command -v shasum >/dev/null 2>&1; then
    printf '%s  %s\n' "$expected_sha" "${tmp}/${archive}" | shasum -a 256 -c -
  else
    echo "ERROR: sha256sum or shasum is required for integrity verification." >&2
    exit 1
  fi

  mkdir -m 0755 "${tmp}/install"
  tar -xzf "${tmp}/${archive}" -C "${tmp}/install"
  if [ ! -x "${tmp}/install/blood" ] || [ ! -s "${tmp}/install/std-store/sysroot.k2" ]; then
    echo "ERROR: extracted archive missing blood binary or std-store/sysroot.k2" >&2
    exit 1
  fi
  rm -rf "$install_root"
  mv "${tmp}/install" "$install_root"
  trap - EXIT
  rm -rf "$tmp"
fi

export PATH="${install_root}:${PATH}"
export BLOOD_CPU="${BLOOD_CPU:-generic}"

echo "[bootstrap-blood] Using $(blood --version) (BLOOD_CPU=${BLOOD_CPU})"

if [ "$TOOLCHAIN_ONLY" -eq 1 ]; then
  exit 0
fi

if [ ! -f "${REPO_ROOT}/workspace.blood" ]; then
  echo "[bootstrap-blood] workspace.blood not found yet; skipping binary build."
  exit 0
fi

bin_dir="${REPO_ROOT}/.blood-bin"
mkdir -p "$bin_dir"
cd -- "$REPO_ROOT"

if [ -f "${REPO_ROOT}/package.lock" ]; then
  echo "[bootstrap-blood] Fetching locked Blood dependencies..."
  blood pkg fetch --frozen
fi

build_target() {
  entry="$1"
  out="$2"
  echo "[bootstrap-blood] Building ${entry} -> .blood-bin/${out}"
  blood build "$entry" -o "${bin_dir}/${out}"
}

build_target "ssn_director.main" "ssn-director"
build_target "ssn_blueprint.main" "ssn-blueprint"
build_target "ssn_hooks.main" "ssn-hooks"
build_target "ssn_memory_mcp.main" "ssn-memory-mcp"
build_target "ssn_canvas.main" "ssn-canvas"

echo "[bootstrap-blood] All 5 native binaries ready in .blood-bin/"
