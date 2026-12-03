#!/bin/sh
# Linux: run this file to open the Wi-Fi dashboard in your browser:   sh start-dashboard.sh
# Press Ctrl+C in this window to stop the dashboard.
cd "$(dirname "$0")" || exit 1
if ! python3 -c "import sys" >/dev/null 2>&1; then
  echo "Wifi ProMax needs Python 3. Install it with your package manager, for example:  sudo apt install python3"
  exit 1
fi
exec python3 dashboard/server.py --open
