"""Modular enhancements for Daily Signal Brief:
- Traditional -> Simplified Chinese normalization (for HK/TW feeds like BBC中文)
- Smart representative headline selection (avoids clickbait/soft-feature prefixes)
- Incremental translation cache + DeepSeek API (deepseek-chat) with 1-line impact insight
- Post-translation cross-lingual deduplication (merges CN + EN coverage of same event)
- Standalone Chinese PWA App bundle writer (index.html, manifest.json, sw.js, icon.svg,
  7-day JSON archive, dates.json, rss.xml) ready for Cloudflare Pages & GitHub Pages
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import hashlib
import html
import json
import math
import os
import re
import shutil
import struct
import subprocess
import time
import urllib.request
import zlib
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path

# High-frequency journalistic Traditional -> Simplified Chinese map
_TRAD_CHARS = (
    "臺國產體會為發時與點說這後經開關學現對鳳屍謀殺終電車網機資訊進業萬億導報場價漲銀歐亞華黨總統軍戰議院員長問題論證數據術圖書寫讀設計創區聯合約條則實際應該當從來過還將無沒讓給於並稱認顯獲選舉勝負敗責權損傷難災險獄訴訟審廳處廠廣鐵橋飛船艦彈槍擊襲衛邊領島灣峽陸韓賓烏蘭羅敘葉門蘇紐盟貿幣稅債匯脹縮濟復甦衝協簽廢罰賠償購買賣銷額潤虧營費評級預測標準規模範圍層類型種項劃轉優擴減罷遊亂騷動鎮壓釋逃護難簽證檢傾補貼壟斷競爭佔併組違貸儲帳賬戶寶騰訊節跳動積鴻豐眾馳馬輝達爾軟顯雲絡隱洩駭軟訓參閉智慧語視頻圖畫螢幕鍵盤腦設備醫療藥物臨床試驗準癌症腫瘤遺傳細胞神經臟腎減壽齡氣候環電儲鋰氫衛測遠鏡數碼塊鏈錢礦採資源銅鋁鋼煤氣糧農業漁航飲遞樓賃築運師考試錄畢業薪險養醫體奧盃賽軍獎紀錄劇樂戲藝館覽歷史譯媒聞記者編輯專採訪獨發訊週雜誌版權偽詐騙洗賄賂貪調查監執檢團決聽質詢彈內閣貴眾投調執獨憲預餘擺贊織協實專碩諾貝"
)
_SIMP_CHARS = (
    "台国产体会为发时与点说这后经开关学现对凤尸谋杀终电网机资讯进业万亿导报场价涨银欧亚华党总统军战议院员长问题论证数据术图书写读设计创区联合约条则实际应该当从来过还将无没让给于并称认显获选举胜负败责权损伤难灾险狱诉讼审厅处厂广铁桥飞船舰弹枪击袭卫边领岛湾峡陆韩宾乌兰罗叙叶门苏纽盟贸币税债汇胀缩济复苏冲协签废罚赔偿购买卖销额润亏营费评级预测标准规模范围层类型种项划转优扩减罢游乱骚动镇压释逃护难签证检倾补贴垄断竞争占并组违贷储账账户宝腾讯节跳动积鸿丰众驰马辉达尔软显云络隐泄骇软训参闭智慧语视频图画荧幕键盘脑设备医疗药物临床试验准癌症肿瘤遗传细胞神经脏肾减寿龄气候环电储锂氢卫测远镜数码块链钱矿采资源铜铝钢煤气粮农业渔航饮递楼赁筑运师考试录毕业薪险养医体奥杯赛军奖纪录剧乐戏艺馆览历史译媒闻记者编辑专采访独发讯周杂志版权伪诈骗洗贿赂贪调查监执检团决听质询弹内阁贵众投调执独宪预余摆赞织协实专硕诺贝"
)
# Build clean 1-to-1 translation table (only differing pairs)
_T2S_TABLE = str.maketrans(
    {
        "臺": "台", "國": "国", "產": "产", "體": "体", "會": "会", "為": "为", "發": "发", "時": "时",
        "與": "与", "點": "点", "說": "说", "這": "这", "後": "后", "經": "经", "開": "开", "關": "关",
        "學": "学", "現": "现", "對": "对", "鳳": "凤", "屍": "尸", "謀": "谋", "殺": "杀", "終": "终",
        "電": "电", "車": "车", "網": "网", "機": "机", "資": "资", "訊": "讯", "進": "进", "業": "业",
        "萬": "万", "億": "亿", "導": "导", "報": "报", "場": "场", "價": "价", "漲": "涨", "銀": "银",
        "歐": "欧", "亞": "亚", "華": "华", "黨": "党", "總": "总", "統": "统", "軍": "军", "戰": "战",
        "議": "议", "員": "员", "長": "长", "問": "问", "題": "题", "論": "论", "證": "证", "數": "数",
        "據": "据", "術": "术", "圖": "图", "書": "书", "寫": "写", "讀": "读", "設": "设", "計": "计",
        "創": "创", "區": "区", "聯": "联", "約": "约", "條": "条", "則": "则", "實": "实", "際": "际",
        "應": "应", "該": "该", "當": "当", "從": "从", "來": "来", "過": "过", "還": "还", "將": "将",
        "無": "无", "沒": "没", "讓": "让", "給": "给", "於": "于", "並": "并", "稱": "称", "認": "认",
        "顯": "显", "獲": "获", "選": "选", "舉": "举", "勝": "胜", "負": "负", "敗": "败", "責": "责",
        "權": "权", "損": "损", "傷": "伤", "難": "难", "災": "灾", "險": "险", "獄": "狱", "訴": "诉",
        "訟": "讼", "審": "审", "廳": "厅", "處": "处", "廠": "厂", "廣": "广", "鐵": "铁", "橋": "桥",
        "飛": "飞", "艦": "舰", "彈": "弹", "槍": "枪", "擊": "击", "襲": "袭", "衛": "卫", "邊": "边",
        "領": "领", "島": "岛", "灣": "湾", "峽": "峡", "陸": "陆", "韓": "韩", "賓": "宾", "烏": "乌",
        "蘭": "兰", "羅": "罗", "敘": "叙", "葉": "叶", "門": "门", "蘇": "苏", "紐": "纽", "貿": "贸",
        "幣": "币", "稅": "税", "債": "债", "匯": "汇", "脹": "胀", "縮": "缩", "濟": "济", "復": "复",
        "甦": "苏", "衝": "冲", "協": "协", "簽": "签", "廢": "废", "罰": "罚", "賠": "赔", "償": "偿",
        "購": "购", "買": "买", "賣": "卖", "銷": "销", "額": "额", "潤": "润", "虧": "亏", "營": "营",
        "費": "费", "評": "评", "級": "级", "預": "预", "測": "测", "標": "标", "準": "准", "規": "规",
        "範": "范", "圍": "围", "層": "层", "類": "类", "種": "种", "項": "项", "劃": "划", "轉": "转",
        "優": "优", "擴": "扩", "減": "减", "罷": "罢", "遊": "游", "亂": "乱", "騷": "骚", "動": "动",
        "鎮": "镇", "壓": "压", "釋": "释", "護": "护", "檢": "检", "傾": "倾", "補": "补", "貼": "贴",
        "壟": "垄", "斷": "断", "競": "竞", "爭": "争", "佔": "占", "併": "并", "組": "组", "違": "违",
        "貸": "贷", "儲": "储", "帳": "账", "賬": "账", "戶": "户", "寶": "宝", "騰": "腾", "節": "节",
        "積": "积", "鴻": "鸿", "豐": "丰", "眾": "众", "馳": "驰", "馬": "马", "輝": "辉", "達": "达",
        "爾": "尔", "軟": "软", "顯": "显", "雲": "云", "絡": "络", "隱": "隐", "洩": "泄", "駭": "骇",
        "訓": "训", "練": "练", "參": "参", "閉": "闭", "語": "语", "視": "视", "頻": "频", "畫": "画",
        "螢": "荧", "鍵": "键", "盤": "盘", "腦": "脑", "備": "备", "醫": "医", "療": "疗", "藥": "药",
        "臨": "临", "試": "试", "驗": "验", "腫": "肿", "遺": "遗", "傳": "传", "細": "细", "臟": "脏",
        "腎": "肾", "壽": "寿", "齡": "龄", "氣": "气", "環": "环", "風": "风", "鋰": "锂", "氫": "氢",
        "遠": "远", "鏡": "镜", "碼": "码", "塊": "块", "鏈": "链", "錢": "钱", "礦": "矿", "採": "采",
        "銅": "铜", "鋁": "铝", "鋼": "钢", "糧": "粮", "農": "农", "漁": "渔", "飲": "饮", "遞": "递",
        "樓": "楼", "賃": "赁", "築": "筑", "運": "运", "師": "师", "錄": "录", "畢": "毕", "養": "养",
        "奧": "奥", "盃": "杯", "賽": "赛", "獎": "奖", "紀": "纪", "劇": "剧", "樂": "乐", "戲": "戏",
        "藝": "艺", "館": "馆", "覽": "览", "歷": "历", "譯": "译", "聞": "闻", "記": "记", "編": "编",
        "輯": "辑", "專": "专", "訪": "访", "獨": "独", "週": "周", "雜": "杂", "誌": "志", "偽": "伪",
        "詐": "诈", "騙": "骗", "賄": "贿", "賂": "赂", "貪": "贪", "調": "调", "監": "监", "執": "执",
        "團": "团", "決": "决", "聽": "听", "質": "质", "詢": "询", "內": "内", "閣": "阁", "貴": "贵",
        "憲": "宪", "餘": "余", "擺": "摆", "贊": "赞", "織": "织", "碩": "硕", "諾": "诺", "貝": "贝",
        "廚": "厨", "傑": "杰", "財": "财", "裡": "里", "裏": "里", "麼": "么", "幹": "干", "啟": "启",
        "雙": "双", "隻": "只", "歲": "岁", "響": "响", "線": "线", "結": "结", "絲": "丝", "繼": "继",
        "續": "续", "維": "维", "緊": "紧", "緒": "绪", "緣": "缘", "緩": "缓", "締": "缔", "績": "绩",
        "縱": "纵", "繞": "绕", "繪": "绘", "繳": "缴", "義": "义", "習": "习", "聰": "聪", "聲": "声",
        "職": "职", "肅": "肃", "腸": "肠", "膚": "肤", "膠": "胶", "腳": "脚", "脫": "脱", "臉": "脸",
        "臘": "腊", "興": "兴", "舊": "旧", "艱": "艰", "艷": "艳", "蓋": "盖", "蓮": "莲", "蔣": "蒋",
        "蔥": "葱", "蔭": "荫", "藍": "蓝", "蘋": "苹", "虛": "虚", "號": "号", "蟲": "虫", "雖": "虽",
        "裝": "装", "製": "制", "見": "见", "覺": "觉", "觀": "观", "觸": "触", "訂": "订", "討": "讨",
        "託": "托", "訛": "讹", "許": "许", "診": "诊", "註": "注", "証": "证", "詞": "词", "詩": "诗",
        "話": "话", "詳": "详", "誇": "夸", "誕": "诞", "誘": "诱", "誠": "诚", "誤": "误", "誰": "谁",
        "課": "课", "誼": "谊", "談": "谈", "諒": "谅", "諸": "诸", "諺": "谚", "謂": "谓", "謊": "谎",
        "謎": "谜", "謝": "谢", "謠": "谣", "謹": "谨", "識": "识", "譜": "谱", "譽": "誉", "變": "变",
        "讚": "赞", "貞": "贞", "貢": "贡", "貧": "贫", "貨": "货", "販": "贩", "貫": "贯", "貯": "贮",
        "貶": "贬", "賀": "贺", "賈": "贾", "賊": "贼", "賑": "赈", "賜": "赐", "賢": "贤", "賦": "赋",
        "賭": "赌", "賴": "赖", "賺": "赚", "贅": "赘", "贈": "赠", "贏": "赢", "贖": "赎", "劉": "刘",
        "張": "张", "陳": "陈", "楊": "杨", "趙": "赵", "黃": "黄", "吳": "吴", "孫": "孙", "鄭": "郑",
        "鄧": "邓", "馮": "冯", "蕭": "萧", "呂": "吕", "盧": "卢", "鍾": "钟", "譚": "谭", "韋": "韦",
        "鄒": "邹", "閻": "阎", "龍": "龙", "顧": "顾", "龔": "龚", "嚴": "严", "湯": "汤",
        "「": "“", "」": "”", "『": "‘", "』": "’",
    }
)


def load_feed_cache(cache_path: Path, ttl_hours: int = 24) -> dict[str, dict]:
    if not cache_path.exists():
        return {}
    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        cutoff = time.time() - ttl_hours * 3600
        return {k: v for k, v in data.items() if isinstance(v, dict) and float(v.get("ts", 0)) >= cutoff}
    except Exception:
        return {}


def save_feed_cache(cache_path: Path, cache: dict[str, dict]) -> None:
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


_OPENCC_CONVERTER = None
_OPENCC_INIT = False


def trad_to_simp(text: str) -> str:
    """Convert Traditional Chinese to Mainland Simplified Chinese (OpenCC tw2sp primary, built-in fallback)."""
    global _OPENCC_CONVERTER, _OPENCC_INIT
    if not text:
        return text
    if not _OPENCC_INIT:
        _OPENCC_INIT = True
        try:
            from opencc import OpenCC  # type: ignore

            _OPENCC_CONVERTER = OpenCC("tw2sp")
        except Exception:
            _OPENCC_CONVERTER = None
    if _OPENCC_CONVERTER is not None:
        try:
            return (
                _OPENCC_CONVERTER.convert(text)
                .replace("「", "“")
                .replace("」", "”")
                .replace("『", "‘")
                .replace("』", "’")
            )
        except Exception:
            pass
    return text.translate(_T2S_TABLE)


_SOFT_PREFIX_RE = re.compile(
    r"(?i)^(?:"
    r"here\s+(?:are|is)\s+\d+\s+things|"
    r"\d+\s+things\s+to\s+know|"
    r"what\s+to\s+know|"
    r"morning\s+minute\s*:|"
    r"live\s+updates?\s*:|"
    r"watch\s*:|"
    r"video\s*:|"
    r"podcast\s*:|"
    r"opinion\s*:|"
    r"analysis\s*:|"
    r"explainer\s*:|"
    r"q&a\s*:|"
    r"quiz\s*:"
    r")"
)


def pick_best_representative(members: list[dict], fallback: dict) -> dict:
    """Pick the clearest factual headline as cluster representative (penalize soft/clickbait prefixes)."""
    if len(members) <= 1:
        return fallback

    def _score(m: dict) -> tuple[float, float]:
        t = m["title"].strip()
        s = float(m.get("feed_weight", 1.0)) * 2.0
        if _SOFT_PREFIX_RE.search(t):
            s -= 4.5
        if "?" in t and len(t) < 70:
            s -= 0.8
        # Prefer informative headline length (35..110 chars)
        ln = len(t)
        if 28 <= ln <= 115:
            s += 1.0
        elif ln < 18:
            s -= 1.2
        # Slight bonus for having a non-duplicate informative snippet
        if m.get("snippet") and m["snippet"] != t and len(m["snippet"]) > 40:
            s += 0.6
        return (s, float(m.get("published_ts", 0.0)))

    return max(members, key=_score)


_CT2_POST_FIXES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"龙卷风现金|旋风现金"), "Tornado Cash"),
    (re.compile(r"未释放的模型"), "未发布的模型"),
    (re.compile(r"在巴基斯坦地雷|巴基斯坦地雷"), "巴基斯坦矿山"),
    (re.compile(r"滑动"), "下挫"),
    (re.compile(r"联邦储备局"), "美联储"),
    (re.compile(r"Ethereum基金会"), "以太坊基金会"),
    (re.compile(r"Nvidia首席执行官Jensen Huang|Nvidia CEO\s*Jensen Huang"), "英伟达 CEO 黄仁勋"),
    (re.compile(r"Jensen Huang"), "黄仁勋"),
    (re.compile(r"\bNasdaq\b"), "纳斯达克"),
]


def post_polish_ct2_zh(zh: str) -> str:
    s = zh
    for pat, repl in _CT2_POST_FIXES:
        s = pat.sub(repl, s)
    return s


def _cache_key(title: str, snippet: str = "") -> str:
    raw = f"{title.strip()}|{snippet.strip()[:220]}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def load_trans_cache(cache_path: Path, ttl_days: int = 7) -> dict[str, dict]:
    if not cache_path.exists():
        return {}
    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        cutoff = time.time() - ttl_days * 86400
        return {k: v for k, v in data.items() if isinstance(v, dict) and float(v.get("ts", 0)) >= cutoff}
    except Exception:
        return {}


def save_trans_cache(cache_path: Path, cache: dict[str, dict], max_entries: int = 5500) -> None:
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        if len(cache) > max_entries:
            items = sorted(cache.items(), key=lambda kv: float(kv[1].get("ts", 0)), reverse=True)[:max_entries]
            cache = dict(items)
        cache_path.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _deepseek_translate_batch(
    batch: list[dict],
    api_key: str,
    base_url: str = "https://api.deepseek.com",
    model: str = "deepseek-chat",
    timeout: int = 40,
) -> dict[str, dict]:
    """Call DeepSeek chat/completions in JSON mode for editorial-grade Chinese translation + impact + bullets."""
    sys_prompt = (
        "你是资深中文财经、科技与国际新闻主编。请将输入的英文新闻列表精准翻译为自然、专业、简洁的简体中文。\n"
        "严格要求：\n"
        "1. 标题(t)要像财联社/华尔街见闻的中文新闻标题，杜绝机翻味（如 mine 在矿业语境译作“矿山”，"
        "flags 译作“警示/发现”，保留 Tornado Cash、OpenAI、ETF、FDA、BN254、F-35 等通用术语；"
        "Nvidia 译“英伟达”、Jensen Huang 译“黄仁勋”、Fed 译“美联储”、Ethereum 译“以太坊”）。\n"
        "2. 摘要(s)流畅凝练；若输入未提供摘要则输出空字符串。\n"
        "3. 核心影响(i)：仅当 need_impact=true 时，用1句不超过42字的简体中文点明此事对市场、行业或读者的关键影响；否则输出空字符串。\n"
        "4. 要点速读(b)：仅当 need_bullets=true 时，结合标题和摘要提炼2~3条简明中文事实要点（数组，每条≤32字）；否则输出空数组 []。\n"
        '5. 市场情绪(m)：仅对金融/宏观/加密/商业公司事件评估影响方向，取 "bullish"(明确利好)、"bearish"(明确利空)、"risk"(风险警示) 或 "neutral"(纯资讯/科研/开源工具/不确定一律给 neutral，宁缺毋滥)。\n'
        '6. 只返回合法 JSON 对象：{"items": [{"id": "...", "t": "中文标题", "s": "中文摘要", "i": "核心影响", "b": ["要点1"], "m": "neutral"}]}，保持每个 id 与输入完全一致。'
    )
    user_payload = json.dumps({"items": batch}, ensure_ascii=False)
    req_body = json.dumps(
        {
            "model": model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_payload},
            ],
        },
        ensure_ascii=False,
    ).encode("utf-8")

    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=req_body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "DailySignalBrief/2.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        content = body["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        out: dict[str, dict] = {}
        for item in parsed.get("items", []):
            iid = str(item.get("id", ""))
            if iid:
                raw_b = item.get("b") or []
                bullets = [trad_to_simp(str(x).strip()) for x in raw_b if str(x).strip()][:3]
                raw_m = str(item.get("m", "")).strip().lower()
                mood = raw_m if raw_m in ("bullish", "bearish", "risk", "neutral") else ""
                out[iid] = {
                    "t": trad_to_simp(str(item.get("t", "")).strip()),
                    "s": trad_to_simp(str(item.get("s", "")).strip()),
                    "i": trad_to_simp(str(item.get("i", "")).strip()),
                    "b": bullets,
                    "m": mood,
                }
        return out
    except Exception:
        return {}


def _deepseek_cn_impacts_and_digest(
    events: list[dict],
    cache: dict[str, dict],
    api_key: str,
    base_url: str = "https://api.deepseek.com",
    model: str = "deepseek-chat",
) -> dict:
    """Generate (1) 💡 核心影响 for top 12 native CN events (cached) and (2) 🧠 60s Global Editor's Digest."""
    now = time.time()

    # Part A: Incremental 💡 核心影响 + 📖 30秒要点速读 for top 20 native Chinese events
    cn_candidates = [ev for ev in events if ev.get("lang") == "zh"][:20]
    cn_misses: list[dict] = []
    for ev in cn_candidates:
        snip = (ev.get("snippet") or "").strip()
        need_b = bool(snip and snip != ev["title"] and len(snip) >= 45)
        ck = "cnimp2_" + _cache_key(ev["title"], "")
        hit = cache.get(ck)
        if hit and hit.get("i") and (not need_b or "b" in hit):
            ev["impact_zh"] = trad_to_simp(hit["i"])
            if hit.get("b"):
                ev["bullets_zh"] = [trad_to_simp(x) for x in hit["b"]][:3]
            hit["ts"] = now
        elif api_key:
            cn_misses.append({"id": ck, "title": ev["title"], "snippet": snip[:220], "need_b": need_b})
        else:
            old_hit = cache.get("cnimp_" + _cache_key(ev["title"], ""))
            if old_hit and old_hit.get("i"):
                ev["impact_zh"] = trad_to_simp(old_hit["i"])

    if api_key and cn_misses:
        sys_p = (
            "你是资深中文财经与科技主编。请为以下每条中文热点新闻：\n"
            "1. 写1句不超过42字的简体中文「核心影响」(i)，指出其对行业、市场或读者的实质意义。\n"
            "2. 当 need_b=true 时，结合标题与摘要提炼2~3条简明中文事实要点(b数组，每条≤32字)；否则输出 []。\n"
            '只返回合法JSON：{"items":[{"id":"...","i":"核心影响","b":["要点1","要点2"]}]}。'
        )
        body = json.dumps(
            {
                "model": model,
                "temperature": 0.25,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": sys_p},
                    {"role": "user", "content": json.dumps({"items": cn_misses}, ensure_ascii=False)},
                ],
            },
            ensure_ascii=False,
        ).encode("utf-8")
        try:
            req = urllib.request.Request(
                f"{base_url.rstrip('/')}/chat/completions",
                data=body,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=35) as resp:
                parsed = json.loads(json.loads(resp.read().decode("utf-8"))["choices"][0]["message"]["content"])
            for it in parsed.get("items", []):
                ck = str(it.get("id", ""))
                imp = trad_to_simp(str(it.get("i", "")).strip())
                raw_b = it.get("b") or []
                bullets = [trad_to_simp(str(x).strip()) for x in raw_b if str(x).strip()][:3]
                if ck and imp:
                    cache[ck] = {"i": imp, "b": bullets, "ts": now}
            for ev in cn_candidates:
                hit = cache.get("cnimp2_" + _cache_key(ev["title"], ""))
                if hit and hit.get("i"):
                    ev["impact_zh"] = hit["i"]
                    if hit.get("b"):
                        ev["bullets_zh"] = hit["b"]
        except Exception:
            pass

    # Part B: Global 60-second Editor's Digest + All 13 Channel-Specific Briefings (cached together by Top-10 fp)
    all_channels = (
        "finance", "ai_tech", "world", "science", "crypto", "cn",
        "ev_auto", "dev_sec", "startup", "gadgets", "gaming", "health", "sports",
    )
    top15 = events[:15]
    fp_raw = "|".join((ev.get("title_zh") or ev.get("title", ""))[:36] for ev in top15[:10])
    d_key = "digestv8_" + hashlib.sha256(fp_raw.encode("utf-8")).hexdigest()[:14]
    cached_digest = cache.get(d_key)
    if cached_digest and cached_digest.get("summary"):
        cached_digest["ts"] = now
        return {
            "headline": cached_digest.get("headline", ""),
            "summary": cached_digest.get("summary", ""),
            "themes": cached_digest.get("themes", []),
            "channels": cached_digest.get("channels", {}),
            "source": "deepseek-cached",
        }

    if api_key and top15:
        lines = [
            f"{idx}. [{ev.get('category')}] {ev.get('title_zh') or ev.get('title')}"
            + (f"（影响：{ev['impact_zh']}）" if ev.get("impact_zh") else "")
            for idx, ev in enumerate(top15, 1)
        ]
        # Add top 3 per channel so all 13 channel briefs are rich and domain-specific
        per_ch_lines = []
        for ch_id in all_channels:
            ch_evs = [e for e in events if e.get("category") == ch_id][:3]
            if ch_evs:
                per_ch_lines.append(
                    f"[{ch_id}] " + " / ".join((e.get("title_zh") or e.get("title", ""))[:40] for e in ch_evs)
                )
        sys_d = (
            "你是《信号早报》首席主编。请根据今日高信号热点，生成「全局60秒总览」以及 13 个垂直频道各自的1~2句极简精要。\n"
            "严格返回合法 JSON：\n"
            '{"headline":"18字内今日核心主题","summary":"120~160字全局脉络总览（有因果洞察，勿简单罗列）",'
            '"themes":["主线1(≤8字)","主线2","主线3"],'
            '"channels":{"finance":"金融宏观(≤65字)","ai_tech":"AI科技(≤65字)","world":"全球要闻(≤65字)",'
            '"science":"科学医药(≤65字)","crypto":"Web3加密(≤65字)","cn":"中文商业(≤65字)",'
            '"ev_auto":"新能源智驾(≤65字)","dev_sec":"开发安全(≤65字)","startup":"创投出海(≤65字)",'
            '"gadgets":"数码效率(≤65字)","gaming":"游戏影音(≤65字)","health":"健康长寿(≤65字)","sports":"体育焦点(≤65字)"}}'
        )
        user_msg = "【全局 Top 15】\n" + "\n".join(lines) + "\n\n【13 频道焦点】\n" + "\n".join(per_ch_lines)
        body = json.dumps(
            {
                "model": model,
                "temperature": 0.3,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": sys_d},
                    {"role": "user", "content": user_msg},
                ],
            },
            ensure_ascii=False,
        ).encode("utf-8")
        try:
            req = urllib.request.Request(
                f"{base_url.rstrip('/')}/chat/completions",
                data=body,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=45) as resp:
                parsed = json.loads(json.loads(resp.read().decode("utf-8"))["choices"][0]["message"]["content"])
            raw_ch = parsed.get("channels") or {}
            clean_ch = {
                k: trad_to_simp(str(v).strip())
                for k, v in raw_ch.items()
                if k in all_channels and str(v).strip()
            }
            dig = {
                "headline": trad_to_simp(str(parsed.get("headline", "")).strip()),
                "summary": trad_to_simp(str(parsed.get("summary", "")).strip()),
                "themes": [trad_to_simp(str(x).strip()) for x in (parsed.get("themes") or []) if str(x).strip()][:4],
                "channels": clean_ch,
                "ts": now,
            }
            if dig["summary"]:
                cache[d_key] = dig
                return {**dig, "source": "deepseek"}
        except Exception:
            pass

    top_titles = [(ev.get("title_zh") or ev.get("title", "")) for ev in top15[:3]]
    ch_fb = {}
    for ch_id in all_channels:
        ts = [(e.get("title_zh") or e.get("title", ""))[:34] for e in events if e.get("category") == ch_id][:2]
        if ts:
            ch_fb[ch_id] = "重点关注：" + "；".join(ts) + "。"
    return {
        "headline": "今日全球多主题核心焦点速览",
        "summary": "今日重点关注：" + "；".join(t[:38] for t in top_titles if t) + "。",
        "themes": ["跨源共振热点", "全球市场动态", "AI与前沿科技"],
        "channels": ch_fb,
        "source": "rule-fallback",
    }


