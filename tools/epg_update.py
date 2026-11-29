# -*- coding: utf-8 -*-
"""epg_update.py — 每天/手动重建 epg_all.json（潮视 App 的 EPG 字典）。

数据源是 epg.pw 的全国 XMLTV 汇总（一个 ≈350KB 的 gz 顶几百次 diyp API
调用）。频道名单**不来自播放列表**：盒子上的直播列（01#潮汕.txt 等）
是 App 多年合并出来的超集（318 个），builtin_iptv.txt 只有 56 个 ——
因此名单从上一版 epg_all.json 的 key 集滚动继承；首次运行（仓库里
还没有 epg_all.json 时）才退回播放列表名单。

epg.pw 的时间戳标着 '+0000' 但内容其实是北京时间（锚点：新闻联播在
原始 19:00 / 朝闻天下 06:00）——脚本用锚点自动判偏移，不信标签。

只依赖标准库。用法：
    python3 tools/epg_update.py [--out epg_all.json] \
                                [--playlist builtin_iptv.txt] \
                                [--xmltv epg_CN.xml.gz]
"""
import argparse
import gzip
import json
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path

XMLTV_URL = "https://epg.pw/xmltv/epg_CN.xml.gz"

SPECIAL = {
    "CGTN纪录": "CGTN Documentary",
    "CGTN阿语": "CGTN Arabic",
    "CGTN西语": "CGTN Spanish",
}


def norm(s):
    n = s.lower().replace("(", " ").replace(")", " ")
    n = re.sub(r"\s+", "", n)
    return n.replace("-", "").replace("_", "")


def variants(name):
    out = [name]
    if name in SPECIAL:
        out.append(SPECIAL[name])
    stripped = re.sub(r"\s*\(.*\)\s*$", "", name).strip()
    if stripped and stripped not in out:
        out.append(stripped)
    m = re.match(r"^CCTV-?(\d+\+?)", name, re.IGNORECASE)
    if m:
        cctv = "CCTV" + m.group(1)
        if cctv not in out:
            out.append(cctv)
    return out


def parse_ts(s, shift_hours):
    dt = datetime.strptime(s[:14], "%Y%m%d%H%M%S")
    return dt + timedelta(hours=shift_hours)


def load_names_from_playlist(path):
    names, seen = [], set()
    for line in Path(path).read_text("utf-8", "replace").splitlines():
        line = line.strip()
        if not line or "#genre#" in line or "," not in line:
            continue
        n = line.split(",", 1)[0].strip()
        if n and n not in seen:
            seen.add(n)
            names.append(n)
    return names


def download_xmltv(gz):
    """拉 XMLTV；epg.pw 每天 ~UTC 00:07 重生成，偶尔滞后 —— 覆盖不到
    今天就隔几分钟重试，共 3 次。返回 True 当文件可用。"""
    for attempt in range(3):
        try:
            print(f"downloading {XMLTV_URL} (attempt {attempt + 1}/3)", flush=True)
            urllib.request.urlretrieve(XMLTV_URL, gz)
            if xmltv_covers_today(gz):
                return True
            print("dump 还没覆盖到今天（重生成滞后），5 分钟后重试", flush=True)
        except Exception as e:
            print(f"download failed: {e}", flush=True)
        if attempt < 2:
            time.sleep(300)
    return xmltv_covers_today(gz) if Path(gz).exists() else False


