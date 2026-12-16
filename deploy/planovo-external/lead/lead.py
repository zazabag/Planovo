"""Приём заявок с сайта planovo.pro и переписка с клиентами через Telegram-бота.

Две части в одном процессе, только стандартная библиотека Python:

1. HTTP: POST /lead принимает заявку с формы сайта (JSON) и отправляет её в рабочую
   группу Telegram. Слушает только 127.0.0.1 — снаружи доступ идёт через Caddy.
2. Бот: забирает сообщения через getUpdates. Сообщение человека боту в личку
   пересылается в рабочую группу; ответ в группе (reply на это сообщение) бот
   отправляет человеку обратно. Сообщения из любых других групп игнорируются.

Настройки — переменные окружения:
  PLANOVO_LEAD_BOT_TOKEN  токен бота
  PLANOVO_LEAD_CHAT_ID    номер рабочей группы (отрицательное число)
  PLANOVO_LEAD_PORT       порт HTTP, по умолчанию 18090
  PLANOVO_LEAD_STATE      файл связей «сообщение в группе → человек»,
                          по умолчанию /state/threads.json
"""

import hmac
import json
import os
import re
import secrets
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

TOKEN = os.environ.get("PLANOVO_LEAD_BOT_TOKEN", "")
CHAT_ID = int(os.environ.get("PLANOVO_LEAD_CHAT_ID", "0") or 0)
PORT = int(os.environ.get("PLANOVO_LEAD_PORT", "18090"))
STATE_FILE = os.environ.get("PLANOVO_LEAD_STATE", "/state/threads.json")
API = f"https://api.telegram.org/bot{TOKEN}/"

MAX_FIELD = {"name": 120, "organization": 200, "contact": 200, "message": 3000, "page": 300}
RATE_WINDOW = 600  # секунд
RATE_LIMIT = 5  # заявок с одного адреса за окно

GREETING = (
    "Здравствуйте! Это Планово — система расписания для учебных заведений.\n\n"
    "Напишите сюда ваш вопрос или коротко расскажите, как у вас устроено расписание. "
    "Ответим здесь же, в тот же день."
)
ACK = "Спасибо, сообщение получили. Ответим здесь же."


def log(*parts):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *parts, flush=True)


