#!/bin/sh
# Gets Wifi ProMax from GitHub and opens it, on macOS and Linux:
#   curl -fsSL https://esomatrix.github.io/wifi-promax/start.sh | sh
# It puts everything in one folder named "Wifi ProMax" in your home folder and asks for no password.
# To remove Wifi ProMax, delete that folder. Run the same line again to update.

main() {
  folder="${WIFITUNER_DASH_HOME:-$HOME/Wifi ProMax}"
  case "$(uname -s)" in Darwin) system=mac ;; *) system=linux ;; esac
  package="https://github.com/esomatrix/wifi-promax/releases/latest/download/wifi-promax-$system.zip"

  if ! python3 -c "import sys" >/dev/null 2>&1; then
    if [ "$system" = mac ]; then
      echo "Your Mac needs Apple's free command line tools first."
      echo "Press Install in the window that opens, wait until it finishes, then paste the same line again."
      xcode-select --install >/dev/null 2>&1
    else
      echo "Python 3 is needed. Install it first, for example:  sudo apt install python3"
    fi
    return 1
  fi

  work=$(mktemp -d) || return 1
  trap 'rm -rf "$work"' EXIT
  echo "Getting Wifi ProMax..."
  if ! curl -fsSL --proto '=https' --proto-redir '=https' -o "$work/package.zip" "$package" ||
     ! python3 -I -m zipfile -e "$work/package.zip" "$work" ||
     [ ! -f "$work/Wifi ProMax/dashboard/server.py" ]; then
    echo "The download did not work. Check your internet and paste the same line again."
    return 1
  fi
  mkdir -p "$folder" && cp -R "$work/Wifi ProMax/." "$folder/" || return 1
  chmod +x "$folder"/*.command "$folder"/*.sh 2>/dev/null

  echo "Opening it in your browser. Keep this window open. To stop, close it."
  python3 "$folder/dashboard/server.py" --open
}

main            # everything above is read before anything runs, so a broken download does nothing
