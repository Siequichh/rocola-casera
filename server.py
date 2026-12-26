"""Rocola Casera: guests pick songs on their phones and they play on the TV."""

import argparse
import asyncio
import ctypes
import ipaddress
import json
import locale
import logging
import os
import secrets
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from collections import OrderedDict, defaultdict, deque
from pathlib import Path

import segno
from aiohttp import web
from yt_dlp import YoutubeDL

from playlist import NotAllowed, Playlist
from tv import TV

HERE = Path(__file__).parent
WEB = HERE / "web"
FROZEN = getattr(sys, "frozen", False)  # running as the downloadable app, not from source


def data_folder() -> Path:
    if not FROZEN:
        return HERE / "data"
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / "Rocola Casera"
    return Path.home() / "Library" / "Application Support" / "Rocola Casera"


DATA = data_folder()
DEFAULT_SETTINGS = {"party": "", "tv": "", "language": "auto", "per_person": 3, "minutes": 12}
log = logging.getLogger("rocola")


def local_ip() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("192.0.2.1", 9))  # sends nothing: it only asks which network it would go out through
        return s.getsockname()[0]


def is_local(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_private
    except ValueError:
        return False


# --- search ---

class Search:
    def __init__(self):
        self.known: OrderedDict[str, dict] = OrderedDict()  # guests can only add songs that came up in a search
        self.recent: OrderedDict[str, list] = OrderedDict()
        self.slots = asyncio.Semaphore(3)
        self.minutes = 12  # so nobody plays a two-hour mix

    def limit(self, minutes: int):
        if minutes != self.minutes:
            self.minutes = minutes
            self.known.clear()
            self.recent.clear()

    def _youtube(self, text: str) -> list[dict]:
        options = {"quiet": True, "no_warnings": True, "extract_flat": True, "socket_timeout": 10}
        with YoutubeDL(options) as y:
            r = y.extract_info(f"ytsearch12:{text}", download=False)
        return [
            {"id": e["id"], "title": e["title"], "channel": e.get("channel") or "", "duration": int(e["duration"])}
            for e in r["entries"]
            if e.get("duration") and e["duration"] <= self.minutes * 60 and len(e["id"]) == 11
        ][:8]

    async def find(self, text: str) -> list[dict]:
        key = " ".join(text.lower().split())
        if key not in self.recent:
            async with self.slots:
                found = await asyncio.to_thread(self._youtube, key)
            self.recent[key] = found
            for song in found:
                self.known[song["id"]] = song
                self.known.move_to_end(song["id"])
            while len(self.recent) > 300:
                self.recent.popitem(last=False)
            while len(self.known) > 3000:
                self.known.popitem(last=False)
        return self.recent[key]


# --- web ---

PLAYLIST = web.AppKey("playlist", Playlist)
TELEVISION = web.AppKey("tv", TV)
SEARCH = web.AppKey("search", Search)
KEY = web.AppKey("key", str)
URL = web.AppKey("url", str)
FOLDER = web.AppKey("folder", Path)
SETTINGS = web.AppKey("settings", dict)
HITS = web.AppKey("hits", defaultdict)
QUIT = web.AppKey("quit", asyncio.Event)
GUEST = web.RequestKey("guest", str)
HOST = web.RequestKey("host", bool)

HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data: https://i.ytimg.com; "
                               "frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-cache",
}


def error(message: str, status: int = 400):
    return web.json_response({"error": message}, status=status)


@web.middleware
async def gatekeeper(req: web.Request, handler):
    # Checking Host stops a website from reaching this server through a fake domain (DNS rebinding).
    host = req.host.rsplit(":", 1)[0]
    if not is_local(host) or not is_local(req.remote or ""):
        return error("This only works on the home network.", 403)
    if req.method == "POST" and req.content_type != "application/json":
        return error("Invalid request.", 415)
    guest = req.cookies.get("guest", "")
    new = not (len(guest) == 22 and guest.isascii())
    req[GUEST] = secrets.token_urlsafe(16) if new else guest
    req[HOST] = secrets.compare_digest(req.cookies.get("host", "").encode(), req.app[KEY].encode())
    try:
        resp = await handler(req)
    except NotAllowed as e:
        resp = error(str(e), 409)
    except web.HTTPException as e:
        e.headers.update(HEADERS)
        raise
    resp.headers.update(HEADERS)
    if new and req.path == "/":
        resp.set_cookie("guest", req[GUEST], max_age=30 * 86400, httponly=True, samesite="Lax")
    return resp


