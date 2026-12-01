#!/bin/bash
#
# WebDuck Development Install Script
#
# Reinstalls WebDuck in editable mode into the existing .venv.
# Useful after changing pyproject.toml metadata (e.g. version) or when the
# editable install/link needs to be refreshed.
#
# Usage:
#   ./bin/install-dev.sh
#
# Run from anywhere; the script changes to the project root.
#

set -e

# Project root directory (parent of bin/)
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"

cd "$PROJECT_ROOT"

echo "=== WebDuck Dev Install ==="
echo "Project directory: $PROJECT_ROOT"

if [ ! -d ".venv" ]; then
    echo "ERROR: .venv not found. Run ./bin/setup.sh first."
    exit 1
fi

# Install project in editable mode
echo "Installing WebDuck in editable mode..."
.venv/bin/pip install -e .

echo
echo "=== Dev install complete ==="
