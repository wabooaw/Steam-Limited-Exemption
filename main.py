import json
import os
from datetime import datetime
from urllib.parse import urlencode
import requests
from bs4 import BeautifulSoup

# 從環境變數讀取 Discord Webhook URL（切勿直接把網址寫死在公開程式碼中）
DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL", "")
HISTORY_FILE = "seen_ids.json"


def load_seen_ids() -> set:
    if not os.path.exists(HISTORY_FILE):
        return set()
    with open(HISTORY_FILE, "r", encoding="utf-8") as f:
        return set(json.load(f))


def save_seen_ids(seen_ids: set):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(list(seen_ids)), f, ensure_ascii=False, indent=2)


def fetch_steam_free_to_keep(cc: str = "tw", lang: str = "tchinese"):
    params = {
        "maxprice": "free",
        "specials": "1",
        "category1": "998",  # 僅限遊戲本體
        "ndl": "1",
        "cc": cc,
        "l": lang,
    }
    url = f"https://store.steampowered.com/search/?{urlencode(params)}"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        "Cookie": f"Steam_Language={lang}; wants_mature_content=1; birthtime=631152001; lastagecheckage=1-0-1990",
    }

    resp = requests.get(url, headers=headers, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    results = []
    for row in soup.select("a.search_result_row"):
        discount_el = row.select_one(".discount_pct")
        if not discount_el or discount_el.get_text(strip=True) != "-100%":
            continue

        app_id = row.get("data-ds-appid") or row.get("data-ds-packageid") or ""
        if not app_id:
            continue

        title_el = row.select_one(".title")
        orig_el = row.select_one(".discount_original_price")
        results.append({
            "id": str(app_id),
            "title": title_el.get_text(strip=True) if title_el else "未知名稱",
            "original_price": orig_el.get_text(strip=True) if orig_el else "未知",
            "url": row.get("href", "").split("?")[0],
        })
    return results


def send_discord_notification(new_items: list):
    if not DISCORD_WEBHOOK_URL:
        raise ValueError("尚未設定環境變數 DISCORD_WEBHOOK_URL")

    embeds = []
    for item in new_items[:10]:  # Discord 單則訊息最多支援 10 個 embeds
        embeds.append({
            "title": f"🎁 {item['title']}",
            "url": item["url"],
            "description": f"原價：**{item['original_price']}** → **限時免費 (-100%)**\n[點此前往 Steam 領取]({item['url']})",
            "color": 5763719,  # 綠色
        })

    payload = {
        "username": "Steam 限免特報員",
        "content": f"發現 **{len(new_items)}** 款新的 Steam 限時免費遊戲！",
        "embeds": embeds,
    }
    resp = requests.post(DISCORD_WEBHOOK_URL, json=payload, timeout=15)
    resp.raise_for_status()


def main():
    seen_ids = load_seen_ids()
    current_items = fetch_steam_free_to_keep()
    new_items = [item for item in current_items if item["id"] not in seen_ids]

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if not new_items:
        print(f"[{now_str}] 目前沒有新的限時免費遊戲。")
        return

    print(f"[{now_str}] 發現 {len(new_items)} 款新限免，準備發送推播...")
    send_discord_notification(new_items)

    # 推播成功後更新已通知清單
    for item in new_items:
        seen_ids.add(item["id"])
    save_seen_ids(seen_ids)
    print("推播完成並已更新紀錄。")


if __name__ == "__main__":
    main()
