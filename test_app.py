"""python -m unittest: turns, detecting the end of a song, web permissions and translations."""

import asyncio
import json
import re
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

from aiohttp import CookieJar
from aiohttp.test_utils import TestClient, TestServer
from pyytlounge.events import DisconnectedEvent, NowPlayingEvent, PlaybackStateEvent

from playlist import NotAllowed, Playlist
from server import QUIT, SEARCH, SETTINGS, create_app
from tv import START_TIMEOUT, STOP_GRACE, TV


def song(id_):
    return {"id": id_, "title": f"Song {id_}", "channel": "Channel", "duration": 200}


class Turns(unittest.TestCase):
    def order(self, playlist):
        return [c["id"] for c in playlist.waiting]

    def test_guests_alternate(self):
        c = Playlist()
        for i in ("a1", "a2", "a3"):
            c.add(song(i), "a", "A")
        c.add(song("b1"), "b", "B")
        self.assertEqual(self.order(c), ["a1", "b1", "a2", "a3"])

    def test_whoever_just_played_waits(self):
        c = Playlist()
        c.add(song("a1"), "a", "A")
        c.next()
        c.add(song("a2"), "a", "A")
        c.add(song("b1"), "b", "B")
        self.assertEqual(self.order(c), ["b1", "a2"])

    def test_limit_duplicates_and_removing(self):
        c = Playlist()
        for i in ("1", "2", "3"):
            c.add(song(i), "a", "A")
        with self.assertRaises(NotAllowed):
            c.add(song("4"), "a", "A")
        with self.assertRaises(NotAllowed):
            c.add(song("1"), "b", "B")
        with self.assertRaises(NotAllowed):
            c.remove(1, "b")
        c.remove(1, "b", host=True)
        c.remove(2, "a")
        self.assertEqual(self.order(c), ["3"])

    def test_survives_restart(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "playlist.json"
            c = Playlist(path)
            c.add(song("a1"), "a", "José")
            c.add(song("a2"), "a", "José")
            c.next()
            another = Playlist(path)
            self.assertEqual(another.playing["id"], "a1")
            self.assertEqual(self.order(another), ["a2"])


class FakeApi:
    def __init__(self):
        self.commands = []
        self.auth = None

    def paired(self):
        return self.auth is not None and self.auth.get("screenId", "x") is not None

    def connected(self):
        return False

    def _connection_lost(self):
        pass

    def store_auth_state(self):
        return self.auth

    def load_auth_state(self, data):
        self.auth = data

    async def pair(self, code):
        if code != "123456789012":
            raise ValueError
        self.auth = {"tv": "new"}

    async def _command(self, name, data=None):
        self.commands.append((name, (data or {}).get("videoId")))
        return True


class EndOfSong(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.t = 1000.0
        self.playlist = Playlist()
        self.tv = TV(self.playlist, clock=lambda: self.t)
        self.tv.api = FakeApi()
        self.tv.connected = True
        self.playlist.add(song("one"), "a", "A")
        self.playlist.add(song("two"), "b", "B")
        await self.tv.check()

    async def plays(self, id_, state=1, pos=0, dur=200):
        await self.tv.now_playing_changed(NowPlayingEvent(
            {"videoId": id_, "state": str(state), "currentTime": str(pos), "duration": str(dur)}))

    async def changes(self, state, pos, dur=200):
        await self.tv.playback_state_changed(PlaybackStateEvent(
            {"state": str(state), "currentTime": str(pos), "duration": str(dur)}))

    async def wait(self, seconds):
        for _ in range(int(seconds)):
            self.t += 1
            await self.tv.check()

    def current(self):
        return self.playlist.playing and self.playlist.playing["id"]

    async def test_sends_the_first_song(self):
        self.assertEqual(self.tv.api.commands, [("setPlaylist", "one")])

    async def test_ends_with_notice(self):
        for ending in (0, -1):
            with self.subTest(ending=ending):
                await self.asyncSetUp()
                await self.plays("one")
                await self.wait(198)
                self.assertEqual(self.current(), "one")
                await self.changes(ending, 0)
                await self.wait(2)
                self.assertEqual(self.current(), "two")

    async def test_ends_without_notice(self):
        await self.plays("one")
        await self.wait(206)
        self.assertEqual(self.current(), "two")

    async def test_youtube_moves_to_another_video(self):
        await self.plays("one")
        await self.plays("other")
        await self.wait(1)
        self.assertEqual(self.current(), "two")

    async def test_old_events_dont_skip_the_new_song(self):
        await self.plays("one")
        await self.tv.skip()
        self.assertEqual(self.current(), "two")
        await self.plays("one", state=-1)
        await self.changes(0, 200)
        await self.wait(3)
        self.assertEqual(self.current(), "two")

    async def test_long_pause_doesnt_skip(self):
        await self.plays("one")
        await self.changes(2, 50)
        await self.wait(600)
        self.assertEqual(self.current(), "one")
        self.assertTrue(self.tv.paused)

    async def test_short_interruption_doesnt_skip(self):
        await self.plays("one", pos=60)
        await self.changes(-1, 0)
        await self.wait(STOP_GRACE - 2)
        await self.changes(1, 65)
        await self.wait(10)
        self.assertEqual(self.current(), "one")

    async def test_video_that_never_starts(self):
        await self.wait(START_TIMEOUT + 2)
        self.assertEqual(self.tv.api.commands, [("setPlaylist", "one")] * 2)
        await self.wait(START_TIMEOUT + 2)
        self.assertEqual(self.current(), "two")
        self.assertIn("Song one", self.tv.skipped)

    async def test_video_stuck_loading(self):
        for _ in range(2):
            await self.plays("one", state=3)
            await self.wait(START_TIMEOUT + 2)
        self.assertEqual(self.current(), "two")

    async def test_starts_after_loading(self):
        await self.plays("one", state=3)
        await self.changes(1, 0)
        await self.wait(100)
        self.assertEqual(self.current(), "one")
        self.assertEqual(len(self.tv.api.commands), 1)

    async def test_tv_off_keeps_the_queue(self):
        await self.plays("one")
        await self.tv.disconnected(DisconnectedEvent(None))
        await self.wait(500)
        self.assertEqual(self.current(), "one")
        self.assertEqual(len(self.playlist.waiting), 1)

    async def test_last_song(self):
        await self.plays("one")
        await self.tv.skip()
        await self.plays("two")
        await self.tv.skip()
        self.assertIsNone(self.current())
        self.assertEqual(self.tv.api.commands[-1][0], "pause")


class Web(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.playlist = Playlist()
        self.tv = TV(self.playlist)
        self.tv.api = FakeApi()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tv_file = Path(folder.name) / "tv.json"
        self.app = create_app(self.playlist, self.tv, "secret", "http://192.168.1.2:3000/", self.tv_file.parent)
        self.app[SEARCH].known["abc"] = song("abc")
        self.server = TestServer(self.app)
        await self.server.start_server()
        self.addAsyncCleanup(self.server.close)
        self.guest = await self.phone()

    async def phone(self):
        c = TestClient(self.server, cookie_jar=CookieJar(unsafe=True))
        self.addAsyncCleanup(c.close)
        self.assertEqual((await c.get("/")).status, 200)
        return c

    async def test_add_and_remove(self):
        r = await self.guest.post("/api/add", json={"id": "abc", "name": "  Aunt   Rosa "})
        self.assertEqual(r.status, 200)
        n = (await r.json())["n"]
        self.assertEqual(self.playlist.waiting[0]["name"], "Aunt Rosa")
        other = await self.phone()
        self.assertEqual((await other.post("/api/remove", json={"n": n})).status, 409)
        data = await (await other.get("/api/state")).json()
        self.assertFalse(data["waiting"][0]["mine"])
        self.assertNotIn("guest", data["waiting"][0])
        self.assertEqual((await self.guest.post("/api/remove", json={"n": n})).status, 200)

    async def test_bad_input(self):
        for data in ({"id": "nobody", "name": "A"}, {"id": ["x"], "name": "A"}, {"id": "abc"}, {"id": "abc", "name": 5}, [1]):
            self.assertEqual((await self.guest.post("/api/add", json=data)).status, 409, data)
        self.assertEqual((await self.guest.post("/api/add", data="{}")).status, 415)
        self.assertEqual((await self.guest.get("/", headers={"Host": "evil.com"})).status, 403)
        self.assertEqual((await self.guest.get("/web/../data/tv.json")).status, 404)

    async def test_only_the_host_controls(self):
        self.tv.connected = True
        self.assertEqual((await self.guest.post("/api/control", json={"action": "pause"})).status, 403)
        self.assertEqual((await self.guest.get("/host/wrong")).status, 404)
        await self.guest.get("/host/secret")
        self.assertEqual((await self.guest.post("/api/control", json={"action": "pause"})).status, 200)
        self.assertEqual(self.tv.api.commands[-1][0], "pause")

    async def test_skipping_twice_skips_once(self):
        self.tv.connected = True
        for i in ("1", "2", "3"):
            self.playlist.add(song(i), i, i)
        n = self.playlist.next()["n"]
        await self.guest.get("/host/secret")
        for _ in range(2):
            self.assertEqual((await self.guest.post("/api/control", json={"action": "skip", "n": n})).status, 200)
        self.assertEqual(self.playlist.playing["id"], "2")

    async def test_panel_and_linking(self):
        for path in ("/panel", "/host-qr.svg"):
            self.assertEqual((await self.guest.get(path)).status, 403)
        self.assertEqual((await self.guest.post("/api/link", json={"code": "123456789012"})).status, 403)
        r = await self.guest.get("/host/secret?panel")
        self.assertEqual((r.status, r.url.path), (200, "/panel"))
        self.assertEqual((await self.guest.post("/api/link", json={"code": "000000000000"})).status, 409)
        self.assertFalse(self.tv_file.exists())
        self.assertEqual((await self.guest.post("/api/link", json={"code": "123 456 789 012"})).status, 200)
        self.assertIn("new", self.tv_file.read_text())
        self.assertEqual((await (await self.phone()).post("/api/unlink", json={})).status, 403)
        self.assertEqual((await self.guest.post("/api/unlink", json={})).status, 200)
        self.assertFalse(self.tv_file.exists())
        self.assertFalse((await (await self.guest.get("/api/state")).json())["linked"])

    async def test_removed_tv_doesnt_come_back(self):
        old = {"tv": "old"}
        self.tv.api.auth = old
        asked = asyncio.Event()

        async def slow_refresh():  # like the library: writes the TV back when the reply arrives
            asked.set()
            await asyncio.sleep(0.05)
            self.tv.api.auth = old
        self.tv.api.refresh_auth = slow_refresh
        loop = asyncio.create_task(self.tv.keep_connected())
        await asked.wait()
        await self.tv.unlink()
        await asyncio.sleep(0.1)
        self.assertFalse(self.tv.api.paired())
        self.assertFalse(loop.done())
        loop.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await loop

    async def test_settings(self):
        new = {"party": " Ana's   birthday ", "tv": "", "language": "es", "per_person": 1, "minutes": 5}
        self.assertEqual((await self.guest.post("/api/settings", json=new)).status, 403)
        await self.guest.get("/host/secret")
        for bad in ({"per_person": 0}, {"per_person": True}, {"minutes": "5"}, {"minutes": 61}, {"tv": None}, {"language": "fr"}):
            self.assertEqual((await self.guest.post("/api/settings", json={**new, **bad})).status, 409, bad)
        self.assertEqual((await self.guest.post("/api/settings", json=new)).status, 200)
        expected = {**new, "party": "Ana's birthday"}
        self.assertEqual((await (await self.guest.get("/api/state")).json())["settings"], expected)
        self.playlist.add(song("1"), "a", "A")
        with self.assertRaises(NotAllowed):
            self.playlist.add(song("2"), "a", "A")
        another = create_app(Playlist(), self.tv, "x", "http://192.168.1.2:3000/", self.tv_file.parent)
        self.assertEqual(another[SETTINGS], expected)
        self.assertEqual(another[SEARCH].minutes, 5)
        (self.tv_file.parent / "settings.json").write_text("broken")
        with self.assertLogs("rocola"):
            create_app(Playlist(), self.tv, "x", "http://192.168.1.2:3000/", self.tv_file.parent)

    async def test_only_the_host_turns_it_off(self):
        self.assertEqual((await self.guest.post("/api/quit", json={})).status, 403)
        self.assertFalse(self.app[QUIT].is_set())
        await self.guest.get("/host/secret")
        self.assertEqual((await self.guest.post("/api/quit", json={})).status, 200)
        self.assertTrue(self.app[QUIT].is_set())

    async def test_throttle(self):
        for _ in range(10):
            await self.guest.post("/api/add", json={})
        last = await (await self.guest.post("/api/add", json={})).json()
        self.assertIn("Too fast", last["error"])

    async def test_language(self):
        async def language(accept):
            html = await (await self.guest.get("/", headers={"Accept-Language": accept})).text()
            return re.search(r'<html lang="(\w+)"', html)[1]
        self.assertEqual(await language("es-PE,es;q=0.9,en;q=0.8"), "es")
        self.assertEqual(await language("en-US,es;q=0.5"), "en")
        self.app[SETTINGS]["language"] = "es"
        self.assertEqual(await language("en-US"), "es")


class Translations(unittest.TestCase):
    def test_every_text_is_in_spanish(self):
        web = Path(__file__).parent / "web"
        spanish = json.loads((web / "es.js").read_text(encoding="utf-8").split("const ES = ")[1].strip().rstrip(";"))
        texts = set()

        class Reader(HTMLParser):
            def handle_starttag(self, tag, attrs):
                texts.update(v for k, v in attrs if k in ("placeholder", "alt", "aria-label"))

            def handle_data(self, data):
                texts.add(data.strip())

        for page in web.glob("*.html"):
            Reader().feed(page.read_text(encoding="utf-8"))
        for script in web.glob("*.js"):
            code = script.read_text(encoding="utf-8")
            texts.update(m[2] for m in re.finditer(r"""\bt\((?:[^()'"]*\|\| )?(['"])(.+?)\1""", code))
        for module in ("playlist.py", "server.py"):
            code = (web.parent / module).read_text(encoding="utf-8")
            texts.update(a or b for a, b in re.findall(r'(?:NotAllowed\(|error\(|PORT_TAKEN = )"(.+?)"|\d, "(.+?)"\),', code))
        self.assertGreater(len(texts), 80)
        self.assertEqual(texts - set(spanish) - {"", "Rocola Casera", "English", "Español", "000 000 000 000"}, set())
        self.assertEqual(set(spanish) - texts, set(), "no longer used")


if __name__ == "__main__":
    unittest.main()