def throttle(req: web.Request, what: str, limit: int, seconds: int):
    hits = req.app[HITS][(req.remote, what)]
    now = time.monotonic()
    while hits and now - hits[0] > seconds:
        hits.popleft()
    if len(hits) >= limit:
        raise NotAllowed("Too fast. Wait a few seconds and try again.")
    hits.append(now)


async def body(req: web.Request) -> dict:
    try:
        data = await req.json()
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise NotAllowed("Invalid request.")
    return data


async def state(req):
    playlist, tv = req.app[PLAYLIST], req.app[TELEVISION]

    def view(song):
        visible = {k: song[k] for k in ("n", "id", "title", "channel", "duration", "name")}
        return {**visible, "mine": song["guest"] == req[GUEST]}

    data = {
        "linked": tv.api.paired(),
        "connected": tv.connected,
        "paused": tv.paused,
        "skipped": tv.skipped,
        "host": req[HOST],
        "settings": req.app[SETTINGS],
        "playing": view(playlist.playing) if playlist.playing else None,
        "waiting": [view(s) for s in playlist.waiting],
    }
    if req[HOST] and "progress" in req.query:
        data["progress"] = [round(x) for x in tv.progress]
    return web.json_response(data)


async def search(req):
    text = req.query.get("q", "").strip()
    if not 2 <= len(text) <= 100:
        raise NotAllowed("Type the name of the song or the artist.")
    throttle(req, "search", 15, 60)
    try:
        return web.json_response(await req.app[SEARCH].find(text))
    except Exception as e:
        log.warning("Search failed: %s", e)
        return error("YouTube didn't answer. Try again.", 502)


async def add(req):
    throttle(req, "add", 10, 60)
    data = await body(req)
    name = data.get("name")
    name = " ".join(name.split())[:24] if isinstance(name, str) else ""
    if not name:
        raise NotAllowed("Your name is missing.")
    id_ = data.get("id")
    song = req.app[SEARCH].known.get(id_) if isinstance(id_, str) else None
    if not song:
        raise NotAllowed("Search for the song again and add it once more.")
    new = req.app[PLAYLIST].add(song, req[GUEST], name)
    return web.json_response({"n": new["n"]})


async def remove(req):
    n = (await body(req)).get("n")
    req.app[PLAYLIST].remove(n, req[GUEST], req[HOST])
    return web.json_response({})


def host_only(handler):
    async def check(req):
        if not req[HOST]:
            return error("Only the host can do that.", 403)
        return await handler(req)
    return check


@host_only
async def control(req):
    tv, playing = req.app[TELEVISION], req.app[PLAYLIST].playing
    actions = {"pause": tv.pause, "resume": tv.resume, "skip": tv.skip}
    data = await body(req)
    action = data.get("action")
    if not isinstance(action, str) or action not in actions:
        raise NotAllowed("Invalid request.")
    if not tv.connected:
        raise NotAllowed("The TV isn't connected.")
    # If two people skip at once, or the song just changed, the next one isn't lost.
    if action != "skip" or (playing and data.get("n") == playing["n"]):
        await actions[action]()
    return web.json_response({})


@host_only
async def link(req):
    throttle(req, "link", 6, 60)
    code = (await body(req)).get("code")
    code = "".join(c for c in code if c in "0123456789") if isinstance(code, str) else ""
    tv = req.app[TELEVISION]
    if not 6 <= len(code) <= 20 or not await tv.link(code):
        raise NotAllowed("That code didn't work. Check the numbers or get a new one on the TV.")
    (req.app[FOLDER] / "tv.json").write_text(json.dumps(tv.api.store_auth_state()), encoding="utf-8")
    return web.json_response({})


