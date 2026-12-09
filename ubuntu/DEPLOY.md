# EPG daily update - Ubuntu deployment

The fork repo (linmo1020/chaoshan-tv-sources) holds:
  tools/epg_update.py   - stdlib-only generator (epg.pw XMLTV -> epg_all.json)
  ubuntu/epg_daily.sh   - cron entry: pull, rebuild, commit+push if changed

The TV app (v17+) fetches epg_all.json from this repo via 4 CDN mirrors,
so once this cron runs daily, the box stays fresh forever.

## One-time setup

    # 1. clone
    sudo mkdir -p /opt && cd /opt
    sudo git clone https://github.com/linmo1020/chaoshan-tv-sources.git
    sudo chown -R $USER /opt/chaoshan-tv-sources
    cd /opt/chaoshan-tv-sources

    # 2. credentials: mint a classic PAT on github.com as linmo1020
    #    (repo scope only - no workflow scope needed, this repo has no EPG workflow)
    #    then store it once:
    git config credential.helper store
    git pull   # enter linmo1020 + PAT when asked; it is saved for future pushes

    # 3. python3 (usually preinstalled); nothing else needed - generator is stdlib-only
    python3 --version

    # 4. first manual run to verify
    bash ubuntu/epg_daily.sh
    # expect: "pushed" at the end, and a new commit on the repo

    # 5. install cron (00:40 UTC = 08:40 Beijing, after epg.pw rebuilds ~00:07 UTC)
    ( crontab -l 2>/dev/null; echo "40 0 * * * /opt/chaoshan-tv-sources/ubuntu/epg_daily.sh >> /opt/chaoshan-tv-sources/ubuntu/cron.log 2>&1" ) | crontab -
    crontab -l

## Verify / troubleshoot

    tail -50 ubuntu/cron.log
    git log --oneline -5
    curl -s https://gcore.jsdelivr.net/gh/linmo1020/chaoshan-tv-sources@master/epg_all.json | head -c 120
    # the "generated" field should be today
