# -*- coding: utf-8 -*-
# CMS10(苹果CMS v10) 通用采集站 py spider — 影视仓/pyramid 引擎契约
# 架构依据: 影视仓 6.1.7 py 版逆向 (archive/yingshicang617)
# 部署: 本文件放任意直链 URL(jsDelivr/ghproxy raw 均可), 影视仓接口地址填该 URL,
#       扩展填 CMS10 api 根(留空 = 默认非凡资源 ffzy)
import json
import re
from urllib.parse import quote
from base.spider import Spider as BaseSpider

UA = {"User-Agent": "okhttp/3.15"}

class Spider(BaseSpider):
    def getName(self):
        return "CMS10通用"

    def init(self, extend=''):
        self.api = (extend or "https://api.ffzyapi.com").rstrip("/")

    def homeVideoContent(self):
        d = self._api("ac=detail&pg=1")
        return json.dumps({"list": self._fmt(d.get("list", []))[:6]}, ensure_ascii=False)

    def isVideoFormat(self, url):
        u = url.lower()
        return any(u.endswith(e) for e in (".m3u8", ".mp4", ".flv", ".mkv", ".ts"))

    def manualVideoCheck(self):
        return False

    def getDependence(self):
        return []

    def _classes(self, d):
        # CMS10 特性: 一级分类(pid=0)查片返回空, 只保留叶子分类给壳做栏目
        return [{"type_id": str(c.get("type_id")), "type_name": c.get("type_name", "")}
                for c in d.get("class", []) if int(c.get("type_pid") or 0) != 0]

    def _api(self, qs):
        return self.fetch(self.api + "/api.php/provide/vod/?" + qs, headers=UA, timeout=10).json()

    @staticmethod
    def _fmt(vods):
        return [{
            "vod_id": str(v.get("vod_id", "")),
            "vod_name": v.get("vod_name", ""),
            "vod_pic": v.get("vod_pic", ""),
            "vod_remarks": v.get("vod_remarks", ""),
        } for v in vods]

    def homeContent(self, filter):
        d = self._api("ac=list")
        classes = self._classes(d)
        latest = self._fmt(self._api("ac=detail&pg=1").get("list", []))
        return json.dumps({"class": classes, "list": latest}, ensure_ascii=False)

    def categoryContent(self, tid, pg, filter, extend):
        d = self._api("ac=detail&t=%s&pg=%s" % (tid, pg))
        return json.dumps({
            "list": self._fmt(d.get("list", [])),
            "page": int(d.get("page") or pg),
            "pagecount": int(d.get("pagecount") or 1),
            "limit": int(d.get("limit") or 20),
            "total": int(d.get("total") or 0),
        }, ensure_ascii=False)

    def detailContent(self, ids):
        d = self._api("ac=detail&ids=" + str(ids[0]))
        v = (d.get("list") or [{}])[0]
        content = v.get("vod_content", "") or v.get("vod_blurb", "")
        content = self.cleanText(re.sub(r"<[^>]+>", "", content)).strip()
        vod = {
            "vod_id": str(v.get("vod_id", "")),
            "vod_name": v.get("vod_name", ""),
            "vod_pic": v.get("vod_pic", ""),
            "type_name": v.get("type_name", ""),
            "vod_year": v.get("vod_year", ""),
            "vod_area": v.get("vod_area", ""),
            "vod_actor": v.get("vod_actor", ""),
            "vod_director": v.get("vod_director", ""),
            "vod_content": content,
            "vod_play_from": v.get("vod_play_from", ""),
            "vod_play_url": v.get("vod_play_url", ""),
        }
        return json.dumps({"list": [vod]}, ensure_ascii=False)

    def searchContent(self, key, quick):
        d = self._api("ac=detail&wd=" + quote(key))
        return json.dumps({"list": self._fmt(d.get("list", []))}, ensure_ascii=False)

    def searchContentPage(self, key, quick, pg):
        d = self._api("ac=detail&wd=%s&pg=%s" % (quote(key), pg))
        return json.dumps({"list": self._fmt(d.get("list", []))}, ensure_ascii=False)

    def playerContent(self, flag, id, vipFlags):
        return json.dumps({"parse": 0, "playUrl": "", "url": id, "header": UA}, ensure_ascii=False)

    def localProxy(self, param):
        return [200, "text/plain", ""]