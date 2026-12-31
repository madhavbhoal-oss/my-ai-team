"""Telegram AI Team: four AI teammates in one Telegram bot.

Needs only Python 3.9 or newer. Start it, and it asks for what it needs.
"""
import datetime
import json
import os
import re
import secrets
import socket
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
SETTINGS = HERE / "settings.json"   # your private token and key
STATE = HERE / "memory.json"        # chat memory
TELEGRAM = os.environ.get("TELEGRAM_BASE", "https://api.telegram.org")
GEMINI = os.environ.get("GEMINI_BASE", "https://generativelanguage.googleapis.com")

# command -> (name shown in chat, instructions file)
ROLES = {
    "marketing": ("📣 Head of Marketing", "marketing.txt"),
    "content": ("✍️ Content Manager", "content.txt"),
    "trader": ("📈 Trader", "trader.txt"),
    "ai": ("🤖 AI Expert", "ai.txt"),
}
# The Head of Marketing speaks last and turns the discussion into a plan.
TEAM_ORDER = ["trader", "ai", "content", "marketing"]
MEMORY_MESSAGES = 16
MAX_MODELS_TO_TRY = 5

HELP = """Hi! I'm your AI team. Try:

/marketing Plan my product launch
/content Write 5 Instagram posts
/trader Explain the risks of buying gold
/ai Which tool can automate my emails?
/team Everyone answers, then you get one plan

/business Describe your business, so all four know it
/forget Clear this chat's memory
/help Show this message

In a private chat, a message without a command goes to whoever answered last."""


class ApiError(Exception):
    def __init__(self, code, message, retry_after=0):
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after