def translate_events_incremental_deepseek(
    events: list[dict],
    cache_path: Path,
    api_key: str | None = None,
) -> tuple[int, int, str, dict]:
    """Populate title_zh / snippet_zh / impact_zh / bullets_zh from cache + DeepSeek + global 60s digest.

    Returns (cache_hits, llm_translated, engine_tag, daily_digest).
    """
    key = (api_key or os.environ.get("DEEPSEEK_API_KEY", "")).strip()
    cache = load_trans_cache(cache_path)
    now = time.time()
    cache_hits = 0
    llm_translated = 0

    misses: list[tuple[str, dict, bool]] = []
    seen_keys: set[str] = set()
    en_rank = 0
    for rank, ev in enumerate(events):
        if ev.get("lang") == "en":
            en_rank += 1
            snip = ev["snippet"] if (ev.get("snippet") and ev["snippet"] != ev["title"]) else ""
            ck = _cache_key(ev["title"], snip)
            need_impact = rank < 45 or ev.get("count", 1) >= 2
            need_bullets = en_rank <= 30 and bool(snip)
            hit = cache.get(ck)
            has_needed_bullets = (not need_bullets) or ("b" in (hit or {}))
            if hit and hit.get("t") and (not need_impact or hit.get("i") is not None) and has_needed_bullets:
                ev["title_zh"] = hit["t"]
                if hit.get("s"):
                    ev["snippet_zh"] = hit["s"]
                if hit.get("i"):
                    ev["impact_zh"] = hit["i"]
                if hit.get("b"):
                    ev["bullets_zh"] = hit["b"]
                if hit.get("m"):
                    ev["sentiment"] = hit["m"]
                hit["ts"] = now
                cache_hits += 1
            elif key and ck not in seen_keys:
                seen_keys.add(ck)
                misses.append(
                    (
                        ck,
                        {
                            "id": ck,
                            "title": ev["title"],
                            "snippet": snip[:240],
                            "need_impact": need_impact,
                            "need_bullets": need_bullets,
                        },
                        True,
                    )
                )
        for o in ev.get("others", []):
            if not o.get("title_zh") and any("a" <= c.lower() <= "z" for c in o.get("title", "")):
                ock = _cache_key(o["title"], "")
                ohit = cache.get(ock)
                if ohit and ohit.get("t"):
                    o["title_zh"] = ohit["t"]
                    ohit["ts"] = now
                    cache_hits += 1
                elif key and ock not in seen_keys:
                    seen_keys.add(ock)
                    misses.append((ock, {"id": ock, "title": o["title"], "snippet": "", "need_impact": False, "need_bullets": False}, False))

    base_url = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    model = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")

    if key and misses:
        batches: list[list[dict]] = []
        cur: list[dict] = []
        for _, item, _ in misses:
            cur.append(item)
            if len(cur) >= 12:
                batches.append(cur)
                cur = []
        if cur:
            batches.append(cur)

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
            futs = [ex.submit(_deepseek_translate_batch, b, key, base_url, model) for b in batches]
            for fut in concurrent.futures.as_completed(futs):
                res = fut.result()
                for ck, val in res.items():
                    if val.get("t"):
                        cache[ck] = {
                            "t": val["t"],
                            "s": val.get("s", ""),
                            "i": val.get("i", ""),
                            "b": val.get("b", []),
                            "m": val.get("m", ""),
                            "ts": now,
                        }
                        llm_translated += 1

        for ev in events:
            if ev.get("lang") == "en" and not ev.get("title_zh"):
                snip = ev["snippet"] if (ev.get("snippet") and ev["snippet"] != ev["title"]) else ""
                hit = cache.get(_cache_key(ev["title"], snip))
                if hit and hit.get("t"):
                    ev["title_zh"] = hit["t"]
                    if hit.get("s"):
                        ev["snippet_zh"] = hit["s"]
                    if hit.get("i"):
                        ev["impact_zh"] = hit["i"]
                    if hit.get("b"):
                        ev["bullets_zh"] = hit["b"]
                    if hit.get("m"):
                        ev["sentiment"] = hit["m"]
            for o in ev.get("others", []):
                if not o.get("title_zh"):
                    ohit = cache.get(_cache_key(o["title"], ""))
                    if ohit and ohit.get("t"):
                        o["title_zh"] = ohit["t"]

    daily_digest = _deepseek_cn_impacts_and_digest(events, cache, key, base_url, model)
    if key:
        save_trans_cache(cache_path, cache)
        return cache_hits, llm_translated, "deepseek-cached", daily_digest
    return cache_hits, 0, ("cache-only" if cache_hits else "none"), daily_digest