@host_only
async def unlink(req):
    await req.app[TELEVISION].unlink()
    (req.app[FOLDER] / "tv.json").unlink(missing_ok=True)
    return web.json_response({})


@host_only
async def quit_app(req):
    req.app[QUIT].set()
    return web.json_response({})


async def enter_as_host(req):
    throttle(req, "host", 10, 60)
    if not secrets.compare_digest(req.match_info["key"].encode(), req.app[KEY].encode()):
        raise web.HTTPNotFound()
    resp = web.Response(status=302, headers={"Location": "/panel" if "panel" in req.query else "/"})
    resp.set_cookie("host", req.app[KEY], max_age=30 * 86400, httponly=True, samesite="Lax")
    return resp


def check_settings(data: dict) -> dict:
    clean = {}
    for field, length in (("party", 40), ("tv", 30)):
        value = data.get(field)
        if not isinstance(value, str):
            raise NotAllowed("Invalid request.")
        clean[field] = " ".join(value.split())[:length]
    if data.get("language") not in ("auto", "en", "es"):
        raise NotAllowed("Invalid request.")
    clean["language"] = data["language"]
    for field, maximum, message in (
        ("per_person", 20, "Songs per person must be a number from 1 to 20."),
        ("minutes", 60, "Minutes per song must be a number from 1 to 60."),
    ):
        value = data.get(field)
        if type(value) is not int or not 1 <= value <= maximum:
            raise NotAllowed(message)
        clean[field] = value
    return clean


def apply_settings(app: web.Application, settings: dict):
    app[SETTINGS].update(settings)
    app[PLAYLIST].max_per_person = settings["per_person"]
    app[SEARCH].limit(settings["minutes"])


@host_only
async def save_settings(req):
    settings = check_settings(await body(req))
    apply_settings(req.app, settings)
    (req.app[FOLDER] / "settings.json").write_text(json.dumps(settings, ensure_ascii=False), encoding="utf-8")
    return web.json_response(settings)


def draw_qr(text: str):
    svg = segno.make(text, error="m", micro=False).svg_inline(scale=10, border=4, dark="#000", light="#fff", omitsize=True)
    svg = svg.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)
    return web.Response(text=svg, content_type="image/svg+xml")


async def guest_qr(req):
    return draw_qr(req.app[URL])


@host_only
async def host_qr(req):
    return draw_qr(f"{req.app[URL]}host/{req.app[KEY]}")


async def address(req):
    settings = req.app[SETTINGS]
    return web.json_response({"url": req.app[URL], "party": settings["party"], "tv": settings["tv"]})


def page(name):
    async def serve(req):
        language = req.app[SETTINGS]["language"]
        if language == "auto":
            language = "es" if req.headers.get("Accept-Language", "").lower().startswith("es") else "en"
        html = (WEB / name).read_text(encoding="utf-8").replace('lang="en"', f'lang="{language}"', 1)
        return web.Response(text=html, content_type="text/html")
    return serve


def create_app(playlist, tv, key, url, folder: Path) -> web.Application:
    app = web.Application(middlewares=[gatekeeper], client_max_size=4096)
    app[PLAYLIST], app[TELEVISION], app[KEY], app[URL] = playlist, tv, key, url
    app[FOLDER] = folder
    app[SEARCH] = Search()
    app[SETTINGS] = {}
    app[HITS] = defaultdict(deque)
    app[QUIT] = asyncio.Event()
    settings = DEFAULT_SETTINGS
    try:
        settings = check_settings(json.loads((folder / "settings.json").read_text(encoding="utf-8")))
    except FileNotFoundError:
        pass
    except (ValueError, AttributeError, NotAllowed):
        log.warning("Can't read settings.json; using the defaults.")
    apply_settings(app, settings)
    app.add_routes([
        web.get("/", page("guest.html")),
        web.get("/panel", host_only(page("panel.html"))),
        web.get("/sheet", page("sheet.html")),
        web.get("/host/{key}", enter_as_host),
        web.get("/qr.svg", guest_qr),
        web.get("/host-qr.svg", host_qr),
        web.get("/api/address", address),
        web.get("/api/state", state),
        web.get("/api/search", search),
        web.post("/api/add", add),
        web.post("/api/remove", remove),
        web.post("/api/control", control),
        web.post("/api/link", link),
        web.post("/api/unlink", unlink),
        web.post("/api/settings", save_settings),
        web.post("/api/quit", quit_app),
        web.static("/web", WEB),
    ])
    return app


