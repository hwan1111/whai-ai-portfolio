#!/usr/bin/env bash
# Compatibility entry point. Configure release variables documented in docs/DEPLOYMENT.md.
set -euo pipefail
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
exec bash "$script_dir/deploy_release.sh"
