// Edit tab: a focused workflow for the video-edit model.
// Source video -> references -> instructions -> output, with before/after results
// and "edit this result" to chain edits. Uses helpers from app.js (el, api, state, renderParam...).

const Edit = (() => {
  const MODEL = "video-edit";
  const KEEP_MOTION = "Keep the original movement, body pose, camera angle and timing exactly the same as the source video.";
  const PRESETS = [
    ["Swap character", "Replace the person in the video with the character from the reference images."],
    ["Change background", "Replace the background with "],
    ["Change outfit", "Change the person's outfit to match the reference image."],
    ["Restyle", "Restyle the whole video as "],
    ["Match scene", "Match the lighting, colors and shadows of the new elements to the scene."],
  ];

  let spec = null;
  let v = {};                                   // video-edit params (except the prompt)
  const opts = { prompt: "", keepMotion: true }; // prompt pieces, combined on submit
  const cut = { start: 0, end: 5 };              // trim range for the source video (seconds)

  const param = (name) => spec.params.find((p) => p.name === name);
  const finalPrompt = () => [opts.prompt.trim(), opts.keepMotion ? KEEP_MOTION : ""].filter(Boolean).join(" ");
  const mediaSrc = (ref) => (/^https?:\/\//.test(ref) ? ref : `/uploads/${encodeURIComponent(ref)}`);

  function init() {
    spec = state.models.find((m) => m.key === MODEL);
    v = defaults(spec);
    render();
  }

  function step(n, title, ...children) {
    return el("div", { class: "step" }, el("h3", {}, el("span", { class: "num" }, n), title), ...children);
  }

  function sourcePreview() {
    if (!v.video_url) return null;
    const info = el("small", { class: "muted" }, "Loading video info…");
    const video = el("video", { src: mediaSrc(v.video_url), controls: true, preload: "metadata", class: "preview" });
    video.addEventListener("loadedmetadata", () => {
      const d = video.duration;
      const notes = [`${d.toFixed(1)} s · ${video.videoWidth}×${video.videoHeight}`, "the output keeps this length and framing"];
      if (d > 30) notes.push("⚠ longer than 30 s: only the first 30 s are used. Trim it below");
      if (d < 4) notes.push("⚠ shorter than 4 s: output is at least 4 s");
      info.textContent = notes.join(" · ");
      if (cut.end > d) cut.end = Math.round(d * 10) / 10;
      endIn.value = cut.end;
      updateLen();
    });
    return [video, info, trimControls(video)];
  }

  // Cut a shorter test clip locally (free) and use it as the source.
  let endIn, updateLen;
  function trimControls(video) {
    const len = el("span", { class: "muted small" });
    updateLen = () => { len.textContent = `→ ${Math.max(0, cut.end - cut.start).toFixed(1)} s clip`; };
    const num = (key) => {
      const i = el("input", { type: "number", min: 0, step: 0.1, value: cut[key], class: "num-in",
                              oninput: (e) => { cut[key] = parseFloat(e.target.value) || 0; updateLen(); } });
      const fromPlayer = el("button", { type: "button", class: "link small", title: "Use the player's current time",
        onclick: () => { cut[key] = Math.round(video.currentTime * 10) / 10; i.value = cut[key]; updateLen(); } }, "⟵ now");
      return [i, fromPlayer];
    };
    const [startIn, startBtn] = num("start");
    let endBtn;
    [endIn, endBtn] = num("end");
    const status = el("small", { class: "muted" });
    const btn = el("button", { type: "button", onclick: async () => {
      btn.disabled = true;
      status.textContent = "Trimming…";
      try {
        const { name } = await api(`/api/uploads/${encodeURIComponent(v.video_url)}/trim`, {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ start: cut.start, end: cut.end }),
        });
        v.video_url = name;
        cut.start = 0;
        await loadUploads();   // re-renders with the new clip selected
      } catch (err) {
        status.textContent = err.message;
        btn.disabled = false;
      }
    } }, "Trim to new clip");
    updateLen();
    const local = !/^https?:\/\//.test(v.video_url);
    return el("details", { class: "trim", open: true },
      el("summary", {}, "Trim (free, done on your computer)"),
      local ? [
        el("div", { class: "row" }, el("span", { class: "small" }, "Start"), startIn, startBtn,
                                    el("span", { class: "small" }, "End"), endIn, endBtn),
        el("div", { class: "row" }, btn, len),
        status,
        el("small", { class: "muted" }, "Makes a new clip in the media library; the original is kept. Shorter clips cost less."),
      ] : el("small", { class: "muted" }, "Only library videos can be trimmed. Upload the file first."));
  }

  function promptStep() {
    const ta = el("textarea", {
      placeholder: "What should change? e.g. Replace the man with the character from the reference image, and match the background to the gym.",
      oninput: (e) => { opts.prompt = e.target.value; preview.textContent = finalPrompt(); },
    });
    ta.value = opts.prompt;
    const preview = el("div", { class: "final-prompt" }, finalPrompt());
    const presets = el("div", { class: "chips" }, PRESETS.map(([label, text]) =>
      el("button", { type: "button", class: "chip-btn", onclick: () => {
        opts.prompt = (opts.prompt.trim() ? opts.prompt.trim() + " " : "") + text;
        render();
        const t = $("#edit textarea"); t.focus(); t.setSelectionRange(t.value.length, t.value.length);
      } }, "+ " + label)));
    const keep = el("label", { class: "row" },
      el("input", { type: "checkbox", checked: opts.keepMotion,
                    onchange: (e) => { opts.keepMotion = e.target.checked; preview.textContent = finalPrompt(); } }),
      el("span", {}, "Keep original motion, pose, camera and timing"));
    return step(3, "Describe the edit", presets, ta, keep,
      el("small", { class: "muted" }, "Sent to the model:"), preview);
  }

  function render() {
    if (!spec) return;
    const box = $("#edit");
    const more = el("details", { open: (v.video_urls?.length || v.audio_urls?.length) ? true : undefined },
      el("summary", {}, "More references (videos, audio)"),
      renderParam(param("video_urls"), v, render),
      renderParam(param("audio_urls"), v, render));

    box.replaceChildren(
      el("h2", {}, "Edit a video"),
      step(1, "Source video", renderParam(param("video_url"), v, render), sourcePreview()),
      step(2, "References (optional)", renderParam(param("image_urls"), v, render), more),
      promptStep(),
      step(4, "Output",
        renderParam(param("resolution"), v, render),
        el("small", { class: "muted field" }, "Tip: try 480p first (cheaper), then rerun at 1080p with Reuse settings."),
        renderParam(param("generate_audio"), v, render),
        renderParam(param("bitrate_mode"), v, render)),
      el("button", { class: "primary", onclick: submit }, "Edit video"),
      el("p", { id: "edit-error", class: "error" }),
      el("p", { class: "muted small" }, "Charged to your Higgsfield balance per edit. Failed or rejected edits are not charged."));
  }

  async function submit(e) {
    const btn = e.target;
    $("#edit-error").textContent = "";
    const refs = ["image_urls", "video_urls", "audio_urls"].some((k) => v[k]?.length);
    if (!refs && !confirm("No reference images selected: the model will only see your source video " +
                          "and the prompt. Send anyway?")) return;
    btn.disabled = true;
    try {
      await api("/api/jobs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ model: MODEL, params: { ...v, prompt: finalPrompt() } }),
      });
      await loadJobs();
    } catch (err) {
      $("#edit-error").textContent = err.message;
    } finally {
      btn.disabled = false;
    }
  }

  // Load a previous edit's settings into the form.
  function load(job) {
    const { prompt = "", ...params } = structuredClone(job.params);
    v = { ...defaults(spec), ...params };
    opts.keepMotion = prompt.endsWith(KEEP_MOTION);
    opts.prompt = opts.keepMotion ? prompt.slice(0, -KEEP_MOTION.length).trim() : prompt;
    setTab("edit");
    render();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  // Use a finished edit as the source of the next one.
  async function editResult(job) {
    try {
      const { name } = await api(`/api/jobs/${job.id}/to-library`, { method: "POST" });
      v.video_url = name;
      await loadUploads();
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) { alert(err.message); }
  }

  function jobCard(j) {
    const p = j.params;
    const refs = (p.image_urls || []).map((r) => el("img", { src: mediaSrc(r), class: "ref", title: r }));
    return el("div", { class: "job" },
      ...jobHeader(j),
      el("div", { class: "prompt" }, p.prompt),
      el("div", { class: "compare" },
        el("figure", {}, el("figcaption", {}, "Before"),
          el("video", { src: mediaSrc(p.video_url), controls: true, preload: "metadata" })),
        el("figure", {}, el("figcaption", {}, "After"),
          j.video ? el("video", { src: j.video, controls: true, preload: "metadata" })
                  : el("div", { class: "placeholder muted small" }, j.status === "done" ? "File missing" : "…"))),
      refs.length ? el("div", { class: "refs" }, refs) : null,
      el("div", { class: "chips" }, el("span", { class: "chip" }, p.resolution),
        el("span", { class: "chip" }, p.generate_audio ? "audio on" : "audio off")),
      jobActions(j, j.video ? el("button", { onclick: () => editResult(j) }, "Edit this result") : null));
  }

  return { MODEL, init, render, load, jobCard };
})();
