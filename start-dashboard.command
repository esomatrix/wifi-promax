#!/bin/bash
# Double-click this file on a Mac to open the Wi-Fi dashboard in your browser.
# Close this window (or press Ctrl+C in it) to stop the dashboard.
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is needed. Install Apple's command line tools with:  xcode-select --install"
  read -r -p "Press Return to close."
  exit 1
fi
exec python3 dashboard/server.py --open
