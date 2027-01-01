# Rocola Casera

[![tests](https://github.com/Siequichh/rocola-casera/actions/workflows/tests.yml/badge.svg)](https://github.com/Siequichh/rocola-casera/actions/workflows/tests.yml)
[Español](README.es.md)

**Let your guests pick the music.** They scan a QR code, search for a song on their phone, and it plays in the YouTube
app on your TV. Everyone gets a turn, and you can skip the bad ones.

**Download:** [Windows](https://github.com/Siequichh/rocola-casera/releases/latest/download/Rocola-Casera-Windows.exe) ·
[Mac, Apple silicon](https://github.com/Siequichh/rocola-casera/releases/latest/download/Rocola-Casera-Mac-Apple-Silicon.zip) ·
[Mac, Intel](https://github.com/Siequichh/rocola-casera/releases/latest/download/Rocola-Casera-Mac-Intel.zip) ·
[Linux: run from source](#run-from-source)

![Host panel: the song playing with its record, the queue and the QR code](docs/panel-en.png)

<p>
  <img src="docs/search-en.png" width="270" alt="Phone: search results">
  <img src="docs/turn-en.png" width="270" alt="Phone: two songs before yours">
</p>

- **Nothing to install for guests:** no app and no account, just the phone's camera and browser.
- **Nothing plugged into the TV:** it works with the YouTube app you already have on your smart TV or TV box.
- **Fair turns:** if someone adds three songs in a row, other guests' songs go in between.
- **You're in charge:** pause, skip or remove songs from your computer or your phone.
- **A sheet to print:** put the QR code on the wall or the snack table.
- **English and Spanish:** each phone sees its own language, or you choose one for everybody.

*Rocola* is what we call a jukebox in Peru; *casera* means homemade.

## How it works

A computer on your home WiFi runs a small web server. Guests open it from their phones, and the server tells the
TV's YouTube app what to play, the same way a phone does when you link it with a TV code.

## Getting started

You need a TV or TV box with the YouTube app, a Windows or Mac computer, and everything on the same home WiFi (guest
networks usually block this). There's nothing to install: the download is the whole program.

1. **Open the program.** Your panel opens in the browser. The first time, your computer will ask a few things:
   - *Windows protected your PC*: click **More info**, then **Run anyway**.
   - *Windows Firewall*: click **Allow**. Otherwise phones can't reach your computer.
   - *Mac says it can't be opened*: go to System Settings > Privacy & Security and click **Open Anyway**.

   The first and last warnings show up because the app isn't signed with a paid certificate. If you'd rather not trust
   it, the code is all here and you can [run it from source](#run-from-source).
2. **Link your TV.** Open YouTube on the TV, go to Settings > **Link with TV code**, and type the code into the panel.
   You only do this once.
3. **Share the QR code.** Guests scan it from your screen or from the printed sheet.

![Panel asking for the TV code](docs/connect-en.png)

Keep the computer plugged in, with the lid open. When the party's over, click **Turn off Rocola Casera** in the panel.
Closing the browser doesn't stop it; open the program again to get the panel back.

## Karaoke night

Ask guests to add "karaoke" to their search, for example `dancing queen karaoke`. The lyrics show up on the TV, and the
queue tells each singer how many songs are left before theirs. For strict one-song turns, set "Songs waiting per person"
to 1. It only plays the videos: microphones and scoring are up to you.

## When someone picks a terrible song

- **On the computer:** press "Skip to the next song" in the panel.
- **On your phone:** open "Control from my phone" in the panel and scan that private QR code. Your phone opens the same
  panel, and the "Panel" link brings you back from the song page. Don't share it: anyone who has it controls everything.

## Settings

<img src="docs/settings-en.png" width="300" align="right" alt="Settings: party name, TV name, language, songs per person and longest song">

- **Party name:** shown to guests and on the printed sheet.
- **What you call the TV:** for example "the living room TV".
- **Language:** English, Spanish, or whatever each phone uses. There's also a quick switch at the top of the panel.
- **Songs waiting per person:** how many each guest can have in the queue. Starts at 3.
- **Longest song:** longer videos don't show up in the search. Starts at 12 minutes.

To use a different TV, or to remove the one you linked, click **Change TV** at the top of the panel.

<br clear="right">

## Printing the QR sheet

<img src="docs/sheet-en.png" width="230" align="right" alt="Printed sheet with the QR code">

Click **Print the QR sheet** in the panel. It fits on one A4 page.

The QR code contains your computer's local address, for example `192.168.1.20`. If that address changes, the sheet stops
working, so reserve it in your router first (look for "DHCP reservation").

<br clear="right">

## Troubleshooting

- **Phones can't open the page:** check that they're on the home WiFi, not on mobile data. On Windows, check that
  the firewall allows Rocola Casera.
- **The panel keeps looking for the TV:** open YouTube on the TV. The queue is saved and picks up where it left off.
- **Songs get cut off, or the next one takes too long:** adjust the times at the top of `tv.py`.
- **Search stopped working:** YouTube changed something. Download the latest version, or from source run
  `.venv\Scripts\python -m pip install -U yt-dlp`

## Security

The server only accepts connections from private network addresses, and only the host link can control playback. It uses
plain HTTP, so run it on a network you trust and don't expose it to the internet.
Your TV link and host key stay on your computer: in `%LOCALAPPDATA%\Rocola Casera` on Windows, in
`~/Library/Application Support/Rocola Casera` on Mac, or in `data/` when you run it from source. Don't share them.

## Run from source

You need [Python 3.12 or newer](https://www.python.org/downloads/). On Windows, double-click `run.cmd`. On Linux or Mac:

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    .venv/bin/python server.py

Options: `--port 8080` uses another port, `--clear` starts with an empty queue, `--no-browser` doesn't open the panel.

## For developers

| File | What's in it |
|---|---|
| `playlist.py` | The queue: turns, limits, saving to disk |
| `tv.py` | Talks to the TV and works out when a song ends |
| `server.py` | Web server, search, settings |
| `web/` | Guest page, host panel and printable sheet, in plain HTML, CSS and JS |
| `web/es.js` | Spanish text, keyed by the English original |

Run the tests with `.venv\Scripts\python -m unittest`. Pushing a tag like `v1.0.0` builds the Windows and Mac apps and
publishes the release. Bug reports are welcome, especially with the TV or TV box model
you tried it on.

## Credits

TV control comes from [pyytlounge](https://github.com/FabioGNR/pyytlounge), search from
[yt-dlp](https://github.com/yt-dlp/yt-dlp), and QR codes from [segno](https://github.com/heuer/segno).
Fonts: Sofia Sans and Sofia Sans Extra Condensed (SIL Open Font License).

It relies on an unofficial YouTube protocol, so it can break if YouTube changes it. It doesn't block ads.
This project is not affiliated with YouTube or Google. The songs and covers in the screenshots are made up.

## License

[GPL-3.0](LICENSE), the same as pyytlounge.
