from __future__ import annotations

import json
import os
import urllib.request
import urllib.error

# 通知はすべて NotificationAPI（VPS の notification-api）経由で送る。
# API に届かない（202 以外・つながらない）ときだけ、LINE に直接送る（予備の道）。
LINE_NOTIFY_ENABLED = os.getenv("LINE_NOTIFY_ENABLED", "0").strip() == "1"

# NotificationAPI
NOTIFICATION_BASE_URL = os.getenv("NOTIFICATION_BASE_URL", "https://telcation.com/notification").strip().rstrip("/")
NOTIFICATION_API_KEY = os.getenv("NOTIFICATION_API_KEY", "").strip()
NOTIFY_LINE_TARGETS = os.getenv("NOTIFY_LINE_TARGETS", "group").strip()

# 予備の道（API 不通のときだけ使う）
LINE_CHANNEL_ACCESS_TOKEN = os.getenv("LINE_CHANNEL_ACCESS_TOKEN", "").strip()
LINE_NOTIFY_TO = os.getenv("LINE_NOTIFY_TO", "").strip()

FALLBACK_PREFIX = "（API 不通のため直接送信）"


def _api_notify(text: str) -> bool:
    """NotificationAPI に送る。202 で受け付けられたら True。"""
    if not NOTIFICATION_API_KEY:
        print("[NOTIFY] NOTIFICATION_API_KEY is not set", flush=True)
        return False

    targets = [t.strip() for t in NOTIFY_LINE_TARGETS.split(",") if t.strip()]
    payload = {"message": text, "line": True, "email": False}
    if targets:
        payload["line_targets"] = targets

    req = urllib.request.Request(
        f"{NOTIFICATION_BASE_URL}/api/notify",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-API-Key": NOTIFICATION_API_KEY},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status == 202:
                return True
            print(f"[NOTIFY] API status={resp.status}", flush=True)
    except urllib.error.HTTPError as e:
        print(f"[NOTIFY] API HTTPError {e.code}: {e.reason}", flush=True)
    except Exception as e:
        print(f"[NOTIFY] API exception: {e}", flush=True)
    return False


def _line_push_direct(text: str) -> None:
    """予備の道：LINE Messaging API に直接 push。失敗しても例外は飲み込む。"""
    if not LINE_CHANNEL_ACCESS_TOKEN or not LINE_NOTIFY_TO:
        print("[LINE] fallback not configured", flush=True)
        return

    tos = [t.strip() for t in LINE_NOTIFY_TO.split(",") if t.strip()]
    url = "https://api.line.me/v2/bot/message/push"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {LINE_CHANNEL_ACCESS_TOKEN}",
    }

    for to in tos:
        body = {
            "to": to,
            "messages": [{"type": "text", "text": FALLBACK_PREFIX + text}],
        }
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                if getattr(resp, "status", 200) >= 300:
                    print(f"[LINE] push failed status={resp.status}", flush=True)
        except urllib.error.HTTPError as e:
            print(f"[LINE] HTTPError {e.code}: {e.reason}", flush=True)
        except Exception as e:
            print(f"[LINE] push exception: {e}", flush=True)


def _notify(text: str) -> None:
    if not LINE_NOTIFY_ENABLED:
        return
    if _api_notify(text):
        return
    _line_push_direct(text)


def notify_api_error(error: Exception) -> None:
    """APIの取得・パース失敗を通知する（エンドポイント変更など）。"""
    text = "\n".join([
        "【気象庁API異常】",
        "weather-warning: データ取得に失敗しました。",
        "APIのエンドポイントや構造が変更された可能性があります。",
        f"エラー: {str(error)[:200]}",
    ])
    _notify(text)


def notify_unknown_codes(unknown_codes: list[str]) -> None:
    """不明コードが含まれている場合に通知する（コード体系変更など）。"""
    text = "\n".join([
        "【気象庁API異常】",
        "weather-warning: 不明な警報コードを受信しました。",
        "WARNING_NAMES の更新が必要な可能性があります。",
        f"不明コード: {', '.join(unknown_codes)}",
    ])
    _notify(text)

