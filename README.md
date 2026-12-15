# vidgen

A local AI video maker for personal use. It runs ByteDance Seedance 2.5 through the
[Higgsfield API](https://docs.higgsfield.ai), which is **pay-as-you-go**: you top up a
balance and pay per generation, with no subscription. Failed and moderation-rejected jobs
are not charged.

One Python process serves a web UI on `127.0.0.1`. You can also use the CLI.

## Setup

```bash
uv sync
```

Add your key to `.env` (get it from https://console.higgsfield.ai):

```
HF_KEY=your_key_id:your_key_secret
```

Optional settings for `.env`:

| Variable | Default | |
| --- | --- | --- |
| `VIDGEN_OUTPUT_DIR` | `~/Downloads` | where finished videos are saved |
| `VIDGEN_DATA_DIR` | `./data` | uploaded media and job history |
| `VIDGEN_PORT` | `8000` | web UI port |
| `VIDGEN_POLL_SECONDS` | `3` | status polling interval |

## Use

### Web UI

```bash
uv run python -m vidgen serve            # add --reload to restart automatically when the code changes
```

Open http://127.0.0.1:8000.

1. Upload images, videos or audio to the media library.
2. Pick a model. The form shows only the settings that model accepts.
3. Choose your reference media and click **Generate**.

The job list shows live status and plays each finished video. **Reuse settings** loads a
previous job back into the form.

#### Edit video tab

A step-by-step workflow for editing your own clips (http://127.0.0.1:8000/#edit):

1. **Source video:** pick the clip to edit. The preview shows its length and size; the
   output keeps both. Clips over 30 s are trimmed. **Trim** cuts a shorter test clip on your
   computer with ffmpeg, which is free: set the start and end (or click *⟵ now* to use the
   player's position), then click *Trim to new clip*. The new clip goes into the library and
   becomes the source; the original is kept.
2. **References:** character or outfit images (up to 30). Extra reference videos and audio
   are under *More references*.
3. **Describe the edit:** write what should change. Preset buttons (*Swap character*,
   *Change background*, *Change outfit*, *Restyle*, *Match scene*) add starter text.
   *Keep original motion* (on by default) adds an instruction to keep the movement,
   camera and timing. The box below shows the exact prompt that will be sent.
4. **Output:** resolution, audio and bitrate. Try 480p first, since it costs less.

Each result is shown **before / after**. **Edit this result** makes the result the new
source, so you can build an edit up in steps (swap the character, then change the
background, and so on).

### CLI

```bash
uv run python -m vidgen models     # every model and setting, with allowed values
uv run python -m vidgen generate -m text-to-video -p "a cat surfing at sunset" \
    --set duration=8 --set resolution=1080p --set aspect_ratio=9:16
uv run python -m vidgen generate -m image-to-video -p "slow push-in" \
    --set image_url=~/pic.png --set end_image_url=~/pic2.png
uv run python -m vidgen generate -m video-edit -p "replace the man with the character" \
    --set video_url=~/gym.mp4 --set image_urls=~/char1.png,~/char2.png
uv run python -m vidgen jobs       # history
```

Media values can be local paths, public URLs, or file names from the media library.
Local files are uploaded to Higgsfield automatically.

## Models

| Key | What it does | Main settings |
| --- | --- | --- |
| `text-to-video` | prompt → video | duration 4–30 s, 480p/720p/1080p, aspect ratio, audio, bitrate, mp4/mov |
| `image-to-video` | animate a start image, optionally ending on an end image | duration, resolution, audio |
| `reference-to-video` | new video guided by up to 30 images, 10 videos and 10 audio clips | duration, resolution, aspect ratio, audio |
| `video-edit` | edit a source video, e.g. swap in a character from reference images | resolution, audio (duration follows the source) |

## Layout

```
vidgen/
  config.py        settings from .env
  catalog.py       model specs + validation (add models/settings here)
  providers/       API backends behind one interface (base.py, higgsfield.py)
  media.py         local media library, resolving references to uploadable URLs
  jobs.py          job runner + persisted history (data/jobs.json)
  server.py        FastAPI app (UI, uploads, jobs)
  cli.py           command line
  static/          web UI (plain HTML/JS, form generated from the catalog)
```

- **New model or setting:** add a `ModelSpec` or `Param` in `catalog.py`. The UI, CLI and
  validation pick it up automatically.
- **New provider (fal.ai, Replicate, …):** subclass `Provider` in `providers/`, register it
  in `providers/__init__.py`, and set `provider=` on its models.
- **Job history:** every job is saved to `data/jobs.json`. If the app stops mid-generation,
  the job resumes on the next start, so a paid video isn't lost.

The previous prototype (`main.py`, `api.py`, `exec.c`, `image_viewer_for_AI/`) is no longer
used by vidgen and can be deleted.