_ENTITY_RE = re.compile(r"[A-Za-z][A-Za-z0-9&+-]{1,18}|\d+(?:\.\d+)?%?")
_CJK_ONLY_RE = re.compile(r"[\u4e00-\u9fff]+")
_CN_STOP = set("的是在了和与为对将把被让从到在上有中以等就也都不人这那大中小新称据称报道消息显示")


def _zh_bigrams(text: str) -> set[str]:
    grams: set[str] = set()
    for chunk in _CJK_ONLY_RE.findall(text):
        cleaned = "".join(c for c in chunk if c not in _CN_STOP)
        for i in range(len(cleaned) - 1):
            grams.add(cleaned[i : i + 2])
    return grams


_GENERIC_ENT_STOP = {
    "ai", "us", "uk", "eu", "cn", "ceo", "cfo", "cto", "new", "top", "big", "pro", "max",
    "app", "web", "api", "2024", "2025", "2026", "2027", "10", "11", "12", "20", "30", "50", "100",
    "the", "for", "and", "with", "from", "into", "over", "after", "more", "first", "next", "year",
}
_HIGH_SIGNAL_SHORT_ENTS = {"btc", "eth", "fsd", "cve", "fed", "fomc", "cpi", "gdp", "ipo", "etf", "byd", "fda", "nba", "f1", "ios", "ps5"}


