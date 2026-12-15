"""Model catalog: what each model accepts, as data.

The UI form, the CLI and request validation are all built from these specs,
so supporting a new model (or a new setting) means adding an entry here.
Schemas follow https://docs.higgsfield.ai/docs/models/seedance-2-5 — the
API rejects unknown fields, so only declared params are ever sent.
"""

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

Kind = Literal["text", "int", "bool", "choice", "media", "media_list"]
MediaType = Literal["image", "video", "audio"]


@dataclass(frozen=True)
class Param:
    name: str
    label: str
    kind: Kind
    default: Any = None
    required: bool = False
    choices: tuple = ()
    min: int | None = None   # int: value range; media_list: item count
    max: int | None = None
    media: MediaType | None = None
    help: str = ""


@dataclass(frozen=True)
class ModelSpec:
    key: str            # short name used in the CLI / UI
    id: str             # provider application id
    label: str
    description: str
    params: tuple[Param, ...]
    provider: str = "higgsfield"
    requires_any: tuple[str, ...] = ()   # at least one of these must be set

    def to_dict(self) -> dict:
        return asdict(self)


class ValidationError(ValueError):
    pass


# ---- shared params ---------------------------------------------------------

RESOLUTIONS = ("480p", "720p", "1080p")
ASPECTS = ("16:9", "9:16", "1:1", "4:3", "3:4", "21:9")

PROMPT = Param("prompt", "Prompt", "text", required=True)
PROMPT_OPT = Param("prompt", "Prompt", "text")
DURATION = Param("duration", "Duration (s)", "int", default=5, min=4, max=30,
                 help="Longer videos cost more.")
RESOLUTION = Param("resolution", "Resolution", "choice", default="720p", choices=RESOLUTIONS,
                   help="Higher resolution costs more.")
ASPECT = Param("aspect_ratio", "Aspect ratio", "choice", default="16:9", choices=ASPECTS)
AUDIO = Param("generate_audio", "Generate audio", "bool", default=True)
BITRATE = Param("bitrate_mode", "Bitrate", "choice", default="high", choices=("standard", "high"))
IMAGE_REFS = Param("image_urls", "Reference images", "media_list", media="image", min=1, max=30)
VIDEO_REFS = Param("video_urls", "Reference videos", "media_list", media="video", min=1, max=10)
AUDIO_REFS = Param("audio_urls", "Reference audio", "media_list", media="audio", min=1, max=10)

SEEDANCE = "bytedance/seedance-2.5"

MODELS: dict[str, ModelSpec] = {m.key: m for m in [
    ModelSpec(
        "text-to-video", f"{SEEDANCE}/text-to-video", "Text → Video",
        "Generate a video from the prompt alone. Uploaded files are NOT used: "
        "use References → Video or the Edit tab to include images or videos.",
        (PROMPT, DURATION, RESOLUTION, ASPECT, AUDIO, BITRATE,
         Param("output_format", "Format", "choice", default="mp4", choices=("mp4", "mov"))),
    ),
    ModelSpec(
        "image-to-video", f"{SEEDANCE}/image-to-video", "Image → Video",
        "Animate a start image, optionally towards an end image. Framing follows the image.",
        (Param("image_url", "Start image", "media", required=True, media="image"),
         Param("end_image_url", "End image (optional)", "media", media="image"),
         PROMPT_OPT, DURATION, RESOLUTION, AUDIO, BITRATE),
    ),
    ModelSpec(
        "reference-to-video", f"{SEEDANCE}/reference-to-video", "References → Video",
        "New video guided by reference images, videos and/or audio (characters, style, motion).",
        (PROMPT_OPT, IMAGE_REFS, VIDEO_REFS, AUDIO_REFS, DURATION, RESOLUTION, ASPECT, AUDIO, BITRATE),
        requires_any=("image_urls", "video_urls", "audio_urls"),
    ),
    ModelSpec(
        "video-edit", f"{SEEDANCE}/video-edit", "Video Edit",
        "Edit a source video (e.g. swap in a character from reference images). "
        "Duration and framing follow the source video.",
        (PROMPT,
         Param("video_url", "Source video", "media", required=True, media="video"),
         IMAGE_REFS,
         Param("video_urls", "Extra reference videos", "media_list", media="video", min=1, max=9),
         AUDIO_REFS, RESOLUTION, AUDIO, BITRATE),
    ),
]}


def get_model(key: str) -> ModelSpec:
    try:
        return MODELS[key]
    except KeyError:
        raise ValidationError(f"Unknown model '{key}'. Options: {', '.join(MODELS)}") from None


def _empty(v: Any) -> bool:
    return v is None or v == "" or v == []


def validate(spec: ModelSpec, values: dict[str, Any]) -> dict[str, Any]:
    """Return clean, typed arguments for `spec`, or raise ValidationError.

    Unknown keys are dropped, missing optional params fall back to defaults.
    Media values stay as given (URL / path / upload name); the job runner
    turns them into provider URLs.
    """
    out: dict[str, Any] = {}
    for p in spec.params:
        v = values.get(p.name)
        if _empty(v):
            v = p.default
        if _empty(v):
            if p.required:
                raise ValidationError(f"'{p.label}' is required")
            continue

        try:
            if p.kind == "int":
                v = int(v)
                if (p.min is not None and v < p.min) or (p.max is not None and v > p.max):
                    raise ValidationError(f"'{p.label}' must be between {p.min} and {p.max}")
            elif p.kind == "bool":
                v = v if isinstance(v, bool) else str(v).strip().lower() in ("1", "true", "yes", "y", "on")
            elif p.kind == "choice":
                v = str(v)
                if v not in p.choices:
                    raise ValidationError(f"'{p.label}' must be one of {', '.join(p.choices)}")
            elif p.kind == "media_list":
                v = [s.strip() for s in (v.split(",") if isinstance(v, str) else v) if str(s).strip()]
                if not v:
                    continue
                if p.max is not None and len(v) > p.max:
                    raise ValidationError(f"'{p.label}' allows at most {p.max} items")
            else:  # text, media
                v = str(v).strip()
                if not v:
                    if p.required:
                        raise ValidationError(f"'{p.label}' is required")
                    continue
        except (TypeError, ValueError) as e:
            if isinstance(e, ValidationError):
                raise
            raise ValidationError(f"Invalid value for '{p.label}': {v!r}") from None
        out[p.name] = v

    if spec.requires_any and not any(k in out for k in spec.requires_any):
        labels = [p.label for p in spec.params if p.name in spec.requires_any]
        raise ValidationError(f"Add at least one of: {', '.join(labels)}")
    return out


def media_params(spec: ModelSpec) -> list[Param]:
    return [p for p in spec.params if p.kind in ("media", "media_list")]
