"""
search_utils.py — 全站搜尋的結果整理邏輯
=========================================
從 routers/pages.py 的 /api/v1/search 呼叫。
這裡只處理「資料 → 搜尋結果」的轉換，不碰資料庫，方便單獨測試。

主要處理的問題：
1. 很多欄位存的是 JSON 清單（活動、文章、特色介紹、導覽列…），
   必須先解析、只取出文字，摘要才不會出現 [{"title": ...}] 這類原始資料。
2. 摘要要擷取「關鍵字附近」的文字，而不是欄位的前 60 個字。
3. 連結要用「前台實際網址」，不能直接用後台的頁面 slug（例如 events → /event）。
4. 導覽列、分類用父頁面等內部頁面不應出現在搜尋結果。
"""

import html
import json
import re
import urllib.parse

# 後台頁面 slug → 前台網址
# 只列出「前台真的有顯示」的頁面；不在這裡的頁面（layout、search、about、courses、
# 以及前台沒有在讀的 about-emba）都不會出現在搜尋結果。
#   slug：(前台網址, 中文名稱, 英文名稱)；名稱沿用前台導覽列的用詞
PAGE_ROUTES = {
    "home":             ("/",             "首頁",            "Home"),
    "about-aalto-emba": ("/about-emba",   "關於 Aalto EMBA", "About Aalto EMBA"),  # 前台 AboutAaltoEMBA 讀的是 about-aalto-emba
    "about-aalto":      ("/about-aalto",  "關於 Aalto",      "About Aalto University"),
    "about-ncu":        ("/about-ncu",    "關於中央大學",    "About NCU"),
    "learning":         ("/learning",     "學習資訊",        "Learning Info"),
    "alumni":           ("/all-alumni",   "校友分享",        "Alumni Stories"),
    "events":           ("/event",        "活動訊息",        "Events"),
    "admission":        ("/information",  "招生資訊",        "Admission"),
    "degree":           ("/degree",       "修業與學位",      "Degree & Certification"),
    "contact":          ("/contact",      "聯絡方式",        "Contact"),
}

# 清單項目中「不是給人看的文字」的欄位（網址、圖片、開關、類型代碼…）
_NON_TEXT_KEY = re.compile(r"(url|link|image|img|file|yt|icon|logo|type|is_active|^_)", re.I)
_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")

MAX_RESULTS = 8
MAX_ITEM_RESULTS = 5      # 單篇活動 / 文章 / 校友最多佔 5 筆，保留位置給頁面結果
SNIPPET_LEN = 60
# 單篇內容的摘要優先從這些欄位擷取（作者、日期等放最後）
_BODY_KEYS = ("summary", "desc", "content", "subtitle", "text")

LABELS = {
    "zh-TW": {"page": "頁面", "event": "活動消息", "article": "最新文章", "alumni": "校友分享"},
    "en-US": {"page": "Page", "event": "Event", "article": "Article", "alumni": "Alumni"},
}


def clean_text(value) -> str:
    """去掉 HTML 標籤、解碼 &nbsp; 這類 HTML 實體，並把連續空白（含換行）合併成一個空格"""
    if not isinstance(value, str):
        return ""
    text = _TAG.sub(" ", value)
    text = html.unescape(text)
    return _SPACE.sub(" ", text).strip()


def _looks_like_url(s: str) -> bool:
    return s.startswith(("http://", "https://", "/uploads/", "/")) and " " not in s


def extract_text(value) -> str:
    """從任意 JSON 結構中取出給人看的文字（遞迴處理巢狀清單，例如課程、子選單）"""
    parts = []

    def walk(v, key=""):
        if key and _NON_TEXT_KEY.search(key):
            return
        if isinstance(v, str):
            t = clean_text(v)
            if t and not _looks_like_url(t):
                parts.append(t)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(x, k)

    walk(value)
    return " ".join(parts)


def make_snippet(text: str, keyword: str) -> str:
    """擷取關鍵字前後的文字當摘要（關鍵字前留約 20 字）"""
    if not text:
        return ""
    pos = text.lower().find(keyword.lower())
    if pos < 0:
        pos = 0
    start = max(0, pos - 20)
    end = start + SNIPPET_LEN
    snippet = text[start:end].strip()
    if start > 0:
        snippet = "..." + snippet
    if end < len(text):
        snippet = snippet + "..."
    return snippet