def _entities(text: str) -> set[str]:
    return {m.lower() for m in _ENTITY_RE.findall(text) if len(m) >= 2}


def _anchor_entities(text: str) -> set[str]:
    anchors = {
        e for e in _entities(text)
        if e not in _GENERIC_ENT_STOP
        and (len(e) >= 4 or any(c.isdigit() for c in e) or e in _HIGH_SIGNAL_SHORT_ENTS)
    }
    for label, pat in _ENTITY_RULES:
        if pat.search(text):
            anchors.add(f"ent:{label}")
    return anchors


def merge_cross_lingual(events: list[dict], now_ts: float) -> list[dict]:
    """Secondary pass: merge native CN events with translated EN events covering the same story."""
    if len(events) < 2:
        return events

    zh_texts = [(ev.get("title_zh") or ev.get("title", "")) for ev in events]
    bg_list = [_zh_bigrams(t) for t in zh_texts]
    ent_list = [_entities(f"{ev.get('title','')} {ev.get('title_zh','')}") for ev in events]
    anchor_list = [_anchor_entities(f"{ev.get('title','')} {ev.get('title_zh','')}") for ev in events]

    merged_into: dict[int, int] = {}
    for i in range(len(events)):
        if i in merged_into:
            continue
        ei = events[i]
        bgi = bg_list[i]
        enti = ent_list[i]
        anci = anchor_list[i]
        if len(bgi) < 4:
            continue
        for j in range(i + 1, len(events)):
            if j in merged_into:
                continue
            ej = events[j]
            # Only cross-merge CN <-> EN pairs within 24h of each other
            if ei.get("lang") == ej.get("lang"):
                continue
            ti, tj = ei.get("published_ts", 0), ej.get("published_ts", 0)
            if ti > 0 and tj > 0 and abs(ti - tj) > 86400:
                continue
            bgj = bg_list[j]
            if len(bgj) < 4:
                continue
            inter = len(bgi & bgj)
            if inter < 2:
                continue
            overlap = inter / min(len(bgi), len(bgj))
            ent_inter = len(enti & ent_list[j])
            anc_inter = len(anci & anchor_list[j])
            should_merge = (
                (inter >= 3 and overlap >= 0.54)
                or (inter >= 3 and overlap >= 0.38 and ent_inter >= 2)
                or (inter >= 2 and overlap >= 0.24 and anc_inter >= 2)
            )
            if should_merge:
                # Merge j into i (prefer keeping higher-signal event as primary)
                merged_into[j] = i
                ei["others"].append(
                    {
                        "title": ej["title"],
                        "title_zh": ej.get("title_zh", ""),
                        "source": ej["source"],
                        "url": ej["url"],
                        "published_ts": ej.get("published_ts", 0),
                    }
                )
                ei["others"].extend(ej.get("others", []))
                ei["count"] += ej["count"]
                srcs = sorted(set(ei["sources"]) | set(ej["sources"]))
                ei["sources"] = srcs
                ei["unique_sources"] = len(srcs)
                ei["topics"] = sorted(set(ei.get("topics", [])) | set(ej.get("topics", [])))
                ei["published_ts"] = max(ei.get("published_ts", 0), ej.get("published_ts", 0))
                if not ei.get("impact_zh") and ej.get("impact_zh"):
                    ei["impact_zh"] = ej["impact_zh"]
                if not ei.get("bullets_zh") and ej.get("bullets_zh"):
                    ei["bullets_zh"] = ej["bullets_zh"]
                # Recompute resonance & baseline signal_score cleanly
                ei["resonance"] = round(
                    1.0 + 1.15 * math.log2(ei["count"]) + 0.55 * max(0, ei["unique_sources"] - 1), 3
                )
                age_h = max(0.0, (now_ts - ei["published_ts"]) / 3600.0) if ei["published_ts"] > 0 else 12.0
                rec = 1.0 / (1.0 + age_h / 24.0)
                base_kw = 1.0 + min(0.6, ei.get("base_kw_hits", 0) * 0.12)
                ei["signal_score"] = round(ei["resonance"] * ei["avg_weight"] * base_kw * (0.65 + 0.35 * rec), 2)
                ei["others"].sort(key=lambda o: (-o.get("published_ts", 0), o.get("source", "")))

    out = [ev for idx, ev in enumerate(events) if idx not in merged_into]
    out.sort(key=lambda e: (-e["signal_score"], -e["count"], -e["published_ts"], e["title"]))
    return out


