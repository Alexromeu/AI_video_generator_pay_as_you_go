"""Command line entry point.

    uv run python -m vidgen serve                 # web UI on http://127.0.0.1:8000
    uv run python -m vidgen serve --reload        # same, restarting when the code changes
    uv run python -m vidgen models                # list models and their settings
    uv run python -m vidgen generate -m text-to-video -p "a cat surfing" \\
        --set duration=8 --set resolution=1080p --set aspect_ratio=9:16
    uv run python -m vidgen generate -m image-to-video -p "slow zoom" --set image_url=~/pic.png
    uv run python -m vidgen generate -m video-edit -p "replace the man with the character" \\
        --set video_url=~/gym.mp4 --set image_urls=~/char1.png,~/char2.png
    uv run python -m vidgen jobs                  # history
"""

import argparse
import sys
from pathlib import Path

from .catalog import MODELS, ValidationError, get_model, validate


def cmd_serve(args) -> None:
    import uvicorn

    from .config import settings
    port = args.port or settings.port
    print(f"vidgen running at http://127.0.0.1:{port}")
    uvicorn.run("vidgen.server:app", host="127.0.0.1", port=port,
                reload=args.reload, reload_dirs=[str(Path(__file__).parent)] if args.reload else None)


def cmd_models(_args) -> None:
    for m in MODELS.values():
        print(f"\n{m.key}  ({m.id})\n  {m.description}")
        for p in m.params:
            bits = [p.kind + (f":{p.media}" if p.media else "")]
            if p.required:
                bits.append("required")
            if p.choices:
                bits.append("|".join(p.choices))
            if p.min is not None:
                bits.append(f"{p.min}-{p.max}")
            if p.default is not None:
                bits.append(f"default={p.default}")
            print(f"    {p.name:<16} {', '.join(bits)}")


def cmd_generate(args) -> None:
    from .config import settings
    from .jobs import JobRunner, JobStore

    values = dict(kv.split("=", 1) for kv in args.set)
    if args.prompt:
        values["prompt"] = args.prompt
    spec = get_model(args.model)
    params = validate(spec, values)
    print(f"{spec.id}\n{params}")

    runner = JobRunner(JobStore(settings.jobs_file), on_change=lambda j: print(f"[{j.status}] {j.message}"))
    job = runner.start(spec, params, background=False)
    if job.status != "done":
        sys.exit(1)
    print(f"Saved: {job.file}")


def cmd_jobs(_args) -> None:
    from .config import settings
    from .jobs import JobStore

    for j in JobStore(settings.jobs_file).all():
        print(f"{j.created}  {j.id}  {j.model:<20} {j.status:<12} {j.file or j.error or ''}")


def main() -> None:
    ap = argparse.ArgumentParser(prog="vidgen", description="Local pay-per-generation video maker")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("serve", help="run the web UI")
    s.add_argument("--port", type=int)
    s.add_argument("--reload", action="store_true", help="restart automatically when the code changes")
    s.set_defaults(fn=cmd_serve)

    sub.add_parser("models", help="list models and settings").set_defaults(fn=cmd_models)
    sub.add_parser("jobs", help="show job history").set_defaults(fn=cmd_jobs)

    g = sub.add_parser("generate", help="generate one video and wait for it")
    g.add_argument("-m", "--model", default="text-to-video", choices=list(MODELS))
    g.add_argument("-p", "--prompt")
    g.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                   help="any model setting; lists are comma separated (see `models`)")
    g.set_defaults(fn=cmd_generate)

    args = ap.parse_args()
    try:
        args.fn(args)
    except (ValidationError, ValueError) as e:
        sys.exit(f"Error: {e}")


if __name__ == "__main__":
    main()