def tg(method, payload, timeout=40):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(API + method, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = json.loads(resp.read().decode())
    if not body.get("ok"):
        raise RuntimeError(f"{method}: {body.get('description')}")
    return body["result"]


# --- связи «сообщение в группе → человек» -----------------------------------

_state_lock = threading.Lock()


def load_threads():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_threads(threads):
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(threads, f)
    os.replace(tmp, STATE_FILE)


THREADS = load_threads()


def remember(group_message_id, user_chat_id):
    with _state_lock:
        THREADS[str(group_message_id)] = user_chat_id
        if len(THREADS) > 20000:
            for key in sorted(THREADS, key=int)[:5000]:
                THREADS.pop(key, None)
        save_threads(THREADS)


def recall(group_message_id):
    with _state_lock:
        return THREADS.get(str(group_message_id))


# --- заявки с сайта ---------------------------------------------------------

# Однопроцессный обработчик. Перезапуск сбрасывает временные отметки.
_lock = threading.Lock()
_key = secrets.token_bytes(32)
_hits = {}
_tickets = {}
_submissions = {}
ORIGINS = {"https://planovo.pro", "https://www.planovo.pro"}
WAIT = 1.5
LIFETIME = 15 * 60
MAX_KEYS = 4096
UTM = ("utm_source", "utm_medium", "utm_campaign")
FOLLOWUP = re.compile(
    r"(?:могу не ответить если что пишите в|если не отвечу напишите мне в) "
    r"(?:whatsapp|ватсапп?|вотсапп?)"
)


def tag(value):
    return hmac.digest(_key, value.encode(), "sha256").hex()[:24]


def prune(table, now):
    for key, entry in list(table.items()):
        if entry[0] <= now:
            del table[key]


def allowed(key, limit):
    now = time.monotonic()
    with _lock:
        expiry, count = _hits.get(key, (0, 0))
        if now >= expiry:
            if len(_hits) >= MAX_KEYS:
                prune(_hits, now)
                if len(_hits) >= MAX_KEYS:
                    return False
            expiry, count = now + RATE_WINDOW, 0
        if count >= limit:
            return False
        _hits[key] = (expiry, count + 1)
        return True


def issue(client):
    now = time.monotonic()
    with _lock:
        prune(_tickets, now)
        if len(_tickets) >= MAX_KEYS:
            return None
        token = secrets.token_urlsafe(24)
        _tickets[token] = (now + LIFETIME, now + WAIT, client)
        return token


def consume(token, client):
    if not isinstance(token, str):
        return False
    with _lock:
        ticket = _tickets.pop(token, None)
    return bool(ticket and ticket[2] == client and ticket[1] <= time.monotonic() < ticket[0])


def source_info(raw):
    # Не сохраняем произвольные URL, запросы, пути перехода и идентификаторы кликов.
    info = {}
    try:
        ref = urlsplit(str(raw.get("referrer", "")))
        host = ref.hostname or ""
        if (ref.scheme in ("https", "http") and re.fullmatch(r"[a-z0-9.-]{1,120}", host)
                and not re.fullmatch(r"[0-9.]+", host)
                and host not in ("planovo.pro", "www.planovo.pro")):
            info["referrer"] = host
    except ValueError:
        pass
    for field in UTM:
        value = raw.get(field)
        if isinstance(value, str) and re.fullmatch(r"[\w .-]{1,64}", value) and not re.search(r"\d{7}", value):
            info[field] = value.strip()
    return info


def clean(value, limit):
    if not isinstance(value, str):
        return ""
    return " ".join(value.encode("utf-8", "replace").decode().split())[:limit]


def needs_details(form):
    if form["organization"] or not any(c.isdigit() for c in form["message"]):
        return False
    words = " ".join(re.findall(r"[a-zа-яё]+", form["message"].lower()))
    return bool(FOLLOWUP.fullmatch(words))


def lead_text(form, source, request_id):
    lines = ["Заявка с сайта planovo.pro", "", f"Имя: {form['name']}"]
    if form["organization"]:
        lines.append(f"Учреждение: {form['organization']}")
    lines.append(f"Контакт: {form['contact']}")
    if form["message"]:
        message_idx = len(lines) + 1
        lines += ["", form["message"]]
    lines += ["", f"Страница: {form['page']}",
              "Переход: " + source.get("referrer", "источник не передан")]
    lines.extend(f"{k}: {source[k]}" for k in UTM if source.get(k))
    lines.append("Заявка № " + request_id)
    # Сохраняем номер и атрибуцию даже для длинных комментариев.
    text = "\n".join(lines)
    excess = len(text.encode("utf-16-le")) // 2 - 4096
    if excess > 0 and form["message"]:
        lines[message_idx] = form["message"][:max(0, len(form["message"]) - excess - 1)] + "…"
    return "\n".join(lines)


class Handler(BaseHTTPRequestHandler):
    server_version = "planovo-lead"

    def log_message(self, fmt, *args):
        pass

    def reply(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def client_tag(self):
        # Caddy — единственный доверенный прокси, последний адрес задаёт он.
        peer = self.client_address[0]
        if peer in ("127.0.0.1", "::1"):
            peer = self.headers.get("X-Forwarded-For", peer).rsplit(",", 1)[-1].strip()
        return tag("ip:" + peer)

    def do_GET(self):
        if self.path == "/lead/health":
            return self.reply(200, {"ok": True})
        if self.path != "/lead/challenge":
            return self.reply(404, {"ok": False})
        client = self.client_tag()
        if (self.headers.get("X-Planovo-Form") != "1" or
                self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin"):
            return self.reply(403, {"ok": False})
        ticket = issue(client) if allowed("get:" + client, 40) else None
        if not ticket:
            return self.reply(429, {"ok": False})
        self.reply(200, {"token": ticket, "wait": int(WAIT * 1000)})

    def do_POST(self):
        if self.path.rstrip("/") != "/lead":
            return self.reply(404, {"ok": False})
        client = self.client_tag()
        if not allowed("attempt:" + client, 60):
            return self.reply(429, {"ok": False, "error": "rate"})
        request_id = secrets.token_hex(6)
        source = {}

        def finish(code, result):
            event = dict(event="lead", utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                         id=request_id, network=client, result=result,
                         browser=tag("ua:" + self.headers.get("User-Agent", "")), **source)
            print(json.dumps(event, ensure_ascii=False), flush=True)
            return self.reply(code, {"ok": code == 200, "id": request_id,
                                     **({"error": result} if code != 200 else {})})

        origin = self.headers.get("Origin")
        if origin not in ORIGINS or self.headers.get_content_type() != "application/json":
            return finish(403, "origin")
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if not 0 < length <= 20000:
            return finish(400, "size")
        try:
            raw = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, RecursionError):
            return finish(400, "json")
        if not isinstance(raw, dict):
            return finish(400, "json")
        if raw.get("website"):
            return finish(200, "trap")
        source.update(source_info(raw))
        if not consume(raw.get("ticket"), client):
            return finish(403, "ticket")
        form = {key: clean(raw.get(key), limit) for key, limit in MAX_FIELD.items()}
        anchor = form["page"]
        form["page"] = origin + "/" + (anchor if re.fullmatch(r"#[a-z-]{1,40}", anchor) else "")
        source["page"] = form["page"]
        if not form["name"] or not form["contact"] or raw.get("consent") is not True:
            return finish(400, "required")
        if needs_details(form):
            return finish(422, "details")
        if not allowed("post:" + client, RATE_LIMIT):
            return finish(429, "rate")
        contact = form["contact"].casefold()
        if "@" not in contact:
            contact = re.sub(r"\D", "", contact) or contact
        key = tag(json.dumps([contact, form["name"].casefold(), form["organization"].casefold(),
                              form["message"].casefold()]))
        now = time.monotonic()
        with _lock:
            prune(_submissions, now)
            if key in _submissions:
                result = "duplicate" if _submissions[key][1] else "pending"
            elif len(_submissions) >= MAX_KEYS:
                result = "busy"
            else:
                result = None
                _submissions[key] = (now + RATE_WINDOW, False)
        if result:
            return finish(200 if result == "duplicate" else 409, result)
        try:
            tg("sendMessage", {"chat_id": CHAT_ID, "text": lead_text(form, source, request_id),
                               "disable_web_page_preview": True}, timeout=9)
        except Exception:
            with _lock:
                _submissions.pop(key, None)
            return finish(502, "send")
        with _lock:
            _submissions[key] = (time.monotonic() + RATE_WINDOW, True)
        return finish(200, "sent")


# --- переписка через бота ---------------------------------------------------

def who(user):
    name = " ".join(x for x in [user.get("first_name"), user.get("last_name")] if x) or "без имени"
    if user.get("username"):
        name += f" (@{user['username']})"
    return name


def handle_private(msg):
    chat_id = msg["chat"]["id"]
    text = msg.get("text") or ""
    if text.startswith("/start"):
        tg("sendMessage", {"chat_id": chat_id, "text": GREETING})
        source = text.partition(" ")[2] or "без метки"
        sent = tg("sendMessage", {"chat_id": CHAT_ID, "text": f"Новый собеседник в боте: {who(msg['from'])}\nОткуда: {source}"})
        remember(sent["message_id"], chat_id)
        return
    header = tg("sendMessage", {"chat_id": CHAT_ID, "text": f"Сообщение в боте от {who(msg['from'])}. Ответьте реплаем — бот перешлёт."})
    remember(header["message_id"], chat_id)
    copied = tg("copyMessage", {"chat_id": CHAT_ID, "from_chat_id": chat_id, "message_id": msg["message_id"]})
    remember(copied["message_id"], chat_id)
    tg("sendMessage", {"chat_id": chat_id, "text": ACK})


def handle_group(msg):
    target = msg.get("reply_to_message")
    if not target or msg.get("from", {}).get("is_bot"):
        return
    user_chat = recall(target["message_id"])
    if not user_chat:
        return
    try:
        tg("copyMessage", {"chat_id": user_chat, "from_chat_id": CHAT_ID, "message_id": msg["message_id"]})
        remember(msg["message_id"], user_chat)
    except Exception as exc:  # noqa: BLE001
        log("reply failed:", exc)
        tg("sendMessage", {"chat_id": CHAT_ID, "reply_to_message_id": msg["message_id"], "text": "Не удалось доставить ответ: человек, возможно, остановил бота."})


def poll():
    offset = None
    while True:
        try:
            payload = {"timeout": 30, "allowed_updates": ["message"]}
            if offset is not None:
                payload["offset"] = offset
            updates = tg("getUpdates", payload, timeout=40)
        except Exception as exc:  # noqa: BLE001
            log("poll failed:", exc)
            time.sleep(5)
            continue
        for upd in updates:
            offset = upd["update_id"] + 1
            msg = upd.get("message")
            if not msg:
                continue
            try:
                if msg["chat"]["type"] == "private":
                    handle_private(msg)
                elif msg["chat"]["id"] == CHAT_ID:
                    handle_group(msg)
            except Exception as exc:  # noqa: BLE001
                log("update failed:", exc)


def main():
    if not TOKEN or not CHAT_ID:
        sys.exit("PLANOVO_LEAD_BOT_TOKEN и PLANOVO_LEAD_CHAT_ID обязательны")
    os.makedirs(os.path.dirname(STATE_FILE) or ".", exist_ok=True)
    threading.Thread(target=poll, daemon=True).start()
    log(f"listening on 127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
