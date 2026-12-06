#!/usr/bin/env python3
"""Scrape public Padlet board sections and wishes into data/tools.json."""

from datetime import datetime, timezone
from html import unescape
import json
import os
import re
from urllib.parse import parse_qs, urlparse
from playwright.sync_api import sync_playwright

BOARD_URL = os.environ.get("PADLET_URL", "https://padlet.com/clongwh/puti_ai_tools")
OUTPUT_PATH = os.environ.get("OUTPUT_PATH", "data/tools.json")

TAG_RE = re.compile(r"<[^>]+>")
URL_RE = re.compile(r"https?://[^\s\"'<>()]+")


def strip_html(html_str: str) -> str:
    if not html_str:
        return ""
    text = re.sub(r"<br\s*/?>", "\n", html_str, flags=re.IGNORECASE)
    text = re.sub(r"</p\s*>", "\n", text, flags=re.IGNORECASE)
    text = TAG_RE.sub("", text)
    text = unescape(text)
    lines = [line.strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def extract_links(body_html: str, attachment: str) -> list[str]:
    links: list[str] = []
    seen: set[str] = set()

    def add(url: str):
        u = url.strip().rstrip(".,;)")
        if u and u not in seen:
            seen.add(u)
            links.append(u)

    if attachment and "padletusercontent.com" not in attachment:
        add(attachment)

    if body_html:
        for href in re.findall(r'href=["\'](https?://[^"\']+)["\']', body_html):
            add(href)
        for u in URL_RE.findall(strip_html(body_html)):
            add(u)

    return links


def fetch_board(board_url: str) -> dict:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            locale="zh-TW",
        )
        page = context.new_page()

        sections_data = None
        wishes_base_url = None
        wishes_by_id: dict[str, dict] = {}

        def on_response(resp):
            nonlocal sections_data, wishes_base_url
            u = resp.url
            if "/api/5/wall_sections" in u and resp.status == 200:
                try:
                    sections_data = resp.json()
                except Exception:
                    pass
            elif "/api/10/wishes" in u and resp.status == 200:
                if not wishes_base_url:
                    wishes_base_url = u
                try:
                    data = resp.json()
                    for item in data.get("data", []):
                        wishes_by_id[str(item["id"])] = item
                except Exception:
                    pass

        page.on("response", on_response)
        page.goto(board_url, wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(3000)

        if wishes_base_url:
            parsed = urlparse(wishes_base_url)
            qs = parse_qs(parsed.query)
            wall_hashid = qs.get("wall_hashid", [""])[0]
            v_param = qs.get("v", [""])[0]

            next_cursor = ""
            for _ in range(100):
                api_url = (
                    f"https://padlet.com/api/10/wishes"
                    f"?wall_hashid={wall_hashid}&page_start={next_cursor}&v={v_param}"
                )
                res = page.evaluate(
                    """async (url) => {
                        const r = await fetch(url, { credentials: 'include' });
                        return await r.json();
                    }""",
                    api_url,
                )
                for item in res.get("data", []):
                    wishes_by_id[str(item["id"])] = item
                next_cursor = (res.get("meta") or {}).get("next")
                if not next_cursor:
                    break

        board_title = page.title().replace(" - Padlet", "").strip()
        browser.close()

    raw_sections = (sections_data or {}).get("data", [])
    raw_sections.sort(key=lambda s: s.get("attributes", {}).get("sort_index", 0))

    sections_map: dict[str, dict] = {}
    ordered_sections: list[dict] = []
    for s in raw_sections:
        attrs = s.get("attributes", {})
        sec_id = str(s.get("id"))
        sec_obj = {
            "id": sec_id,
            "title": attrs.get("title") or "未分類",
            "items": [],
        }
        sections_map[sec_id] = sec_obj
        ordered_sections.append(sec_obj)

    uncategorized = {"id": "uncategorized", "title": "未分類", "items": []}

    for w in wishes_by_id.values():
        attrs = w.get("attributes", {})
        if not attrs.get("published", True):
            continue
        sec_id = str(attrs.get("wall_section_id") or "")
        body_html = attrs.get("body") or ""
        attachment = attrs.get("attachment") or ""
        links = extract_links(body_html, attachment)
        item = {
            "id": str(w.get("id")),
            "title": (attrs.get("subject") or attrs.get("headline") or "").strip() or "(無標題)",
            "description": strip_html(body_html),
            "links": links,
            "permalink": attrs.get("permalink") or "",
            "created_at": attrs.get("created_at") or "",
            "updated_at": attrs.get("updated_at") or "",
        }
        target = sections_map.get(sec_id, uncategorized)
        target["items"].append(item)

    if uncategorized["items"]:
        ordered_sections.append(uncategorized)

    for sec in ordered_sections:
        sec["items"].sort(key=lambda x: x.get("updated_at", ""), reverse=True)

    ordered_sections = [sec for sec in ordered_sections if sec["items"]]

    return {
        "title": board_title or "Puti-AI 教學工具庫 (Teaching Tools Hub)",
        "board_url": board_url,
        "backed_up_at": datetime.now(timezone.utc).isoformat(),
        "total_sections": len(ordered_sections),
        "total_items": sum(len(s["items"]) for s in ordered_sections),
        "sections": ordered_sections,
    }


def main():
    os.makedirs(os.path.dirname(OUTPUT_PATH) or ".", exist_ok=True)
    data = fetch_board(BOARD_URL)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"Saved {data['total_items']} items across {data['total_sections']} sections to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
