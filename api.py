# Run: uvicorn api:app --port 8001
# HTTP backend for image_viewer_for_AI: starts video generations and serves the results.

import os
import uuid

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from main import generate_video, status_message

app = FastAPI(title="Higgsfield Video API")

# The frontend is served by the Node server on port 8000
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://127.0.0.1:8000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory job store: job_id -> {status, message, path, error}
jobs: dict[str, dict] = {}


class GenerateRequest(BaseModel):
    prompt: str = Field(min_length=1)
    duration: int = Field(default=5, ge=1)
    audio: bool = True
    image_urls: list[str] = []
    video_url: str | None = None  # set to edit this video (video + character -> video)


def run_job(job_id: str, req: GenerateRequest):
    job = jobs[job_id]

    def on_status(status):
        job["status"] = status
        job["message"] = status_message(status)

    try:
        job["path"] = generate_video(
            req.prompt, req.duration, req.audio, req.image_urls,
            on_status=on_status, video_url=req.video_url,
        )
        job["status"] = "done"
        job["message"] = "Video ready."
    except Exception as e:
        job["status"] = "error"
        job["error"] = str(e)
        job["message"] = f"Generation failed: {e}"


@app.post("/generate")
def generate(req: GenerateRequest, background_tasks: BackgroundTasks):
    job_id = uuid.uuid4().hex
    jobs[job_id] = {"status": "submitted", "message": "Submitting request...", "path": None, "error": None}
    background_tasks.add_task(run_job, job_id, req)
    return {"job_id": job_id}


@app.get("/jobs/{job_id}")
def job_status(job_id: str):
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    return {
        "status": job["status"],
        "message": job["message"],
        "error": job["error"],
        "video_url": f"/jobs/{job_id}/video" if job["status"] == "done" else None,
        "filename": os.path.basename(job["path"]) if job["path"] else None,
    }

#The first asset is a video of me in gym doing a kind of pushups with an arm pull up muvement 1 dumbell in each hand, the second its an animated character, you goal: make the video with the animated character and make the background match the sceene, the movement MUST BE EXACT, will last 30 seconds. 
@app.get("/jobs/{job_id}/video")
def job_video(job_id: str):
    job = jobs.get(job_id)
    if job is None or not job["path"]:
        raise HTTPException(404, "Video not available")
    return FileResponse(job["path"], media_type="video/mp4", filename=os.path.basename(job["path"]))
