// vidgen UI: the form is generated from /api/models, so new models/settings need no UI changes.

const $ = (s) => document.querySelector(s);
const state = { models: [], uploads: [], model: null, values: {}, jobs: [], tab: "generate" };

function el(tag, attrs = {}, ...children) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (k === "class") n.className = v;
    else if (v !== undefined && v !== null && v !== false) n.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c != null) n.append(c);
  return n;
}

async function api(path, opts = {}) {
  const r = await fetch(path, opts);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.detail || r.statusText);
  return body;
}

// ---- model form -------------------------------------------------------------

function vals() { return (state.values[state.model.key] ??= {}); }

function defaults(model) {
  const v = {};
  for (const p of model.params) v[p.name] = p.kind === "media_list" ? [] : p.default ?? "";
  return v;
}

function selectModel(key) {
  state.model = state.models.find((m) => m.key === key);
  state.values[key] ??= defaults(state.model);
  $("#model").value = key;
  $("#model-desc").textContent = state.model.description;
  renderForm();
}

function renderForm() {
  const form = $("#form");
  form.replaceChildren(...state.model.params.map((p) => renderParam(p, vals(), renderForm)));
}

// Render one catalog param bound to the values object `v`; `rerender` redraws the owning form.
function renderParam(p, v, rerender) {
  const set = (x) => { v[p.name] = x; };
  const label = p.label + (p.required ? " *" : "");
  const help = p.help ? el("small", { class: "muted" }, p.help) : null;
  let input;

  switch (p.kind) {
    case "text":
      input = el("textarea", { oninput: (e) => set(e.target.value) });
      input.value = v[p.name] ?? "";
      break;
    case "int":
      input = el("input", { type: "number", min: p.min, max: p.max, value: v[p.name],
                            oninput: (e) => set(e.target.value) });
      return el("label", { class: "field" }, el("span", {}, `${label} (${p.min}–${p.max})`), input, help);
    case "bool":
      input = el("input", { type: "checkbox", checked: !!v[p.name], onchange: (e) => set(e.target.checked) });
      return el("label", { class: "field" }, el("div", { class: "row" }, input, el("span", {}, label)), help);
    case "choice":
      input = el("select", { onchange: (e) => set(e.target.value) },
        p.choices.map((c) => el("option", { value: c, selected: c === v[p.name] }, c)));
      break;
    case "media":
    case "media_list":
      return renderMedia(p, label, v, rerender);
  }
  return el("label", { class: "field" }, el("span", {}, label), input, help);
}

