#!/usr/bin/env bash
# Start the FTC Control Hub Sync helper. Leave this window open while you work.
#   macOS:  double-click start-helper.command (it runs this)
#   Fedora: bash start-helper.sh   (or ./start-helper.sh)
# Stop it with Ctrl+C or by closing the window.
set -euo pipefail
cd "$(dirname "$0")"

for p in python3 python3.13 python3.12 python3.11 python3.10 \
         /opt/homebrew/bin/python3 /usr/local/bin/python3; do
  if command -v "$p" >/dev/null 2>&1 &&
     "$p" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
    exec "$p" scripts/local_helper.py "$@"
  fi
done
echo "Python 3.10 or newer wasn't found. Run the setup first: bash setup.sh"
exit 1
