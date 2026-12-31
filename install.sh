#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")"
export PYTHONDONTWRITEBYTECODE=1
preview=false
for arg in "$@"; do
  if [[ "$arg" == "--preview" ]]; then
    preview=true
  fi
done
if [[ "$preview" == false ]]; then
  log_dir="$HOME/.local/state/eos/logs"
  mkdir -p "$log_dir"
  log="$log_dir/install-$(date +%Y%m%d-%H%M%S).log"
  echo "EOS installation log: $log"
  exec > >(tee -a "$log") 2>&1
fi
if [[ "$preview" == true ]]; then
  exec python3 tools/install-desktop.py "$@"
fi
exec python3 tools/install-desktop.py --apply "$@"