_PWA_ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <defs>
    <linearGradient id="g" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0ea5e9"/>
      <stop offset="100%" stop-color="#6366f1"/>
    </linearGradient>
  </defs>
  <rect width="512" height="512" rx="112" fill="#080d1a"/>
  <rect x="28" y="28" width="456" height="456" rx="92" fill="url(#g)" opacity="0.16"/>
  <path d="M276 88L142 280h102l-26 144 152-206H264l12-130z" fill="url(#g)"/>
</svg>
"""

_PWA_MANIFEST = {
    "name": "信号早报 · 全球多主题实时中文智能早报",
    "short_name": "信号早报",
    "description": "每 30 分钟自动聚合 102 个全球 13 大领域中英文实时信源（46 中文源 + 56 英文精译源），去重降噪与双语精译。",
    "start_url": "./index.html",
    "display": "standalone",
    "background_color": "#080d1a",
    "theme_color": "#080d1a",
    "lang": "zh-CN",
    "icons": [
        {"src": "./icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any maskable"},
    ],
}

_PWA_SW_JS = """const CACHE = "signal-brief-shell-v1";
const SHELL = ["./", "./index.html", "./manifest.json", "./icon.svg"];
self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  // Network-first for live data & HTML so user always gets freshest news when online
  e.respondWith(
    fetch(e.request).then(res => {
      if (res.ok && (url.pathname.endsWith(".html") || url.pathname.endsWith("latest.json") || url.pathname.endsWith("icon.svg"))) {
        const clone = res.clone();
        caches.open(CACHE).then(c => c.put(e.request, clone));
      }
      return res;
    }).catch(() => caches.match(e.request))
  );
});
"""


_CHANNEL_RSS_META: dict[str, str] = {
    "finance": "金融宏观",
    "ai_tech": "AI科技",
    "ev_auto": "新能源智驾",
    "dev_sec": "开发安全",
    "startup": "创投出海",
    "world": "全球要闻",
    "science": "科学医药",
    "crypto": "Web3加密",
    "cn": "中文商业",
    "gadgets": "数码效率",
    "gaming": "游戏影音",
    "health": "健康长寿",
    "sports": "体育焦点",
}


def write_rss_xml(
    path: Path,
    payload: dict,
    site_url: str = "",
    *,
    category: str | None = None,
    channel_label: str = "",
) -> None:
    evs = payload.get("events", [])
    if category:
        evs = [e for e in evs if e.get("category") == category]
    items_xml = []
    for ev in evs[:25]:
        title = ev.get("title_zh") or ev.get("title", "")
        snip = ev.get("snippet_zh") or ev.get("snippet", "")
        impact = ev.get("impact_zh", "")
        desc_parts = []
        if impact:
            desc_parts.append(f"【核心影响】{impact}")
        if snip and snip != title and snip != ev.get("title"):
            desc_parts.append(snip)
        desc_parts.append(f"来源：{ev.get('source', '')} | 推荐分：{ev.get('signal_score', 0):.1f}")
        pub_dt = datetime.fromtimestamp(ev.get("published_ts") or time.time(), tz=timezone.utc)
        items_xml.append(
            "    <item>\n"
            f"      <title>{html.escape(title)}</title>\n"
            f"      <link>{html.escape(ev.get('url', ''))}</link>\n"
            f"      <guid isPermaLink=\"false\">{html.escape(ev.get('id', ''))}</guid>\n"
            f"      <pubDate>{format_datetime(pub_dt)}</pubDate>\n"
            f"      <description>{html.escape(' | '.join(desc_parts))}</description>\n"
            "    </item>"
        )
    ch_title = f"信号早报 · {channel_label}" if channel_label else payload.get("title", "信号早报")
    ch_link = f"{site_url.rstrip('/')}/?cat={category}" if (site_url and category) else (site_url or "https://signal-brief-e8i.pages.dev/")
    ch_desc = (
        f"信号早报「{channel_label}」垂直频道实时中文精译 RSS（自动去重降噪 · 每30分钟更新）"
        if channel_label
        else f"全球 13 大领域实时中文高纯度早报（自动去重降噪 · {payload.get('feeds_total', 102)} 源双语）"
    )
    rss = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0">\n'
        "  <channel>\n"
        f"    <title>{html.escape(ch_title)}</title>\n"
        f"    <link>{html.escape(ch_link)}</link>\n"
        f"    <description>{html.escape(ch_desc)}</description>\n"
        "    <language>zh-CN</language>\n"
        + "\n".join(items_xml)
        + "\n  </channel>\n</rss>\n"
    )
    path.write_text(rss, encoding="utf-8")


def _build_audio_broadcast_script(payload: dict) -> str:
    """Build a crisp ~2.5-minute natural radio anchor script for Microsoft Neural TTS."""
    gen_at = payload.get("generated_at", "")
    hm = gen_at.split(" ")[-1] if " " in gen_at else gen_at
    parts = [f"你好，欢迎收听信号早报，现在是北京时间 {hm}。"]

    mkt = payload.get("market_ticker") or []
    mkt_bits = []
    for sym in ("^GSPC", "000001.SS", "GC=F", "BTC-USD"):
        m = next((x for x in mkt if x.get("symbol") == sym), None)
        if m:
            d = "上涨" if float(m.get("pct", 0)) >= 0 else "下跌"
            mkt_bits.append(f"{m['label']}{d}百分之{abs(float(m['pct'])):.1f}")
    if mkt_bits:
        parts.append("先看全球行情脉搏：" + "，".join(mkt_bits) + "。")

    dig = payload.get("daily_digest") or {}
    if dig.get("summary"):
        hl = dig.get("headline", "")
        parts.append(f"今日核心主题：{hl}。{dig['summary']}")

    evs = payload.get("events") or []
    parts.append("接下来为你播报今日 6 条最高信号热点。")
    for idx, ev in enumerate(evs[:6], 1):
        t = (ev.get("title_zh") or ev.get("title", "")).strip()
        imp = (ev.get("impact_zh") or "").strip()
        line = f"第 {idx} 条，{t}。"
        if imp:
            line += f"核心影响：{imp}"
            if not line.endswith(("。", "！", "？")):
                line += "。"
        parts.append(line)

    parts.append("以上就是本期信号早报核心速览，感谢收听，祝你高效顺心。")
    return "\n".join(parts)


def generate_daily_audio_mp3(
    payload: dict,
    app_dir: Path,
    voice: str = "zh-CN-XiaoxiaoNeural",
    rate: str = "+6%",
) -> dict:
    """Synthesize (or reuse cached) studio-grade daily MP3 anchor audio via Microsoft edge-tts."""
    try:
        import edge_tts  # type: ignore
    except ImportError:
        return {}

    script = _build_audio_broadcast_script(payload)
    script_hash = hashlib.sha256(f"{voice}|{rate}|{script}".encode("utf-8")).hexdigest()[:16]
    data_dir = app_dir / "data"
    arch_dir = data_dir / "archive"
    arch_dir.mkdir(parents=True, exist_ok=True)
    cache_mp3 = arch_dir / "audio_latest.mp3"
    cache_meta = arch_dir / "audio_latest.meta.json"
    out_mp3 = data_dir / "daily_brief.mp3"

    # Reuse cached MP3 in 0ms if top stories & digest are unchanged
    if cache_mp3.exists() and cache_meta.exists() and cache_mp3.stat().st_size > 10000:
        try:
            m = json.loads(cache_meta.read_text(encoding="utf-8"))
            if m.get("audio_hash") == script_hash:
                shutil.copy2(cache_mp3, out_mp3)
                return {
                    "audio_mp3": "./data/daily_brief.mp3",
                    "audio_bytes": int(out_mp3.stat().st_size),
                    "audio_duration_sec": int(m.get("audio_duration_sec", 120)),
                    "audio_voice": "微软晓晓 AI 主播",
                    "audio_hash": script_hash,
                }
        except Exception:
            pass

    async def _run() -> None:
        comm = edge_tts.Communicate(script, voice=voice, rate=rate)
        await asyncio.wait_for(comm.save(str(out_mp3)), timeout=35.0)

    try:
        asyncio.run(_run())
        if out_mp3.exists() and out_mp3.stat().st_size > 10000:
            sz = int(out_mp3.stat().st_size)
            # edge-tts outputs 48 kbps mono MP3 (~6000 bytes/sec)
            dur = max(15, round(sz / 6000.0))
            meta = {
                "audio_mp3": "./data/daily_brief.mp3",
                "audio_bytes": sz,
                "audio_duration_sec": dur,
                "audio_voice": "微软晓晓 AI 主播",
                "audio_hash": script_hash,
                "generated_at": payload.get("generated_at", ""),
            }
            shutil.copy2(out_mp3, cache_mp3)
            cache_meta.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
            return {k: meta[k] for k in ("audio_mp3", "audio_bytes", "audio_duration_sec", "audio_voice", "audio_hash")}
    except Exception:
        # Fallback to previous cached MP3 if synthesis transiently fails
        if cache_mp3.exists() and cache_mp3.stat().st_size > 10000:
            shutil.copy2(cache_mp3, out_mp3)
            sz = int(out_mp3.stat().st_size)
            return {
                "audio_mp3": "./data/daily_brief.mp3",
                "audio_bytes": sz,
                "audio_duration_sec": max(15, round(sz / 6000.0)),
                "audio_voice": "微软晓晓 AI 主播",
                "audio_hash": script_hash,
            }
    return {}


def write_podcast_xml(path: Path, payload: dict, site_url: str = "https://signal-brief-e8i.pages.dev/") -> None:
    """Write an Apple Podcasts / Xiaoyuzhou compatible Podcast RSS feed for the daily AI audio brief."""
    if not payload.get("audio_mp3") or not payload.get("audio_bytes"):
        return
    base = site_url.rstrip("/")
    mp3_url = f"{base}/data/daily_brief.mp3?v={payload.get('audio_hash', '1')}"
    dig = payload.get("daily_digest") or {}
    ep_title = f"信号早报 ({payload.get('generated_at', '')}) · {dig.get('headline') or '全球高信号热点速览'}"
    ep_desc = dig.get("summary") or "全球 13 大领域高信号实时中文 AI 语音早报。"
    pub_dt = datetime.fromtimestamp(payload.get("generated_ts") or time.time(), tz=timezone.utc)
    dur = int(payload.get("audio_duration_sec") or 120)
    dur_str = f"{dur // 60:02d}:{dur % 60:02d}"
    xml_txt = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">\n'
        "  <channel>\n"
        "    <title>信号早报 · 每日 3 分钟 AI 语音早报</title>\n"
        f"    <link>{html.escape(base + '/')}</link>\n"
        "    <language>zh-CN</language>\n"
        "    <description>聚合全球 102 个中英文一手信源、13 大垂直板块，由 DeepSeek 主编提炼并由微软真人级神经语音播报。</description>\n"
        "    <itunes:author>信号早报 AI 主编</itunes:author>\n"
        f'    <itunes:image href="{html.escape(base + "/og-cover.png")}" />\n'
        "    <itunes:explicit>false</itunes:explicit>\n"
        "    <item>\n"
        f"      <title>{html.escape(ep_title)}</title>\n"
        f"      <description>{html.escape(ep_desc)}</description>\n"
        f'      <guid isPermaLink="false">signal-brief-audio-{html.escape(str(payload.get("audio_hash", "latest")))}</guid>\n'
        f"      <pubDate>{format_datetime(pub_dt)}</pubDate>\n"
        f'      <enclosure url="{html.escape(mp3_url)}" length="{int(payload.get("audio_bytes", 0))}" type="audio/mpeg" />\n'
        f"      <itunes:duration>{dur_str}</itunes:duration>\n"
        "    </item>\n"
        "  </channel>\n"
        "</rss>\n"
    )
    path.write_text(xml_txt, encoding="utf-8")


_MARKET_SYMBOLS: list[tuple[str, str, str, int]] = [
    ("^GSPC", "标普500", "index", 1),
    ("^IXIC", "纳斯达克", "index", 1),
    ("^HSI", "恒生指数", "index", 0),
    ("000001.SS", "上证指数", "index", 1),
    ("GC=F", "现货黄金", "cmdty", 1),
    ("BZ=F", "布伦特原油", "cmdty", 2),
    ("CNH=X", "美元/离岸RMB", "fx", 4),
    ("BTC-USD", "BTC", "crypto", 0),
    ("ETH-USD", "ETH", "crypto", 0),
]


def fetch_market_ticker(cache_path: Path | None = None) -> list[dict]:
    """Fetch 9 live global market indicators from Yahoo Finance public chart API with 24h fallback."""
    cached: dict[str, dict] = {}
    if cache_path and cache_path.exists():
        try:
            raw_c = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(raw_c, dict):
                cached = raw_c
        except Exception:
            pass

    def _one(item: tuple[str, str, str, int]) -> dict | None:
        sym, label, kind, dec = item
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=2d&interval=1d"
        try:
            raw = subprocess.check_output(
                ["curl", "-fsSL", "--max-time", "6", "-A", "Mozilla/5.0 DailySignalBrief/2.0", url],
                stderr=subprocess.DEVNULL,
            )
            m = json.loads(raw)["chart"]["result"][0]["meta"]
            price = float(m.get("regularMarketPrice") or 0)
            prev = float(m.get("chartPreviousClose") or m.get("previousClose") or 0)
            if price <= 0:
                return None
            pct = ((price - prev) / prev * 100.0) if prev > 0 else 0.0
            return {
                "symbol": sym,
                "label": label,
                "kind": kind,
                "price": round(price, dec),
                "decimals": dec,
                "pct": round(pct, 2),
            }
        except Exception:
            return None

    out: list[dict] = []
    now = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=9) as ex:
        results = list(ex.map(_one, _MARKET_SYMBOLS))
    for item, res in zip(_MARKET_SYMBOLS, results):
        sym = item[0]
        if res is not None:
            out.append(res)
            cached[sym] = {**res, "ts": now}
        elif sym in cached and (now - float(cached[sym].get("ts", 0))) < 86400:
            c = dict(cached[sym])
            c.pop("ts", None)
            out.append(c)

    if cache_path and cached:
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(cached, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
    return out


_ENTITY_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("英伟达", re.compile(r"(?<![a-z])nvidia(?![a-z])|英伟达|黄仁勋|jensen huang", re.I)),
    ("OpenAI", re.compile(r"\bopenai\b|chatgpt|sam altman|奥特曼", re.I)),
    ("Anthropic", re.compile(r"\banthropic\b|\bclaude\b", re.I)),
    ("谷歌", re.compile(r"\bgoogle\b|\balphabet\b|\bgemini\b|谷歌", re.I)),
    ("苹果", re.compile(r"\bapple\b|\biphone\b|苹果", re.I)),
    ("微软", re.compile(r"\bmicrosoft\b|微软", re.I)),
    ("特斯拉", re.compile(r"\btesla\b|\bmusk\b|特斯拉|马斯克", re.I)),
    ("Meta", re.compile(r"(?<![a-z])meta(?![a-z])|扎克伯格|zuckerberg", re.I)),
    ("亚马逊", re.compile(r"\bamazon\b|\baws\b|亚马逊", re.I)),
    ("美联储", re.compile(r"(?<![a-z])fed(?![a-z])|federal reserve|\bfomc\b|\bpowell\b|美联储|鲍威尔", re.I)),
    ("比特币", re.compile(r"\bbitcoin\b|(?<![a-z])btc(?![a-z])|比特币", re.I)),
    ("以太坊", re.compile(r"\bethereum\b|(?<![a-z])eth(?![a-z])|以太坊", re.I)),
    ("币安", re.compile(r"\bbinance\b|币安", re.I)),
    ("量子计算", re.compile(r"quantum|量子", re.I)),
    ("AI芯片", re.compile(r"\bgpu\b|semiconductor|(?<![a-z])chips?(?![a-z])|芯片|半导体|算力", re.I)),
    ("特朗普", re.compile(r"\btrump\b|特朗普|川普", re.I)),
    ("关税贸易", re.compile(r"\btariffs?\b|trade war|关税|贸易战", re.I)),
    ("美股", re.compile(r"wall street|\bs&p\b|\bnasdaq\b|\bdow\b|u\.s\. stocks|美股|纳斯达克|标普", re.I)),
    ("黄金", re.compile(r"(?<![a-z])gold(?![a-z])|黄金|金价", re.I)),
    ("原油能源", re.compile(r"\bcrude\b|\bopec\b|(?<![a-z])oil(?![a-z])|原油|石油", re.I)),
    ("FDA医药", re.compile(r"\bfda\b|\bbiotech\b|\bpharma\b|clinical trial|医药|临床|抗癌|疫苗", re.I)),
    ("中国市场", re.compile(r"a股|港股|央行|人民币|出海|国产大模型", re.I)),
    ("华为", re.compile(r"\bhuawei\b|华为", re.I)),
    ("比亚迪", re.compile(r"\bbyd\b|比亚迪", re.I)),
    ("小米", re.compile(r"\bxiaomi\b|小米", re.I)),
    ("自动驾驶", re.compile(r"robotaxi|\bwaymo\b|\bfsd\b|self-driving|autonomous driving|自动驾驶|智驾", re.I)),
    ("机器人", re.compile(r"humanoid|robotics|(?<![a-z])robots?(?![a-z])|机器人|具身智能", re.I)),
    ("DeepSeek", re.compile(r"deepseek", re.I)),
    ("SpaceX太空", re.compile(r"\bspacex\b|\bnasa\b|星舰|航天|太空", re.I)),
    ("网络安全", re.compile(r"encryption|cryptography|zero-day|\bcve\b|ransomware|hack|breach|漏洞|密码学|攻击|安全风险", re.I)),
    ("任天堂", re.compile(r"\bnintendo\b|switch\s*2?|任天堂", re.I)),
    ("Steam游戏", re.compile(r"\bsteam\b|\bvalve\b|playstation|\bps5\b|\bxbox\b|主机游戏", re.I)),
    ("影音流媒体", re.compile(r"\bnetflix\b|\bdisney\b|box office|电影|票房|动画|流媒体", re.I)),
    ("GitHub开源", re.compile(r"\bgithub\b|\blinux\b|\bopen\s*source\b|开源", re.I)),
    ("NBA", re.compile(r"(?<![a-z])nba(?![a-z])|\blakers\b|\bwarriors\b|\bceltics\b|篮球", re.I)),
    ("足球英超", re.compile(r"premier league|champions league|\bfifa\b|英超|欧冠|足球", re.I)),
    ("F1赛车", re.compile(r"formula\s*1|(?<![a-z])f1(?![a-z])|verstappen|hamilton|ferrari|赛车", re.I)),
    ("睡眠健康", re.compile(r"\bsleep\b|longevity|nutrition|mental health|obesity|睡眠|抗衰|长寿|心理|减重|肥胖", re.I)),
]

_MARKET_SCOPE_RE = re.compile(
    r"股市|美股|港股|A股|股价|债市|国债|汇率|金价|黄金|原油|期货|降息|加息|通胀|美联储|央行|财报|营收|利润|估值|融资|上市|增持|减持|抛售|流出|流入|套现|市值|做空|创业板|科创50|恒指|恒科指|标普|纳斯达克|比特币|以太坊|加密|(?<![a-z])(?:stock|stocks|market|markets|etf|btc|bitcoin|eth|ethereum|fed|fomc|interest rate|rate cut|rate hike|earnings|revenue|ipo|funding|shares|futures|bond|yield|crude|oil price|gold price|wall street|nasdaq|s&p|dow|tariff|tariffs|crypto|valuation)(?![a-z])",
    re.I,
)
_NON_MARKET_PREFIX_RE = re.compile(r"^\s*(?:Show HN|Ask HN|Launch HN|Tell HN)\b", re.I)
_BULLISH_RE = re.compile(
    r"大涨|飙升|反弹|走高|创新高|获批|增持|抄底|利好|超预期|净流入|盈利大增|融资\d|股指期货上涨|涨超\d|拉升\d|(?<![a-z])(?:surge|surges|soar|soars|rally|rallies|rebound|rebounds|record high|inflow|inflows|beat estimates?|raises \$|boosts guidance|shares jump|shares rise|futures rise|futures climb|stocks rise|stocks climb)(?![a-z])",
    re.I,
)
_BEARISH_RE = re.compile(
    r"暴跌|大跌|收跌|续跌|抛售|退潮|崩盘|净流出|裁员|亏损|拖累|谈判破裂|失速|萎缩|下挫|滑坡|减持|缩减\d|(?<![a-z])(?:plunge|plunges|plummet|plummets|tumble|tumbles|selloff|sell-off|outflow|outflows|layoff|layoffs|slump|slumps|collapse|shares fall|shares drop)(?![a-z])",
    re.I,
)
_RISK_RE = re.compile(
    r"警告|警示|重大缺陷|安全漏洞|遭攻击|被盗|制裁|反垄断|起诉|监管收紧|内控缺陷|绯闻|危机|恐慌|停牌|(?<![a-z])(?:halted|warns|warning|critical flaw|vulnerability|hacked|exploit|sanctions?|lawsuit|antitrust|crisis|data breach)(?![a-z])",
    re.I,
)

_FLASH_WIRE_SOURCES = {
    "CNBC Top News", "CNBC Markets", "MarketWatch Top Stories", "Seeking Alpha Market News",
    "Investing.com Macro", "Hacker News Frontpage", "TechCrunch AI", "Solidot",
    "BBC World", "NPR News", "BBC中文", "ScienceDaily Top", "Phys.org Breaking",
    "The Block", "Cointelegraph", "PANews 中文", "深潮 TechFlow", "华尔街见闻", "V2EX 热门",
}


def enrich_entities_sentiment_and_radar(events: list[dict]) -> list[dict]:
    """Attach canonical entity tags, precision sentiment, strict flash/deep depth, and build Hot-Word Radar."""
    radar: dict[str, dict] = {}
    for ev in events:
        title_txt = f"{ev.get('title', '')} {ev.get('title_zh', '')}"
        text = f"{title_txt} {ev.get('impact_zh', '')}"
        ents: list[str] = []
        for label, pat in _ENTITY_RULES:
            if pat.search(text):
                ents.append(label)
                if len(ents) >= 4:
                    break
        ev["entities"] = ents

        # Strict flash vs deep depth (respect feed style; never mislabel wire flashes as deep!)
        src = ev.get("source", "")
        explicit_style = ev.get("feed_style")
        if explicit_style in ("flash", "deep"):
            ev["content_type"] = explicit_style
        elif src in _FLASH_WIRE_SOURCES:
            ev["content_type"] = "flash"
        else:
            ev["content_type"] = "deep"

        # Precision Sentiment: trust DeepSeek if provided; fallback ONLY on market/business-relevant events
        sent = ev.get("sentiment") or ""
        if _NON_MARKET_PREFIX_RE.search(ev.get("title", "")):
            sent = "neutral"
            ev["sentiment"] = sent
        elif sent not in ("bullish", "bearish", "risk", "neutral"):
            is_mkt = ev.get("category") in ("finance", "crypto") or bool(_MARKET_SCOPE_RE.search(text))
            if not is_mkt:
                sent = "risk" if _RISK_RE.search(title_txt) and ev.get("category") in ("world", "dev_sec") else "neutral"
            elif _RISK_RE.search(text):
                sent = "risk"
            else:
                b_hit = _BULLISH_RE.search(text)
                d_hit = _BEARISH_RE.search(text)
                if b_hit and d_hit:
                    # English "X rises after Y sell-off" states main direction BEFORE "after"; Chinese states result LATER
                    if ev.get("lang") == "en" and " after " in ev.get("title", "").lower():
                        sent = "bullish" if b_hit.start() < d_hit.start() else "bearish"
                    else:
                        sent = "bullish" if b_hit.start() > d_hit.start() else "bearish"
                elif d_hit:
                    sent = "bearish"
                elif b_hit:
                    sent = "bullish"
                else:
                    sent = "neutral"
            ev["sentiment"] = sent

        for ent in ents:
            slot = radar.setdefault(ent, {"name": ent, "count": 0, "score": 0.0, "bullish": 0, "bearish": 0, "risk": 0})
            slot["count"] += 1
            slot["score"] += float(ev.get("signal_score", 1.0))
            if sent in ("bullish", "bearish", "risk"):
                slot[sent] += 1

    top_radar = sorted(radar.values(), key=lambda x: (-x["count"], -x["score"]))[:12]
    for r in top_radar:
        r["score"] = round(r["score"], 1)
    return top_radar


def _make_og_cover_png(path: Path, width: int = 600, height: int = 315) -> None:
    """Write a crisp zero-dep 600x315 dark-navy brand OG cover PNG for WeChat/Feishu/X cards."""
    rows = bytearray()
    cx, cy = 118, height // 2
    for y in range(height):
        rows.append(0)  # PNG filter type 0
        fy = y / height
        for x in range(width):
            fx = x / width
            # Deep navy gradient background (#080d1a -> #132245)
            r = int(8 + 14 * fx + 8 * fy)
            g = int(13 + 22 * fx + 14 * fy)
            b = int(26 + 44 * fx + 22 * fy)
            # Glowing badge circle on the left
            dx, dy = x - cx, y - cy
            d2 = dx * dx + dy * dy
            if d2 < 5400:
                blend = max(0.0, 1.0 - d2 / 5400.0)
                r = min(255, int(r + 48 * blend))
                g = min(255, int(g + 165 * blend))
                b = min(255, int(b + 220 * blend))
            # Crisp stylized signal bars on the right
            if 220 <= x <= 545:
                if (96 <= y <= 116 and x <= 480) or (142 <= y <= 156 and x <= 525) or (176 <= y <= 190 and x <= 445) or (210 <= y <= 224 and x <= 390):
                    if y <= 116:
                        r, g, b = 56, 189, 248
                    else:
                        r, g, b = 148, 178, 218
            rows.extend((r, g, b))

    def chunk(ctype: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(rows), 6)) + chunk(b"IEND", b"")
    path.write_bytes(png)


def write_pwa_app_bundle(
    app_dir: Path,
    payload: dict,
    html_standalone: str,
    keep_days: int = 7,
) -> list[str]:
    """Write standalone PWA App + decoupled JSON + 7-day rolling archive + OG PNG + RSS."""
    app_dir.mkdir(parents=True, exist_ok=True)
    data_dir = app_dir / "data"
    arch_dir = data_dir / "archive"
    arch_dir.mkdir(parents=True, exist_ok=True)

    today_str = datetime.now().strftime("%Y-%m-%d")
    (arch_dir / f"{today_str}.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )

    arch_files = sorted(arch_dir.glob("????-??-??.json"), reverse=True)
    for old in arch_files[keep_days:]:
        old.unlink(missing_ok=True)
    dates = [f.stem for f in arch_files[:keep_days]]

    payload_with_dates = dict(payload)
    payload_with_dates["archive_dates"] = dates
    (data_dir / "dates.json").write_text(json.dumps(dates, ensure_ascii=False), encoding="utf-8")
    (data_dir / "latest.json").write_text(
        json.dumps(payload_with_dates, ensure_ascii=False), encoding="utf-8"
    )

    (app_dir / "manifest.json").write_text(
        json.dumps(_PWA_MANIFEST, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (app_dir / "icon.svg").write_text(_PWA_ICON_SVG, encoding="utf-8")
    _make_og_cover_png(app_dir / "og-cover.png")
    (app_dir / "sw.js").write_text(_PWA_SW_JS, encoding="utf-8")
    (app_dir / "index.html").write_text(html_standalone, encoding="utf-8")
    write_rss_xml(app_dir / "rss.xml", payload_with_dates, site_url="https://signal-brief-e8i.pages.dev/")
    for ch_id, ch_lbl in _CHANNEL_RSS_META.items():
        write_rss_xml(
            app_dir / f"rss-{ch_id}.xml",
            payload_with_dates,
            site_url="https://signal-brief-e8i.pages.dev/",
            category=ch_id,
            channel_label=ch_lbl,
        )
    write_podcast_xml(app_dir / "podcast.xml", payload_with_dates, site_url="https://signal-brief-e8i.pages.dev/")
    return dates
