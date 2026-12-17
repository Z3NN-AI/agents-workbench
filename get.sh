#!/bin/bash
# Installs or updates Agents Workbench with one line:
#   curl -fsSL https://raw.githubusercontent.com/Z3NN-AI/agents-workbench/main/get.sh | bash
# Everything goes in ~/.agents-workbench (the program, its own Python and uv) plus the app in Applications.
# It needs nothing installed before, and no administrator password.
set -euo pipefail

main() {   # a function, so that a download cut halfway runs nothing
  local repo="https://github.com/Z3NN-AI/agents-workbench" dir="$HOME/.agents-workbench" url tag
  [ "$(uname)" = "Darwin" ] || { echo "Agents Workbench only runs on macOS."; exit 1; }

  url="${AW_TARBALL:-}"   # only for testing: another copy of the program
  if [ -z "$url" ]; then
    tag="$(curl -fsSLI -o /dev/null -w '%{url_effective}' "$repo/releases/latest")"
    url="$repo/archive/refs/tags/${tag##*/}.tar.gz"
  fi
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  echo "→ Downloading Agents Workbench…"
  curl -fsSL "$url" -o "$tmp/app.tar.gz"
  mkdir "$tmp/app"
  tar -xzf "$tmp/app.tar.gz" -C "$tmp/app" --strip-components 1
  [ -f "$tmp/app/install.sh" ] || { echo "The download is not complete. Try again."; exit 1; }

  mkdir -p "$dir"
  # an update replaces the program and keeps what was downloaded for it
  find "$dir" -mindepth 1 -maxdepth 1 ! -name .venv ! -name .uv -exec rm -rf {} +
  cp -R "$tmp/app/." "$dir/"

  if ! command -v uv >/dev/null 2>&1; then   # it brings the right Python; kept inside the folder
    export UV_PYTHON_INSTALL_DIR="$dir/.uv/python" UV_CACHE_DIR="$tmp/cache" PATH="$dir/.uv:$PATH"
    if [ ! -x "$dir/.uv/uv" ]; then
      echo "→ Downloading uv (it installs Python)…"
      curl -fsSL https://astral.sh/uv/install.sh | UV_UNMANAGED_INSTALL="$dir/.uv" sh >/dev/null 2>&1
    fi
  fi
  echo "→ The first time about 1 GB is installed: it can take a few minutes."
  "$dir/install.sh" </dev/null
}

main
