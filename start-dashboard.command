#!/bin/bash
# Double-click this file on a Mac to open the Wi-Fi dashboard in your browser.
# Close this window (or press Ctrl+C in it) to stop the dashboard.
cd "$(dirname "$0")" || exit 1
# A new Mac has a python3 that only offers to install the real one, so check that it runs.
if ! python3 -c "import sys" >/dev/null 2>&1; then
  echo "Wifi ProMax needs Python 3, which comes free from Apple."
  echo "If a window asks to install the command line tools, press Install and wait until it finishes."
  echo "Then open this file again."
  xcode-select --install >/dev/null 2>&1
  read -r -p "Press Return to close."
  exit 1
fi
python3 dashboard/server.py --open || read -r -p "Press Return to close."
