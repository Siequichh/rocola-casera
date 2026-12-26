"""The song queue: turns, limits and a copy on disk."""

import json
import os
from pathlib import Path


class NotAllowed(Exception):
    """The request can't go ahead. The message is shown to the guest, translated in web/es.js."""


class Playlist:
    def __init__(self, path: Path | None = None):
        self.path = path
        self.max_per_person = 3  # changed from the panel settings
        self.waiting: list[dict] = []
        self.playing: dict | None = None
        self.round = 1
        self.last_turn: dict[str, int] = {}  # guest -> round of their last song that played
        self.serial = 0
        if path and path.exists():
            self.__dict__.update(json.loads(path.read_text(encoding="utf-8")))

    def _save(self):
        if not self.path:
            return
        data = {k: v for k, v in self.__dict__.items() if k not in ("path", "max_per_person")}
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, self.path)

    def add(self, song: dict, guest: str, name: str) -> dict:
        queued = self.waiting + ([self.playing] if self.playing else [])
        if any(s["id"] == song["id"] for s in queued):
            raise NotAllowed("That song is already in the queue.")
        mine = [s for s in self.waiting if s["guest"] == guest]
        if len(mine) >= self.max_per_person:
            raise NotAllowed("You've reached the limit of songs waiting. When one of yours plays, you can add another.")
        # Each song lands one round after that guest's previous one, so people alternate.
        previous = max([s["turn"] for s in mine] + [self.last_turn.get(guest, 0)])
        self.serial += 1
        new = {**song, "n": self.serial, "guest": guest, "name": name, "turn": max(self.round, previous + 1)}
        self.waiting.append(new)
        self.waiting.sort(key=lambda s: (s["turn"], s["n"]))
        self._save()
        return new

    def remove(self, n: int, guest: str, host: bool = False):
        for song in self.waiting:
            if song["n"] == n and (host or song["guest"] == guest):
                self.waiting.remove(song)
                self._save()
                return
        raise NotAllowed("That song is no longer in the queue.")

    def next(self) -> dict | None:
        self.playing = self.waiting.pop(0) if self.waiting else None
        if self.playing:
            self.round = self.playing["turn"]
            self.last_turn[self.playing["guest"]] = self.round
        self._save()
        return self.playing