function renderMedia(p, label, v, rerender) {
  const multi = p.kind === "media_list";
  const selected = () => (multi ? v[p.name] : v[p.name] ? [v[p.name]] : []);
  const files = state.uploads.filter((u) => u.type === p.media);
  const limit = multi && p.max ? ` (max ${p.max})` : "";

  const toggle = (name) => {
    if (multi) {
      const list = v[p.name];
      const i = list.indexOf(name);
      if (i >= 0) list.splice(i, 1);
      else if (!p.max || list.length < p.max) list.push(name);
    } else v[p.name] = v[p.name] === name ? "" : name;
    rerender();
  };

  const grid = el("div", { class: "grid" }, files.map((u) => {
    const pos = selected().indexOf(u.name);
    const t = tile(u, () => toggle(u.name));
    if (pos >= 0) {
      t.classList.add("selected");
      if (multi) t.append(el("span", { class: "badge" }, String(pos + 1)));
    }
    return t;
  }));

  const urls = selected().filter((s) => /^https?:\/\//.test(s));
  const urlInput = el("input", {
    type: "text", placeholder: `or paste ${p.media} URL${multi ? "s (comma separated)" : ""}`,
    value: urls.join(", "),
    onchange: (e) => {
      const typed = e.target.value.split(",").map((s) => s.trim()).filter(Boolean);
      const local = selected().filter((s) => !/^https?:\/\//.test(s));
      if (multi) v[p.name] = [...local, ...typed];
      else v[p.name] = typed[0] || local[0] || "";
    },
  });

  return el("div", { class: "field" },
    el("span", {}, label + limit),
    files.length ? el("div", { class: "picker" }, grid)
                 : el("small", { class: "muted" }, `Upload ${p.media} files in the media library to pick them here.`),
    urlInput,
    p.help ? el("small", { class: "muted" }, p.help) : null);
}

async function generate() {
  const btn = $("#generate");
  $("#form-error").textContent = "";
  btn.disabled = true;
  try {
    await api("/api/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model: state.model.key, params: vals() }),
    });
    await loadJobs();
  } catch (e) {
    $("#form-error").textContent = e.message;
  } finally {
    btn.disabled = false;
  }
}

// ---- media library ------------------------------------------------------------

function tile(u, onclick, onDelete) {
  const src = `/uploads/${encodeURIComponent(u.name)}`;
  const thumb = u.type === "image" ? el("img", { src, loading: "lazy" })
              : u.type === "video" ? el("video", { src: src + "#t=0.5", muted: true, preload: "metadata" })
              : "♪ audio";
  return el("div", { class: "tile", title: u.name, onclick },
    el("div", { class: "thumb" }, thumb),
    el("div", { class: "name" }, u.name),
    onDelete ? el("button", { class: "del", onclick: (e) => { e.stopPropagation(); onDelete(); } }, "×") : null);
}

async function loadUploads() {
  state.uploads = await api("/api/uploads");
  $("#lib-grid").replaceChildren(...state.uploads.map((u) =>
    tile(u, () => window.open(`/uploads/${encodeURIComponent(u.name)}`, "_blank"), async () => {
      if (!confirm(`Delete ${u.name}?`)) return;
      await api(`/api/uploads/${encodeURIComponent(u.name)}`, { method: "DELETE" });
      for (const mv of Object.values(state.values))
        for (const [k, x] of Object.entries(mv))
          if (Array.isArray(x)) mv[k] = x.filter((n) => n !== u.name);
          else if (x === u.name) mv[k] = "";
      await loadUploads();
    })));
  refreshForms();
}

function refreshForms() {
  if (state.model) renderForm();
  Edit.render();
}

async function uploadFiles(fileList) {
  const fd = new FormData();
  for (const f of fileList) fd.append("files", f);
  try {
    await api("/api/uploads", { method: "POST", body: fd });
  } catch (e) { alert(e.message); }
  await loadUploads();
}

// ---- jobs -----------------------------------------------------------------------

function renderJobs() {
  const box = $("#jobs");
  const editing = state.tab === "edit";
  const jobs = state.jobs.filter((j) => (j.model === Edit.MODEL) === editing);
  if (!jobs.length) return box.replaceChildren(el("p", { class: "muted" }, editing ? "No edits yet." : "No jobs yet."));
  box.replaceChildren(...jobs.map((j) => editing ? Edit.jobCard(j) : jobCard(j)));
}

const ACTIVE = ["uploading", "queued", "in_progress", "downloading"];

// Buttons shared by both tabs' job cards.
function jobActions(j, ...extra) {
  return el("div", { class: "row wrap" },
    j.status === "queued" ? el("button", { onclick: () => act(`/api/jobs/${j.id}/cancel`, "POST") }, "Cancel") : null,
    ...extra,
    el("button", { class: "link", onclick: () => reuse(j) }, "Reuse settings"),
    j.video ? el("a", { class: "link small", href: j.video, download: true }, "Download") : null,
    ACTIVE.includes(j.status) ? null :
      el("button", { class: "link", onclick: () => act(`/api/jobs/${j.id}`, "DELETE") }, "Remove"));
}

function jobHeader(j) {
  return [
    el("div", { class: "row" },
      el("span", { class: `status ${j.status}` }, j.status.replace("_", " ")),
      el("span", { class: "muted small" }, `${j.model} · ${j.created.replace("T", " ")}`)),
    el("div", { class: "muted small" }, j.error || j.message),
  ];
}

function jobCard(j) {
  const { prompt, ...rest } = j.params;
  const chips = Object.entries(rest).map(([k, v]) =>
    el("span", { class: "chip" }, `${k}: ${Array.isArray(v) ? v.length + " file(s)" : v}`));
  return el("div", { class: "job" },
    ...jobHeader(j),
    prompt ? el("div", { class: "prompt" }, prompt) : null,
    el("div", { class: "chips" }, chips),
    j.video ? el("video", { src: j.video, controls: true, preload: "metadata" }) : null,
    jobActions(j));
}

async function act(path, method) {
  try { await api(path, { method }); } catch (e) { alert(e.message); }
  await loadJobs();
}

function reuse(job) {
  if (job.model === Edit.MODEL) return Edit.load(job);
  const model = state.models.find((m) => m.key === job.model);
  if (!model) return;
  state.values[job.model] = { ...defaults(model), ...structuredClone(job.params) };
  selectModel(job.model);
  setTab("generate");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

let pollTimer;
async function loadJobs() {
  state.jobs = await api("/api/jobs");
  renderJobs();
  clearTimeout(pollTimer);
  const active = state.jobs.some((j) => ACTIVE.includes(j.status));
  pollTimer = setTimeout(loadJobs, active ? 3000 : 15000);
}

// ---- tabs -------------------------------------------------------------------------

function setTab(tab) {
  state.tab = tab;
  history.replaceState(null, "", tab === "edit" ? "#edit" : "#");
  document.querySelectorAll("[data-tab]").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  $("#create").hidden = tab !== "generate";
  $("#edit").hidden = tab !== "edit";
  $("#jobs-title").textContent = tab === "edit" ? "Edits" : "Jobs";
  renderJobs();
}

// ---- boot -------------------------------------------------------------------------

async function init() {
  state.models = await api("/api/models");
  $("#model").replaceChildren(...state.models.filter((m) => m.key !== Edit.MODEL)
    .map((m) => el("option", { value: m.key }, m.label)));
  document.querySelectorAll("[data-tab]").forEach((b) => b.addEventListener("click", () => setTab(b.dataset.tab)));
  $("#model").addEventListener("change", (e) => selectModel(e.target.value));
  $("#generate").addEventListener("click", generate);
  $("#form").addEventListener("submit", (e) => e.preventDefault());

  const drop = $("#drop");
  $("#file").addEventListener("change", (e) => { uploadFiles(e.target.files); e.target.value = ""; });
  drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); uploadFiles(e.dataTransfer.files); });

  const s = await api("/api/settings");
  $("#outdir").textContent = `Videos saved to ${s.output_dir}`;

  selectModel($("#model").value);
  Edit.init();
  setTab(location.hash === "#edit" ? "edit" : "generate");
  await Promise.all([loadUploads(), loadJobs()]);
}

// edit.js loads after this file; both are ready by DOMContentLoaded.
document.addEventListener("DOMContentLoaded", init);