def _parse_json_list(raw: str):
    """欄位值是 JSON 清單就回傳 list，否則回傳 None"""
    s = (raw or "").strip()
    if not s.startswith("["):
        return None
    try:
        data = json.loads(s)
    except (ValueError, TypeError):
        return None
    return data if isinstance(data, list) else None


def _localize(path: str, locale: str) -> str:
    """英文版網址加上 /en 前綴（外部網址不處理）"""
    if locale != "en-US" or not path.startswith("/"):
        return path
    return "/en" if path == "/" else f"/en{path}"


def build_search_hits(rows, keyword: str, locale: str = "zh-TW"):
    """
    rows：可迭代的 dict，每筆包含
        page_slug, section_active, field_key, field_type, field_value
    （呼叫端應已依頁面 / 區塊 / 欄位的顯示順序排序，並只給目前語系的欄位）
    回傳：[{title, type, url, snippet}, ...]，最多 MAX_RESULTS 筆
    """
    kw = (keyword or "").strip().lower()
    if not kw:
        return []
    labels = LABELS.get(locale, LABELS["zh-TW"])

    item_hits = []     # 單篇活動 / 文章 / 校友
    page_hits = {}     # url → 頁面結果（同一頁只出現一次）

    def add_page_hit(slug, text):
        route, zh_name, en_name = PAGE_ROUTES[slug]
        url = _localize(route, locale)
        if url not in page_hits:
            page_hits[url] = {"title": en_name if locale == "en-US" else zh_name,
                              "type": labels["page"], "url": url,
                              "snippet": make_snippet(text, kw)}

    for r in rows:
        slug = r["page_slug"]
        if slug not in PAGE_ROUTES or not r.get("section_active", True):
            continue
        raw = r.get("field_value") or ""
        key = r.get("field_key") or ""
        ftype = (r.get("field_type") or "").lower()
        page_title = PAGE_ROUTES[slug][2 if locale == "en-US" else 1]

        items = _parse_json_list(raw)

        # ── 單篇內容：活動、最新文章、校友分享 ──
        if items is not None and key in ("event_list", "article_list", "alumni_list"):
            for i, item in enumerate(items):
                if not isinstance(item, dict) or item.get("is_active") is False:
                    continue
                text = extract_text(item)
                if kw not in text.lower():
                    continue
                title = clean_text(item.get("title", "")) or page_title
                if key == "event_list":
                    hit_type, url = labels["event"], _localize(f"/eventlist-2?index={i}", locale)
                elif key == "article_list":
                    ext = (item.get("link_url") or "").strip()
                    hit_type, url = labels["article"], ext or _localize(f"/article?index={i}", locale)
                else:
                    ext = (item.get("link") or "").strip()
                    hit_type, url = labels["alumni"], ext or _localize("/all-alumni", locale)
                if any(h["url"] == url for h in item_hits):
                    continue
                # 摘要：先找內文類欄位，標題本身含關鍵字時就從內文開頭擷取；否則擷取關鍵字附近
                body = extract_text([item.get(k) for k in _BODY_KEYS if item.get(k)])
                if kw not in body.lower():
                    rest = extract_text({k: v for k, v in item.items() if k != "title" and k not in _BODY_KEYS})
                    if kw in rest.lower() or not body:
                        body = rest
                item_hits.append({"title": title, "type": hit_type, "url": url,
                                  "snippet": make_snippet(body, kw if kw in body.lower() else "")})
            continue

        # ── 其他 JSON 清單（特色介紹、修業規定、招生資訊卡片…）→ 歸到所在頁面 ──
        if items is not None:
            for item in items:
                if isinstance(item, dict) and item.get("is_active") is False:
                    continue
                text = extract_text(item)
                if kw in text.lower():
                    add_page_hit(slug, text)
                    break
            continue

        # ── 一般文字欄位 ──
        if ftype in ("image", "boolean") or _NON_TEXT_KEY.search(key):
            continue
        text = clean_text(raw)
        if not text or text in ("true", "false") or _looks_like_url(text):
            continue
        if kw in text.lower():
            add_page_hit(slug, text)

    pages_list = list(page_hits.values())
    items = item_hits[:max(MAX_ITEM_RESULTS, MAX_RESULTS - len(pages_list))]
    return (items + pages_list)[:MAX_RESULTS]
