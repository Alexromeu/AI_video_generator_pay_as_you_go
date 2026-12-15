#python -m pip install higgsfield-client python-dotenv

from dotenv import load_dotenv
import higgsfield_client
import time
import random
import secrets
from datetime import datetime
import requests
import os
from urllib.parse import urlparse, unquote

load_dotenv(".env")

MODEL = "bytedance/seedance-2.5/text-to-video"
# Video + character image(s) -> video. Requires `prompt` and `video_url`.
VIDEO_EDIT_MODEL = "bytedance/seedance-2.5/video-edit"

# Gallery files served by image_viewer_for_AI at http://localhost:8000/public/<name>
GALLERY_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "image_viewer_for_AI", "src", "public")
LOCAL_HOSTS = ("localhost", "127.0.0.1", "0.0.0.0")

ADJECTIVES = [
    "crimson", "silent", "golden", "cosmic", "frozen", "electric", "hidden", "lunar",
    "neon", "rapid", "velvet", "wild", "ancient", "bright", "misty", "solar",
]
NOUNS = [
    "falcon", "river", "comet", "forest", "tiger", "canyon", "ember", "harbor",
    "glacier", "orbit", "phoenix", "meadow", "storm", "lantern", "wave", "summit",
]

def random_gen(ext: str = "mp4") -> str:
    """Return a unique video filename, e.g. video_2026-10-15_14-32-07_crimson-falcon-a3f9.mp4"""
    date = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    words = f"{random.choice(ADJECTIVES)}-{random.choice(NOUNS)}"
    return f"video_{date}_{words}-{secrets.token_hex(2)}.{ext}"

def input_prompt() -> str: 
    return input("> ")

def status_message(status):
    messages = {
        "queued": "The request is waiting to start and may still be canceled.",
        "in_progress": "Generation has started and can no longer be canceled.",
        "completed": "Output URLs are available in the response.",
        "failed": "Generation failed. The response may include an error.",
        "nsfw": "Input or output was rejected by content moderation.",
        "canceled": "The request was canceled before processing started.",
    }
    return messages.get(status, f"Unknown status: {status}")

def print_status(status):
    print(status_message(status))

def wait_for_completion(request_id, delay=2, on_status=print_status):
    names = {
        higgsfield_client.Queued: "queued",
        higgsfield_client.InProgress: "in_progress",
        higgsfield_client.Completed: "completed",
        higgsfield_client.Failed: "failed",
        higgsfield_client.NSFW: "nsfw",
        higgsfield_client.Cancelled: "canceled",
    }

    while True:
        status = names[type(higgsfield_client.status(request_id))]
        on_status(status)
        if status == "completed":
            return status
        if status in ("failed", "nsfw", "canceled"):
            raise RuntimeError(status_message(status))
        time.sleep(delay)

OUTPUT_DIR = "/home/alexromeu/Downloads"

def resolve_media(src: str) -> str:
    """Return a URL Higgsfield can download.

    Public URLs pass through unchanged. Local file paths and localhost gallery
    URLs (which Higgsfield's servers cannot reach) are uploaded first.
    """
    src = src.strip()
    parsed = urlparse(src)
    if parsed.scheme in ("http", "https"):
        if parsed.hostname not in LOCAL_HOSTS:
            return src
        path = os.path.join(GALLERY_DIR, os.path.basename(unquote(parsed.path)))
    else:
        path = os.path.expanduser(src)

    if not os.path.isfile(path):
        raise FileNotFoundError(f"File not found: {path}")
    print(f"Uploading {os.path.basename(path)}...")
    return higgsfield_client.upload_file(path)


def generate_video(prompt, duration=5, yes_audio=True, image_urls=None, on_status=print_status, video_url=None) -> str:
    """Generate a video and download it to OUTPUT_DIR. Returns the saved file path.

    With `video_url`, edits that video instead (e.g. puts the character from
    `image_urls` into it); `duration` is then taken from the source video.
    """
    if not prompt:
        raise ValueError("--Prompt Error--")
    image_urls = [resolve_media(u) for u in (image_urls or [])]

    if video_url:
        model = VIDEO_EDIT_MODEL
        arguments = {
            "prompt": prompt,
            "video_url": resolve_media(video_url),
            "resolution": "720p",
        }
        if image_urls:
            arguments["image_urls"] = image_urls
    else:
        model = MODEL
        arguments = {
            "prompt": prompt,
            "duration": duration,
            "resolution": "720p",
            "aspect_ratio": "16:9",
            "output_format": "mp4",
            "generate_audio": yes_audio,
        }
        if len(image_urls) == 1:
            arguments["image_url"] = image_urls[0]
        elif len(image_urls) > 1:
            arguments["image_urls"] = image_urls

    result = higgsfield_client.subscribe(model, arguments=arguments)
    print(result)
    request_id = result.get("request_id")

    wait_for_completion(request_id, on_status=on_status)

    url = result.get("video", {}).get("url")
    print(f"Output URL: {url}")
    print(result)

    resp = requests.get(url)
    resp.raise_for_status()
    out_path = f"{OUTPUT_DIR}/{random_gen()}"
    with open(out_path, "wb") as f:
        f.write(resp.content)
    print(f"Saved to: {out_path}")
    return out_path

def main():
    prompt = input("Input prompt> ")
    yes_audio = True
    image_urls = []
    duration = 5

    video_url = input("Source video to edit (URL or file path, empty for none): ").strip() or None

    if not video_url:
        if input("Remove Audio? (y/n): ").strip().lower() in ("y", "yes"):
            yes_audio = False
        duration = int(input("Duration of the Video? (seconds): "))

    while True:
        include_img = input("Include an image? (y/n): ").strip().lower()
        if include_img not in ("y", "yes"):
            break

        img_url = input("Enter the URL or file path for the image: ").strip()
        if img_url:
            image_urls.append(img_url)

        another = input("Add another image? (y/n): ").strip().lower()
        if another not in ("y", "yes"):
            break

    if not prompt:
        return "--Prompt Error--"

    generate_video(prompt, duration, yes_audio, image_urls, video_url=video_url)


if __name__ == "__main__":
    print("""
        =============================================================================
        TESTING APPLICATION
        =============================================================================
        Description: A lightweight test script for experimenting with AI Video generatin API.
        Author: Alexander Romeu
        Created: 2026-10-14
        =============================================================================
    """)

    main()