#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO_DIR"
exec python3 -m pytest tests/unit/test_install.py -k "build_images_applies_cache_flags"