def xmltv_covers_today(gz):
    today = date.today().isoformat()
    with gzip.open(gz, "rb") as f:
        for ev, el in ET.iterparse(f, events=("end",)):
            if el.tag == "programme":
                return el.get("start", "")[:8] >= today.replace("-", "")
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="epg_all.json")
    ap.add_argument("--playlist", default="builtin_iptv.txt")
    ap.add_argument("--xmltv", default="epg_CN.xml.gz")
    args = ap.parse_args()

    gz, out_path = args.xmltv, args.out
    if not Path(gz).exists() or Path(gz).stat().st_mtime < time.time() - 6 * 3600:
        if not download_xmltv(gz):
            print("ERROR: 无法获得覆盖今天的 XMLTV，放弃（保留旧版 epg_all.json）")
            sys.exit(1)
    else:
        print(f"reusing {gz}")

    # 1) 解析 XMLTV：频道名 -> id 索引；节目先按原始时间存
    norm2ids = {}
    raw_progs = {}
    with gzip.open(gz, "rb") as f:
        for ev, el in ET.iterparse(f, events=("end",)):
            if el.tag == "channel":
                cid = el.get("id")
                for d in el.findall("display-name"):
                    if d.text:
                        norm2ids.setdefault(norm(d.text), []).append(cid)
                el.clear()
            elif el.tag == "programme":
                cid = el.get("channel")
                try:
                    st, sp = parse_ts(el.get("start"), 0), parse_ts(el.get("stop"), 0)
                except Exception:
                    el.clear()
                    continue
                raw_progs.setdefault(cid, []).append((st, sp, el.findtext("title") or ""))
                el.clear()

    # 时区锚点：epg.pw 标 '+0000' 但内容是北京时间（新闻联播原始 19:00；
    # 真是 UTC 的话会在 11:00）——用锚点判定，不信任标签
    anchor_hours = set()
    for cid in norm2ids.get("cctv1综合", []):
        anchor_hours |= {st.hour for st, sp, t in raw_progs.get(cid, []) if t == "新闻联播"}
    if 19 in anchor_hours:
        shift_hours = 0
    elif 11 in anchor_hours:
        shift_hours = 8
    else:
        shift_hours = 0
        print(f"WARNING: 无 19:00/11:00 新闻联播锚点（hours={sorted(anchor_hours)}），按北京时间处理")

    progs = {}
    date_hist = {}
    for cid, lst in raw_progs.items():
        per = progs.setdefault(cid, {})
        for st, sp, t in lst:
            st, sp = st + timedelta(hours=shift_hours), sp + timedelta(hours=shift_hours)
            d = st.strftime("%Y-%m-%d")
            per.setdefault(d, []).append(
                {"start": st.strftime("%H:%M"), "end": sp.strftime("%H:%M"), "title": t}
            )
            date_hist[d] = date_hist.get(d, 0) + 1
        for d in per:
            per[d].sort(key=lambda e: e["start"])

    def find_id(n):
        for v in variants(n):
            nv = norm(v)
            for cid in norm2ids.get(nv, []):
                if cid in progs:
                    return cid
            # 仅 CCTV 家族允许后缀匹配（"CCTV-1" 对 "CCTV-1 综合"）；
            # 下一个字符不能是数字或 '+'，否则 cctv1 会吃掉 cctv10 / cctv5+
            if nv.startswith("cctv"):
                for cn, cids in norm2ids.items():
                    if cn.startswith(nv) and len(cn) > len(nv) and cn[len(nv)] not in "0123456789+":
                        for cid in cids:
                            if cid in progs:
                                return cid
        return None

    days = sorted(date_hist)
    print(f"xmltv coverage: {days[0]} .. {days[-1]} ({len(days)} days, {sum(date_hist.values())} programmes)")

    # 2) 名单：优先继承上一版的 key 集（盒子直播列是超集，playlist 只是子集）
    prev_channels = {}
    if Path(out_path).exists():
        try:
            prev_channels = json.loads(Path(out_path).read_text("utf-8")).get("channels", {})
            print(f"names: {len(prev_channels)} from previous {out_path}")
        except Exception as e:
            print(f"previous file unreadable, falling back to playlist: {e}")
    names = list(prev_channels) or load_names_from_playlist(args.playlist)
    print(f"{len(names)} channel names")

    channels = {}
    unmatched = []
    for n in names:
        cid = find_id(n)
        if cid:
            channels[n] = progs[cid]
        else:
            unmatched.append(n)

    # 3) 近期过去日从上一版续过来：XMLTV 只从今天开始，App 却会查 today-6..today
    keep_from = (date.today() - timedelta(days=6)).isoformat()
    today = date.today().isoformat()
    carried = 0
    for name, day_map in prev_channels.items():
        tgt = channels.setdefault(name, {})
        for d, entries in day_map.items():
            if keep_from <= d < today and d not in tgt:
                tgt[d] = entries
                carried += 1
    print(f"carried {carried} past-day entries from previous file")

    doc = {"generated": today, "channels": channels}
    Path(out_path).write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), "utf-8")
    size = Path(out_path).stat().st_size
    print(f"wrote {out_path}: {len(channels)}/{len(names)} channels, {size} bytes")
    if unmatched:
        print(f"unmatched ({len(unmatched)}): {', '.join(unmatched[:40])}{' ...' if len(unmatched) > 40 else ''}")


if __name__ == "__main__":
    main()
