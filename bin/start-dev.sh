#!/bin/bash
#
# WebDuck Development Start Script
#
# Starts WebDuck using the local virtual environment binary to avoid
# accidentally using a global/PyPI installation.
#
# Uses webduck-dev.yaml when present; falls back to webduck.yaml otherwise.
#
# Usage:
#   ./bin/start-dev.sh
#
# Run from anywhere; the script changes to the project root.
#

set -e

# Project root directory (parent of bin/)
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"

cd "$PROJECT_ROOT"

if [ ! -x ".venv/bin/webduck" ]; then
    echo "ERROR: .venv/bin/webduck not found. Run ./bin/setup.sh or ./bin/install-dev.sh first."
    exit 1
fi

CONFIG="webduck-dev.yaml"
if [ ! -f "$CONFIG" ]; then
    echo "INFO: $CONFIG not found, falling back to webduck.yaml."
    CONFIG="webduck.yaml"
fi

echo "Starting WebDuck with config: $CONFIG"
exec .venv/bin/webduck start --config "$CONFIG" "$@"