def request(url, body=None, headers=None, timeout=90):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(
        url, data, {"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        message, retry_after = f"HTTP {e.code}", 0
        try:
            info = json.loads(e.read())
            if isinstance(info.get("error"), dict):
                message = info["error"].get("message", message)
            else:
                message = info.get("description", message)
            retry_after = (info.get("parameters") or {}).get("retry_after", 0)
        except (ValueError, AttributeError):
            pass
        raise ApiError(e.code, message, retry_after) from None
    except urllib.error.URLError as e:
        if isinstance(e.reason, ssl.SSLCertVerificationError):
            raise ApiError(0, "Python can't verify secure connections. On a Mac, open "
                              "Applications > Python 3.x and double-click "
                              "'Install Certificates.command', then try again.") from None
        raise ApiError(0, f"No connection ({e.reason})") from None
    except (socket.timeout, OSError, ValueError) as e:
        raise ApiError(0, f"Connection problem ({type(e).__name__})") from None


def load(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def save(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, path)


# ---------- Google Gemini ----------

def pick_models(listing):
    """Text 'Flash' models this key can see: 'latest' names first, then newest."""
    skip = ("image", "tts", "live", "audio", "preview", "exp", "computer", "robotics", "embedding")
    found = []
    for m in listing.get("models", []):
        name = m.get("name", "").removeprefix("models/")
        if ("generateContent" in m.get("supportedGenerationMethods", [])
                and name.startswith("gemini-") and "flash" in name
                and not any(word in name for word in skip)):
            version = re.match(r"gemini-(\d+(?:\.\d+)?)", name)
            found.append((not name.endswith("-latest"),
                          -float(version[1]) if version else 0,
                          "lite" in name, name))
    return [item[-1] for item in sorted(found)]


class Gemini:
    def __init__(self, key):
        self.headers = {"x-goog-api-key": key}
        self.models = pick_models(
            request(f"{GEMINI}/v1beta/models?pageSize=1000", headers=self.headers, timeout=30))
        if not self.models:
            raise ApiError(0, "This key has no Gemini Flash text models available.")

    def ask(self, system, prompt):
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": 8192},
        }
        last = None
        for model in self.models[:MAX_MODELS_TO_TRY]:
            try:
                reply = request(f"{GEMINI}/v1beta/models/{model}:generateContent",
                                body, self.headers)
            except ApiError as e:
                last = e
                if e.code in (0, 404, 429, 500, 503):   # busy, used up or retired
                    continue
                raise
            candidate = (reply.get("candidates") or [{}])[0]
            parts = (candidate.get("content") or {}).get("parts") or []
            text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
            if text:
                # Start with the model that worked next time.
                self.models.remove(model)
                self.models.insert(0, model)
                return text
            last = ApiError(0, "The AI returned an empty answer. Try rewording your message.")
        raise last


# ---------- Telegram ----------

def split_message(text, limit=4000):
    """Telegram allows 4096 characters and counts most emoji as two."""
    def size(s):
        return len(s.encode("utf-16-le")) // 2
    pieces = []
    while size(text) > limit:
        cut = limit
        while size(text[:cut]) > limit:
            cut -= 50
        nice = max(text.rfind("\n", 0, cut), text.rfind(" ", 0, cut))
        cut = nice if nice > cut // 2 else cut
        pieces.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    return pieces + [text] if text else pieces


def tidy(text):
    """Telegram shows plain text, so remove Markdown marks."""
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"^#{1,6}\s+", "", text, flags=re.M)
    return re.sub(r"^(\s*)\*\s+", r"\1• ", text, flags=re.M)


class Bot:
    def __init__(self, settings, gemini, state_path=STATE):
        self.base = f"{TELEGRAM}/bot{settings['telegram_token']}/"
        self.settings = settings
        self.gemini = gemini
        self.state_path = state_path
        self.state = load(state_path, {"owner": None, "chats": {}})
        self.code = secrets.token_hex(4)
        self.username = self.call("getMe")["username"]

    def call(self, method, timeout=30, **params):
        for attempt in range(3):
            try:
                return request(self.base + method, params, timeout=timeout)["result"]
            except ApiError as e:
                if e.code != 429 or attempt == 2:
                    raise
                time.sleep(e.retry_after or 2)

    def send(self, chat_id, text):
        for piece in split_message(text):
            self.call("sendMessage", chat_id=chat_id, text=piece)

    def role_answer(self, role, chat, question, team=False):
        title, filename = ROLES[role]
        instructions = (HERE / "roles" / filename).read_text(encoding="utf-8-sig")
        system = "\n\n".join([
            instructions.strip(),
            f"Today is {datetime.date.today():%d %B %Y}. You have no internet access or live data.",
            "The business you work for: " + (self.settings.get("business") or "not described yet."),
            "You are in a Telegram chat with colleagues: Head of Marketing, Content Manager, "
            "Trader and AI Expert. Speak only as yourself. Don't start with your name or title. "
            "Reply in the user's language, in plain text without Markdown or tables, usually "
            "under 250 words unless asked for more.",
        ])
        history = "\n\n".join(f"{m['who']}: {m['text']}" for m in chat["history"])
        prompt = f"Conversation so far:\n{history or '(nothing yet)'}\n\nThe user now asks:\n{question}"
        if team:
            prompt += ("\n\nThis is a team discussion. Add what your role knows, build on what "
                       "colleagues just said and don't repeat it. Stay under 120 words.")
            if role == TEAM_ORDER[-1]:
                prompt += (" You speak last: finish with one agreed plan of 3 to 5 steps, "
                           "saying who does each.")
        return f"{title}\n\n{tidy(self.gemini.ask(system, prompt))}"

    def answer(self, chat_id, chat, roles, question):
        team = len(roles) > 1
        discussion = {"history": list(chat["history"])}
        new = [{"who": "User", "text": question}]
        discussion["history"] += new
        answered = False
        for role in roles:
            try:
                self.call("sendChatAction", chat_id=chat_id, action="typing")
            except ApiError:
                pass
            try:
                text = self.role_answer(role, discussion if team else chat, question, team)
            except ApiError as e:
                print(f"AI error {e.code}: {e}")
                if e.code == 429:
                    text = ("I've reached the free AI limit for now. Wait a minute and try again. "
                            "If it still fails, the daily limit is used up and resets tomorrow.")
                else:
                    text = f"Sorry, the AI service had a problem: {e}"
                self.send(chat_id, text)
                break
            self.send(chat_id, text)
            entry = {"who": ROLES[role][0], "text": text.split("\n\n", 1)[1]}
            new.append(entry)
            discussion["history"].append(entry)
            answered = True
        if answered:
            chat["history"] = (chat["history"] + new)[-MEMORY_MESSAGES:]
            if not team:
                chat["last_role"] = roles[0]
            save(self.state_path, self.state)

    def handle(self, message):
        text = (message.get("text") or "").strip()
        sender = message.get("from") or {}
        if not text or sender.get("is_bot"):
            return
        chat_id = message["chat"]["id"]
        private = message["chat"].get("type") == "private"
        command, args = "", text
        match = re.match(r"/(\w+)(?:@(\w+))?(?:\s+|$)(.*)", text, re.S)
        if match:
            if match[2] and match[2].lower() != self.username.lower():
                return
            command, args = match[1].lower(), match[3].strip()

        # Only the owner, and groups the owner unlocks, can use the bot.
        is_owner = self.state["owner"] is not None and sender.get("id") == self.state["owner"]
        if self.state["owner"] is None:
            if private and command == "start" and secrets.compare_digest(
                    args.encode(), self.code.encode()):
                self.state["owner"] = sender["id"]
                self.state["chats"][str(chat_id)] = {"history": [], "last_role": "marketing"}
                save(self.state_path, self.state)
                print("Connected. You are now the owner of this bot.")
                self.send(chat_id, "Connected! You're the owner.\n\n" + HELP)
            elif private:
                self.send(chat_id, "Send /start followed by the code shown in the bot's window.")
            return
        chat = self.state["chats"].get(str(chat_id))
        if command == "unlock" and is_owner and chat is None:
            chat = {"history": [], "last_role": "marketing"}
            self.state["chats"][str(chat_id)] = chat
            save(self.state_path, self.state)
            self.send(chat_id, "Unlocked. Everyone in this group can use me now.\n\n" + HELP)
            return
        if chat is None:
            if command:
                self.send(chat_id, "This bot is private. Its owner can send /unlock in a group to share it.")
            return

        if command in ("start", "help", "unlock"):
            self.send(chat_id, HELP)
        elif command == "forget":
            chat["history"] = []
            save(self.state_path, self.state)
            self.send(chat_id, "Done. I've cleared this chat's memory.")
        elif command == "business":
            if not is_owner:
                self.send(chat_id, "Only the bot's owner can change this.")
            elif args:
                self.settings["business"] = args
                save(SETTINGS, self.settings)
                self.send(chat_id, "Saved. The whole team knows this now.")
            else:
                self.send(chat_id, "Current: " + (self.settings.get("business") or "nothing saved")
                          + "\n\nTo change it: /business We sell handmade soap online in India")
        elif command == "team" or command in ROLES:
            if args:
                self.answer(chat_id, chat, TEAM_ORDER if command == "team" else [command], args)
            else:
                self.send(chat_id, f"Add your question after the command, like:\n/{command} What should I do first?")
        elif command:
            self.send(chat_id, "I don't know that command. Send /help to see the list.")
        else:
            replied = (message.get("reply_to_message") or {}).get("from") or {}
            if private or (replied.get("username") or "").lower() == self.username.lower():
                self.answer(chat_id, chat, [chat["last_role"]], args)

    def run(self):
        self.call("setMyCommands", commands=[
            {"command": "marketing", "description": "Ask the Head of Marketing"},
            {"command": "content", "description": "Ask the Content Manager"},
            {"command": "trader", "description": "Ask the Trader"},
            {"command": "ai", "description": "Ask the AI Expert"},
            {"command": "team", "description": "Ask the whole team"},
            {"command": "business", "description": "Describe your business"},
            {"command": "forget", "description": "Clear this chat's memory"},
            {"command": "help", "description": "Show help"},
        ])
        print(f"\nYour bot is running: https://t.me/{self.username}")
        if self.state["owner"] is None:
            print(f"Open that link in Telegram and send:   /start {self.code}")
        print("Keep this window open. Press Ctrl+C to stop.\n")
        offset = 0
        while True:
            try:
                updates = request(self.base + "getUpdates", {
                    "offset": offset, "timeout": 50, "allowed_updates": ["message"]},
                    timeout=70)["result"]
            except ApiError as e:
                if e.code in (401, 404):
                    raise
                print("Telegram:", "another copy of this bot is running. Close it."
                      if e.code == 409 else f"{e}. Retrying...")
                time.sleep(e.retry_after or 5)
                continue
            for update in updates:
                offset = update["update_id"] + 1
                try:
                    if "message" in update:
                        self.handle(update["message"])
                except Exception as e:   # one bad message must not stop the bot
                    print(f"Couldn't handle a message: {type(e).__name__}: {e}")


# ---------- First start ----------

def setup():
    settings = load(SETTINGS, {})
    first_time = not settings
    if first_time:
        print("\nFirst-time setup. Answers are saved only on this computer.\n")
    while True:
        if not settings.get("telegram_token"):
            settings["telegram_token"] = input("Paste your Telegram bot token: ").strip()
        try:
            if not re.fullmatch(r"\d+:[\w-]+", settings["telegram_token"]):
                raise ApiError(401, "")
            request(f"{TELEGRAM}/bot{settings['telegram_token']}/getMe", timeout=30)
            break
        except ApiError as e:
            if e.code not in (401, 404):
                raise
            print("  Telegram doesn't accept that token. Copy it again from @BotFather.")
            settings["telegram_token"] = ""
    while True:
        if not settings.get("gemini_key"):
            settings["gemini_key"] = input("Paste your Google AI Studio key: ").strip()
        try:
            if not re.fullmatch(r"[\x21-\x7e]+", settings["gemini_key"]):
                raise ApiError(401, "that doesn't look like a key")
            gemini = Gemini(settings["gemini_key"])
            break
        except ApiError as e:
            if e.code not in (400, 401, 403):
                raise
            print(f"  Google doesn't accept that key: {e}")
            settings["gemini_key"] = ""
    if first_time:
        settings["business"] = input("Describe your business in one line (or press Enter to skip): ").strip()
    save(SETTINGS, settings)
    return settings, gemini


def main():
    if sys.version_info < (3, 9):
        sys.exit("Please install a newer Python (3.9 or later) from https://www.python.org/downloads/")
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")
    try:
        settings, gemini = setup()
        Bot(settings, gemini).run()
    except KeyboardInterrupt:
        print("\nStopped.")
    except ApiError as e:
        sys.exit(f"\nCouldn't start: {e}")


if __name__ == "__main__":
    main()
