# Nightbox · lofi radio 🌙

Free 24/7 lofi radio in the browser — chill, jazzy & sleep beats to relax to.
Multiple stations, a real ambient-sound mixer, a live audio visualizer, and a
sleep timer. Ships as a static web app and as an Android APK wrapper.

## Features

- **7 lofi stations** — Midnight Chill, Deep Sleep, Chillhop, Groove Salad,
  Fluid, Drone Zone, Deep Focus (streamed; swap the URLs in `app.js` anytime).
- **Ambient mixer** — layer up to 28 real recordings (rain, waves, fire,
  crickets, train, café/airport ambience, …) over the music, each with its own
  volume. All loops are seamless and loudness-normalized.
- **Live visualizer** — Web Audio frequency visualization synced to playback.
- **Sleep timer** — auto fade-out/stop after a set duration.
- **Persists your setup** — station, volumes, and mix are saved to
  `localStorage`.
- **Installable** — PWA icon set plus a signed Android APK.

## Project layout

```
index.html            App shell / markup
styles.css            Styles
app.js                All app logic (stations, mixer, visualizer, timer)
moon.jpg              Background art
favicon.*, icon-*.png, apple-touch-icon.png   Icon / favicon set
static/sounds/        28 ambient .ogg loops + CREDITS.txt (sources & licenses)
static/app/           Nightbox.apk (published download)
android/              Android APK build (manual, gradle-free)
```

## Run locally

It's a static site — serve the project root with any static file server:

```bash
python3 -m http.server 8000
# then open http://localhost:8000
```

(Opening `index.html` directly via `file://` also mostly works, but a local
server avoids audio/CORS quirks.)

## Sound credits & licensing

All ambient recordings in `static/sounds/` are **Public Domain / CC0** and free
to use, including in shipped/commercial products. They were sourced from the
Internet Archive and processed (trimmed, normalized to ~-20 LUFS, crossfaded
into seamless loops) with ffmpeg. See
[`static/sounds/CREDITS.txt`](static/sounds/CREDITS.txt) for full provenance.

The radio stations are third-party streams (Zeno.fm, SomaFM, FluxFM, ILoveMusic)
played by URL; they are not redistributed here.

## Android build

The APK is built without gradle (friendly to low-RAM servers) via
[`android/build.sh`](android/build.sh). The signing keystore
(`android/nightbox.keystore`) and the password are **not** committed — the
script reads the password from the `KS_PASS` environment variable:

```bash
KS_PASS=your-keystore-password ./android/build.sh
```

> ⚠️ Keep `nightbox.keystore` backed up somewhere safe and out of git. Losing it
> means you can no longer publish signed updates for the same app.