# --- startup ---

PORT_TAKEN = "Another program is using port {}. Close it and open Rocola Casera again."

def show_error(message: str, value=""):
    """The downloadable app has no terminal, so problems go in a dialog, in the computer's language."""
    if (locale.getlocale()[0] or "").lower().startswith(("es", "spanish")):
        spanish = json.loads((WEB / "es.js").read_text(encoding="utf-8").split("const ES = ")[1].strip().rstrip(";"))
        message = spanish.get(message, message)
    message = message.replace("{}", str(value))
    log.error(message)
    if not FROZEN:
        return
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, message, "Rocola Casera", 0x10)
    else:
        subprocess.run(["osascript", "-e", f'display alert "Rocola Casera" message "{message}"'])


def port_taken(port: int) -> bool:
    # Windows lets two programs share a port on different addresses, so opening it isn't proof that it's free.
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def already_running(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/address", timeout=3) as r:
            return "party" in json.load(r)
    except (OSError, ValueError):
        return False


def keep_awake():
    if sys.platform == "win32":
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
    elif sys.platform == "darwin":
        subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])


async def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=3000)
    p.add_argument("--clear", action="store_true", help="start with an empty queue")
    p.add_argument("--no-browser", action="store_true", help="don't open the panel in the browser")
    args = p.parse_args()

    DATA.mkdir(parents=True, exist_ok=True)
    if FROZEN and sys.platform == "darwin":  # the bundled Python can't find the Mac's certificates
        import certifi
        os.environ.setdefault("SSL_CERT_FILE", certifi.where())

    tv_file, key_file, playlist_file = DATA / "tv.json", DATA / "host-key.txt", DATA / "playlist.json"
    if not key_file.exists():
        key_file.write_text(secrets.token_urlsafe(12))
    key = key_file.read_text().strip()
    panel = f"http://127.0.0.1:{args.port}/host/{key}?panel"
    if already_running(args.port):
        if not args.no_browser:
            webbrowser.open(panel)
        return
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S",
                        **({"filename": DATA / "log.txt", "filemode": "w", "encoding": "utf-8"} if FROZEN else {}))
    log.setLevel(logging.INFO)
    if port_taken(args.port):
        return show_error(PORT_TAKEN, args.port)
    try:
        url = f"http://{local_ip()}:{args.port}/"
    except OSError:
        return show_error("This computer isn't connected to a network. Join the home WiFi and open it again.")
    if args.clear:
        playlist_file.unlink(missing_ok=True)
    keep_awake()

    playlist = Playlist(playlist_file)
    tv = TV(playlist)
    async with tv.api:
        if tv_file.exists():
            tv.api.load_auth_state(json.loads(tv_file.read_text(encoding="utf-8")))
        app = create_app(playlist, tv, key, url, DATA)
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        try:
            await web.TCPSite(runner, "0.0.0.0", args.port).start()
        except OSError:
            await runner.cleanup()
            return show_error(PORT_TAKEN, args.port)
        print(f"\n  ROCOLA CASERA\n\n  Your panel: {panel}\n  Guests:     {url}\n\n"
              "  Keep this window open. To stop: Ctrl+C\n")
        if not args.no_browser:
            webbrowser.open(panel)
        tasks = [asyncio.create_task(c) for c in (tv.keep_connected(), tv.watch(), app[QUIT].wait())]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                task.cancel()
            await runner.cleanup()


if __name__ == "__main__":
    locale.setlocale(locale.LC_CTYPE, "")
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Stopped.")
    except Exception as e:
        log.exception("Stopped by an error")
        show_error("Something went wrong and Rocola Casera had to close. Details: {}", DATA / "log.txt" if FROZEN else e)
        sys.exit(1)
