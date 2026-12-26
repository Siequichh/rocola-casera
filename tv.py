"""The remote control: sends each song to the YouTube app on the TV and notices when it ends."""

import asyncio
import logging
import time

from pyytlounge import EventListener, YtLoungeApi
from pyytlounge.models import AuthState, State

from playlist import Playlist

log = logging.getLogger("rocola")
# The library logs huge errors that include the TV token. Anything that matters is reported here instead.
api_log = logging.getLogger("rocola.api")
api_log.setLevel(logging.CRITICAL)

# Times in seconds. Every TV box behaves differently: if songs get cut off or take long to change, adjust these.
START_TIMEOUT = 45  # no sign that it started: send it again once, then skip it
STOP_GRACE = 6  # stopped mid-song: could be an ad or a short interruption
END_MARGIN = 8  # stopping this close to the end counts as finished
END_DELAY = 4  # the TV never said it ended, but the time is up

# pyytlounge calls state 0 "Buffering", but for YouTube 0 means "ended".
STOPPED = (State.Stopped, State.Buffering)
# "Loading" doesn't count as started: a video stuck there would block the queue.
STARTED = (State.Playing, State.Paused)


class TV(EventListener):
    def __init__(self, playlist: Playlist, clock=time.monotonic):
        super().__init__()
        self.playlist = playlist
        self.clock = clock
        self.api = YtLoungeApi("Rocola Casera", self, api_log)
        self.connected = False
        self._skipped = ("", 0.0)
        self._dropped = asyncio.Event()
        self._running: asyncio.Task | None = None  # the current session
        self._skip = False
        self._reset()

    # --- state of the current song ---

    def _reset(self):
        self._started = False
        self._ended = False
        self._state = State.Stopped
        self._video = None
        self._pos = self._duration = 0.0
        self._pos_at = self._last_sign = self.clock()
        self._stopped_at = None
        self._sends = 0

    @property
    def skipped(self) -> str:
        """Title of a song that wouldn't play, for one minute."""
        title, since = self._skipped
        return title if self.clock() - since < 60 else ""

    @property
    def paused(self) -> bool:
        return self._started and self._state == State.Paused

    @property
    def progress(self) -> tuple[float, float]:
        """Current second and duration; zeros if it hasn't started yet."""
        return (min(self._position(), self._duration), self._duration) if self._started else (0, 0)

    def _position(self) -> float:
        elapsed = self.clock() - self._pos_at if self._state == State.Playing else 0
        return self._pos + elapsed

    def _record(self, state, pos, duration):
        if state in STOPPED:
            # The position before stopping tells whether it was the end; the event itself usually says zero.
            if self._stopped_at is None:
                self._pos, self._pos_at = self._position(), self.clock()
                self._stopped_at = self.clock()
        else:
            self._stopped_at = None
            if pos is not None:
                self._pos, self._pos_at = pos, self.clock()
            self._duration = duration or self._duration
        self._state = state

    def _record_event(self, event):
        if event.state in STARTED:
            self._started = True
        if self._started:
            self._record(event.state, event.current_time, event.duration)

    async def now_playing_changed(self, event):
        current = self.playlist.playing
        self._video = event.video_id
        if not current:
            return
        if event.video_id == current["id"]:
            self._record_event(event)
        elif self._started:
            if event.video_id:
                self._ended = True  # YouTube already moved on to another video
            else:
                self._record(State.Stopped, None, None)

    async def playback_state_changed(self, event):
        current = self.playlist.playing
        if current and self._video == current["id"]:
            self._record_event(event)

    async def _ad_showing(self, _event):
        self._last_sign = self.clock()
        if self._stopped_at is not None:
            self._stopped_at = self.clock()

    ad_state_changed = _ad_showing
    ad_playing_changed = _ad_showing

    async def disconnected(self, event):
        self.connected = False

    # --- commands ---

    async def _command(self, name: str, data: dict | None = None) -> bool:
        try:
            if await asyncio.wait_for(self.api._command(name, data), 10):
                return True
        except Exception as e:
            log.warning("The TV didn't get '%s': %s", name, type(e).__name__)
        self.connected = False
        self._dropped.set()
        return False

    async def _send(self):
        song = self.playlist.playing
        self._sends += 1
        self._last_sign = self.clock()
        log.info("Now on the TV: %s (%s)", song["title"], song["name"])
        # Some devices ignore a bare videoId, so the full set of fields goes along.
        await self._command("setPlaylist", {
            "videoId": song["id"], "videoIds": song["id"], "currentIndex": 0,
            "currentTime": 0, "listId": "", "audioOnly": "false",
        })

    async def skip(self):
        self._skip = True
        await self.check()

    async def pause(self):
        await self._command("pause")

    async def resume(self):
        await self._command("play")

    async def check(self):
        """Runs every second. The only place that moves on to the next song."""
        if not self.connected:
            return
        now = self.clock()
        skip, self._skip = self._skip, False

        if not self.playlist.playing:
            if self.playlist.waiting:
                await self._advance()
        elif skip:
            await self._advance()
            if not self.playlist.playing:
                await self._command("pause")
        elif not self._started:
            if self._sends == 0:
                await self._send()
            elif now - self._last_sign > START_TIMEOUT:
                if self._sends < 2:
                    await self._send()
                else:
                    title = self.playlist.playing["title"]
                    self._skipped = (title, now)
                    log.warning("'%s' wouldn't play on the TV, so it was skipped.", title)
                    await self._advance()
        elif self._ended or self._finished(now):
            await self._advance()

    def _finished(self, now) -> bool:
        if self._stopped_at is not None:
            near_end = self._duration and self._pos >= self._duration - END_MARGIN
            return now - self._stopped_at >= (1 if near_end else STOP_GRACE)
        return bool(self._duration) and self._position() > self._duration + END_DELAY

    async def _advance(self):
        self._reset()
        if self.playlist.next():
            await self._send()

    # --- connection ---

    async def _session(self):
        """One full connection to the TV; returns when it drops."""
        await self.api.refresh_auth()
        if not await self.api.is_available() or not await self.api.connect():
            return
        self._dropped.clear()
        # If the song was already playing, the TV confirms it within these seconds and it isn't restarted.
        self._reset()
        self._sends = 1 if self.playlist.playing else 0
        self._last_sign = self.clock() - START_TIMEOUT + 6
        self.connected = True
        log.info("Connected to the TV: %s", self.api.screen_name)
        await self._command("getNowPlaying")
        listening = asyncio.create_task(self.api.subscribe())
        dropped = asyncio.create_task(self._dropped.wait())
        try:
            while self.connected:
                await asyncio.wait({listening, dropped}, timeout=20, return_when=asyncio.FIRST_COMPLETED)
                if listening.done():
                    listening.result()
                    if not self.api.connected():
                        return
                    listening = asyncio.create_task(self.api.subscribe())
                    await asyncio.sleep(0.5)
                elif self.connected:
                    await self._command("getNowPlaying")
        finally:
            self.connected = False
            for task in (listening, dropped):
                task.cancel()
            await asyncio.gather(listening, dropped, return_exceptions=True)

    async def link(self, code: str) -> bool:
        """Switches to another TV. If the code doesn't work, the current one stays."""
        previous = self.api.store_auth_state()
        try:
            await asyncio.wait_for(self.api.pair(code), 15)
        except Exception:
            self.api.load_auth_state(previous)
            return False
        self._stop_session()
        return True

    async def unlink(self):
        """Forgets the TV. The queue stays for whichever TV is linked next."""
        try:
            if self.api.connected():
                await asyncio.wait_for(self.api.disconnect(), 5)
        except Exception as e:
            log.warning("The TV didn't get the goodbye: %s", type(e).__name__)
        self._stop_session()
        self.api.load_auth_state(AuthState().serialize())

    def _stop_session(self):
        # Cancelled rather than left to finish: a pending reply would bring the previous TV back.
        if self._running:
            self._running.cancel()
        self.connected = False

    async def keep_connected(self):
        reported = False
        while True:
            if not self.api.paired():
                await asyncio.sleep(1)
                continue
            lasted = False
            start = self.clock()
            self._running = asyncio.create_task(self._session())
            try:
                await asyncio.wait({self._running})
            finally:
                self._running.cancel()
            if self._running.cancelled():  # another TV was linked, or this one was removed
                self.api._connection_lost()
                reported = False
                continue
            if e := self._running.exception():
                log.warning("TV connection: %s", type(e).__name__)
            else:
                lasted = self.clock() - start > 15
            if lasted:
                reported = False
            if not reported:
                log.info("Can't reach the TV. Is the YouTube app open? Still trying.")
                reported = True
            self.api._connection_lost()
            await asyncio.sleep(5)

    async def watch(self):
        while True:
            try:
                await self.check()
            except Exception:
                log.exception("Error while checking the queue")
            await asyncio.sleep(1)
