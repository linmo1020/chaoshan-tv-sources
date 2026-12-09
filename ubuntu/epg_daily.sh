#!/usr/bin/env bash
# epg_daily.sh - rebuild epg_all.json and push to the fork repo.
# Cron: 40 0 * * *  (00:40 UTC = 08:40 Beijing, after epg.pw regenerates ~00:07 UTC)
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_DIR"

git pull --ff-only origin master

python3 tools/epg_update.py --out epg_all.json --playlist builtin_iptv.txt

if git diff --quiet -- epg_all.json; then
  echo "$(date -u '+%F %T') EPG unchanged, skip commit"
else
  git config user.name  "epg-bot"
  git config user.email "linmo1020@163.com"
  git add epg_all.json
  git commit -m "chore: EPG dict daily update $(date -u '+%Y-%m-%d')"
  for i in 1 2 3; do
    if git push origin master; then
      echo "$(date -u '+%F %T') pushed"
      exit 0
    fi
    echo "push rejected, retry $i/3"
    git fetch origin master
    git rebase origin/master || git rebase --abort
  done
  echo "::push failed after 3 retries" >&2
  exit 1
fi
