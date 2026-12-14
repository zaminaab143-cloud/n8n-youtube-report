/* YouTube Studio Core — lightweight UI controller (vanilla JS, no build step). */
(function () {
  "use strict";

  const API = "";
  function api(path, opts) {
    opts = opts || {};
    return fetch(API + path, Object.assign({ headers: { "Content-Type": "application/json" } }, opts))
      .then((r) => {
        if (!r.ok) return r.json().then((e) => { throw new Error(e.error || r.statusText); });
        return r.json();
      });
  }
  function apiForm(path, formData) {
    return fetch(API + path, { method: "POST", body: formData }).then((r) => {
      if (!r.ok) return r.json().then((e) => { throw new Error(e.error || r.statusText); });
      return r.json();
    });
  }
  function $(s) { return document.querySelector(s); }
  function $all(s) { return Array.from(document.querySelectorAll(s)); }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
  function fmtDur(s) { s = Number(s) || 0; const m = Math.floor(s / 60); const r = (s % 60).toFixed(0); return m + ":" + (r.length < 2 ? "0" : "") + r; }
  function fmtSize(b) { b = Number(b) || 0; if (b > 1e9) return (b / 1e9).toFixed(1) + " GB"; if (b > 1e6) return (b / 1e6).toFixed(1) + " MB"; return (b / 1e3).toFixed(0) + " KB"; }
  function toast(msg) { const t = $("#toast"); t.textContent = msg; t.classList.remove("hidden"); setTimeout(() => t.classList.add("hidden"), 2600); }
  function badge(status) { return `<span class="badge ${status}">${esc(status)}</span>`; }

  // ---- navigation ----
  $all("#nav button").forEach((b) => b.addEventListener("click", () => {
    $all("#nav button").forEach((x) => x.classList.remove("active"));
    b.classList.add("active");
    $all(".view").forEach((v) => v.classList.add("hidden"));
    $("#view-" + b.dataset.view).classList.remove("hidden");
    loadView(b.dataset.view);
  }));

  function loadView(name) {
    if (name === "dashboard") return loadDashboard();
    if (name === "library") return loadLibrary();
    if (name === "editor") return loadEditor();
    if (name === "queue") return loadQueue();
    if (name === "exports") return loadExports();
    if (name === "settings") return loadSettings();
  }

  // ---- dashboard ----
  function loadDashboard() {
    Promise.all([api("/api/videos"), api("/api/queue/stats")]).then(([videos, stats]) => {
      const cards = [
        { num: videos.length, lbl: "Videos" },
        { num: stats.total || 0, lbl: "Jobs" },
        { num: (stats.by_status && stats.by_status.done) || 0, lbl: "Done" },
        { num: (stats.by_status && stats.by_status.failed) || 0, lbl: "Failed" },
        { num: stats.exports || 0, lbl: "Exports" },
      ];
      $("#dash-cards").innerHTML = cards.map((c) =>
        `<div class="card"><div class="num">${esc(c.num)}</div><div class="lbl">${esc(c.lbl)}</div></div>`).join("");
    }).catch((e) => toast(e.message));
  }

  // ---- library ----
  function loadLibrary() {
    api("/api/videos").then((videos) => {
      const tb = $("#video-table tbody");
      tb.innerHTML = videos.map((v) => `<tr>
        <td><input type="checkbox" data-select-video="${v.id}" aria-label="Select ${esc(v.title)}"></td>
        <td>${v.id}</td><td>${esc(v.title)}</td>
        <td>${fmtDur(v.duration)}</td><td>${fmtSize(v.size_bytes)}</td>
        <td><button data-detect="${v.id}">Detect</button></td></tr>`).join("") ||
        `<tr><td colspan="6" class="muted">No videos yet — import one above.</td></tr>`;
      $all("#video-table [data-detect]").forEach((b) => b.addEventListener("click", () => {
        api("/api/videos/" + b.dataset.detect + "/detect", { method: "POST" }).then((segs) => {
          toast("Detected " + segs.length + " segments");
          loadEditor(); switchView("editor");
        }).catch((e) => toast(e.message));
      }));
    }).catch((e) => toast(e.message));
  }

  $("#btn-import-path").addEventListener("click", () => {
    const path = $("#import-path").value.trim();
    if (!path) return toast("Enter a path");
    api("/api/videos/import", { method: "POST", body: JSON.stringify({ path }) })
      .then(() => { toast("Imported"); loadLibrary(); }).catch((e) => toast(e.message));
  });
  $("#btn-import-file").addEventListener("click", () => {
    const f = $("#import-file").files[0];
    if (!f) return toast("Choose a file");
    const fd = new FormData(); fd.append("file", f);
    apiForm("/api/upload", fd).then(() => { toast("Uploaded"); loadLibrary(); }).catch((e) => toast(e.message));
  });
  $("#btn-batch-selected").addEventListener("click", () => {
    const video_ids = $all("[data-select-video]:checked").map((x) => Number(x.dataset.selectVideo));
    if (!video_ids.length) return toast("Select one or more library videos first");
    api("/api/batch/multiple", { method: "POST", body: JSON.stringify({ video_ids }) })
      .then((r) => { const total = Object.values(r.jobs_by_video).reduce((n, ids) => n + ids.length, 0); toast(`Queued ${total} Shorts from ${video_ids.length} videos`); })
      .catch((e) => toast(e.message));
  });

  // ---- editor ----
  function switchView(v) { $(`#nav [data-view="${v}"]`).click(); }

  function loadEditor() {
    api("/api/videos").then((videos) => {
      const sel = $("#editor-video");
      sel.innerHTML = videos.map((v) => `<option value="${v.id}">${esc(v.title)}</option>`).join("") ||
        `<option value="">— no videos —</option>`;
      if (videos.length) loadSegments(videos[0].id);
    }).catch((e) => toast(e.message));
  }
  $("#editor-video").addEventListener("change", (e) => loadSegments(e.target.value));
  $("#btn-detect").addEventListener("click", () => {
    const id = $("#editor-video").value;
    if (!id) return toast("Import a video first");
    api("/api/videos/" + id + "/detect", { method: "POST" }).then((segs) => {
      toast("Detected " + segs.length); loadSegments(id);
    }).catch((e) => toast(e.message));
  });

  function loadSegments(vid) {
    api("/api/videos/" + vid + "/segments").then((segs) => {
      const tb = $("#segment-table tbody");
      tb.innerHTML = segs.map((s) => `<tr>
        <td>${esc(s.label || "")}</td>
        <td><input data-sid="${s.id}" class="s-start" type="number" step="0.1" value="${s.start}"></td>
        <td><input data-sid="${s.id}" class="s-end" type="number" step="0.1" value="${s.end}"></td>
        <td>${fmtDur(s.duration)}</td>
        <td><button data-enq="${s.id}">Enqueue</button></td></tr>`).join("") ||
        `<tr><td colspan="5" class="muted">No segments. Use Auto-detect.</td></tr>`;
      $all("#segment-table [data-enq]").forEach((b) => b.addEventListener("click", () => {
        const sid = b.dataset.enq;
        const start = $(`#segment-table .s-start[data-sid="${sid}"]`).value;
        const end = $(`#segment-table .s-end[data-sid="${sid}"]`).value;
        enqueue({ segment_id: Number(sid), start: Number(start), end: Number(end),
          config: { layout: "blur", caption_style: "minimal" } });
      }));
    }).catch((e) => toast(e.message));
  }

  function enqueue(payload) {
    api("/api/jobs/short", { method: "POST", body: JSON.stringify(payload) })
      .then((j) => { $("#editor-msg").textContent = "Job #" + j.id + " queued"; toast("Queued job #" + j.id); loadQueue(); })
      .catch((e) => toast(e.message));
  }

  $("#btn-enqueue-manual").addEventListener("click", () => {
    const vid = $("#editor-video").value;
    const path = $("#import-path").value.trim();
    if (!vid && !path) return toast("Pick a video or provide a path");
    const payload = {
      start: Number($("#man-start").value), end: Number($("#man-end").value),
      config: { layout: $("#man-layout").value, caption_style: "minimal", music_path: $("#man-music").value.trim() || null, music_license_confirmed: $("#man-music-rights").checked },
    };
    if (vid) payload.video_id = Number(vid); else payload.source_path = path;
    enqueue(payload);
  });

  // ---- captions ----
  $("#btn-cap-generate").addEventListener("click", () => {
    const path = $("#cap-path").value.trim();
    if (!path) return toast("Enter a Short path");
    api("/api/transcribe", { method: "POST", body: JSON.stringify({ path }) }).then((tr) => {
      return api("/api/captions", { method: "POST", body: JSON.stringify({ transcript: tr, style: $("#cap-style").value }) })
        .then((c) => { $("#cap-srt").value = c.srt; toast("Captions built"); });
    }).catch((e) => toast(e.message));
  });
  $("#btn-cap-download").addEventListener("click", () => {
    const blob = new Blob([$("#cap-srt").value], { type: "text/plain" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "captions.srt"; a.click();
  });

  // ---- metadata ----
  $("#btn-meta-generate").addEventListener("click", () => {
    const text = $("#meta-text").value;
    api("/api/metadata", { method: "POST", body: JSON.stringify({ text }) }).then((m) => {
      $("#meta-result").innerHTML = `
        <div class="field"><label>Titles</label><ul class="title-list">${m.titles.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></div>
        <div class="field"><label>Description</label><textarea>${esc(m.description)}</textarea></div>
        <div class="field"><label>Tags</label><div>${m.tags.map((t) => `<span class="hashtag">${esc(t)}</span>`).join("")}</div></div>
        <div class="field"><label>Hashtags</label><div>${m.hashtags.map((t) => `<span class="hashtag">${esc(t)}</span>`).join("")}</div></div>
        <div class="field"><label>Pinned comment</label><textarea>${esc(m.pinned_comment)}</textarea></div>
        <div class="field"><label>Thumbnail concepts</label><ul>${m.thumbnail_concepts.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></div>
        <p class="muted">${esc(m.notes)}</p>`;
    }).catch((e) => toast(e.message));
  });

  // ---- queue ----
  function loadQueue() {
    api("/api/queue/stats").then((s) => { $("#queue-stats").textContent = JSON.stringify(s.by_status || {}); });
    api("/api/jobs").then((jobs) => {
      const tb = $("#job-table tbody");
      tb.innerHTML = jobs.map((j) => `<tr>
        <td>${j.id}</td><td>${esc(j.name)}</td><td>${badge(j.status)}</td>
        <td>${(j.progress * 100).toFixed(0)}%</td><td class="muted">${esc(j.message)}</td>
        <td>${j.status === "queued" ? `<button data-run="${j.id}">Run</button>` : ""}</td></tr>`).join("") ||
        `<tr><td colspan="6" class="muted">Queue is empty.</td></tr>`;
      $all("#job-table [data-run]").forEach((b) => b.addEventListener("click", () => {
        api("/api/jobs/" + b.dataset.run + "/run", { method: "POST" }).then((r) => {
          toast("Job done: " + (r.final || "")); loadQueue(); loadExports();
        }).catch((e) => toast(e.message));
      }));
    }).catch((e) => toast(e.message));
  }
  $("#btn-run-all").addEventListener("click", () => {
    api("/api/jobs").then((jobs) => {
      const queued = jobs.filter((j) => j.status === "queued");
      let i = 0;
      (function next() {
        if (i >= queued.length) { toast("All processed"); loadQueue(); loadExports(); return; }
        const j = queued[i++];
        api("/api/jobs/" + j.id + "/run", { method: "POST" }).then(next).catch((e) => { toast(e.message); next(); });
      })();
    });
  });

  // ---- exports ----
  let currentExportId = null;
  let currentMetadataId = null;
  let currentDraftApproved = false;
  function loadExports() {
    api("/api/exports").then((ex) => {
      const tb = $("#export-table tbody");
      tb.innerHTML = ex.map((e) => `<tr>
        <td>${e.id}</td><td>${esc(e.path)}</td><td>${esc(e.caption_style || "")}</td>
        <td>${e.has_music ? "yes" : "no"}</td>
        <td><a class="link" href="/api/file?path=${encodeURIComponent(e.path)}" target="_blank">download</a></td>
        <td><button data-review="${e.id}">Review metadata</button></td></tr>`).join("") ||
        `<tr><td colspan="6" class="muted">No exports yet.</td></tr>`;
      $all("#export-table [data-review]").forEach((b) => b.addEventListener("click", () => openMetadataReview(Number(b.dataset.review))));
    }).catch((e) => toast(e.message));
  }
  function openMetadataReview(exportId) {
    currentExportId = exportId; currentMetadataId = null; currentDraftApproved = false;
    api("/api/exports/" + exportId + "/metadata").catch(() =>
      api("/api/exports/" + exportId + "/metadata", { method: "POST", body: JSON.stringify({}) })
    ).then((m) => {
      currentMetadataId = m.id; currentDraftApproved = !!m.approved;
      const d = m.draft || {};
      $("#review-title").value = (d.titles || [""])[0];
      $("#review-description").value = d.description || "";
      $("#review-tags").value = (d.tags || []).join(", ");
      $("#review-comment").value = d.pinned_comment || "";
      $("#review-audience").value = typeof d.made_for_kids === "boolean" ? String(d.made_for_kids) : "";
      $("#review-state").textContent = currentDraftApproved ? "Approved draft. Upload action remains manual and uploads private first." : "Draft only — review every field, save, then explicitly approve.";
      $("#export-meta-editor").classList.remove("hidden");
    }).catch((e) => toast(e.message));
  }
  function reviewedDraft() {
    return { titles: [$("#review-title").value.trim()], description: $("#review-description").value,
      tags: $("#review-tags").value.split(",").map((x) => x.trim()).filter(Boolean),
      pinned_comment: $("#review-comment").value,
      made_for_kids: $("#review-audience").value === "" ? null : $("#review-audience").value === "true" };
  }
  $("#review-save").addEventListener("click", () => {
    if (!currentMetadataId) return toast("Open an export metadata draft first");
    api("/api/metadata/drafts/" + currentMetadataId, { method: "PUT", body: JSON.stringify({ draft: reviewedDraft() }) })
      .then((m) => { currentDraftApproved = false; $("#review-state").textContent = "Saved. Editing reset approval; approve again after review."; toast("Draft saved"); })
      .catch((e) => toast(e.message));
  });
  $("#review-reject").addEventListener("click", () => {
    if (!currentMetadataId) return toast("Open a metadata draft first");
    api("/api/metadata/drafts/" + currentMetadataId + "/reject", { method: "POST", body: "{}" })
      .then(() => { currentDraftApproved = false; $("#review-state").textContent = "Rejected / revision required. Edit and save, then explicitly approve again."; toast("Draft rejected; upload is blocked"); })
      .catch((e) => toast(e.message));
  });
  $("#review-approve").addEventListener("click", () => {
    if (!currentMetadataId) return toast("Save a draft first");
    if (!$("#review-title").value.trim() || $("#review-title").value.trim().length > 100) return toast("Enter a title from 1 to 100 characters");
    if (!$("#review-audience").value) return toast("Choose the required made-for-kids audience designation");
    api("/api/metadata/drafts/" + currentMetadataId, { method: "PUT", body: JSON.stringify({ draft: reviewedDraft() }) })
      .then(() => api("/api/metadata/drafts/" + currentMetadataId + "/approve", { method: "POST", body: "{}" }))
      .then(() => { currentDraftApproved = true; $("#review-state").textContent = "Approved by your explicit click. Upload will begin private; schedule requires the optional publish time."; toast("Metadata approved"); })
      .catch((e) => toast(e.message));
  });
  $("#review-upload").addEventListener("click", () => {
    if (!currentDraftApproved) return toast("Explicitly approve metadata before upload");
    const publishAt = $("#review-publish-at").value.trim();
    const payload = { metadata_id: currentMetadataId };
    if (publishAt) payload.publish_at = publishAt;
    api("/api/youtube/upload", { method: "POST", body: JSON.stringify(payload) })
      .then((r) => { $("#review-youtube-id").value = r.video_id || ""; $("#review-state").textContent = (r.scheduled ? "Scheduled" : "Uploaded privately") + ": " + r.url; toast("YouTube API request completed"); })
      .catch((e) => toast(e.message));
  });
  $("#review-upload-captions").addEventListener("click", () => {
    const videoId = $("#review-youtube-id").value.trim();
    if (!currentDraftApproved || !currentMetadataId) return toast("Approve the export metadata first");
    if (!videoId) return toast("Enter the YouTube video ID");
    api("/api/youtube/captions", { method: "POST", body: JSON.stringify({ metadata_id: currentMetadataId, video_id: videoId, language: "en" }) })
      .then((r) => { $("#review-state").textContent = "Caption track uploaded: " + (r.caption_id || ""); toast("Caption upload complete"); })
      .catch((e) => toast(e.message));
  });

  // ---- settings / integrations ----
  let oauthPollTimer = null;
  function loadSettings() {
    Promise.all([api("/api/meta"), api("/api/integrations"), api("/api/account")]).then(([m, integrations, account]) => {
      const selected = integrations.transcriber || "mock";
      const warning = $("#runtime-warning");
      if (selected === "mock") {
        warning.textContent = "DEMO TRANSCRIPTION IS ACTIVE: generated captions are synthetic, not speech recognition. Install the Whisper extra, choose Whisper under Settings, and proofread captions before any real upload.";
        warning.classList.remove("hidden");
      } else {
        warning.classList.add("hidden");
      }
      const selectedModel = integrations.whisper_model || "base";
      const selectedLanguage = integrations.transcription_language || "en";
      const modelOptions = ["tiny", "base", "small", "medium", "large"]
        .map((name) => `<option value="${name}" ${selectedModel === name ? "selected" : ""}>${name}</option>`).join("");
      const languageLabels = { auto: "Auto detect", en: "English", hi: "Hindi", ur: "Urdu", pa: "Punjabi", bn: "Bengali", ta: "Tamil", te: "Telugu", mr: "Marathi", gu: "Gujarati", es: "Spanish", fr: "French", ar: "Arabic", zh: "Chinese", ja: "Japanese", ko: "Korean", pt: "Portuguese", ru: "Russian", de: "German", it: "Italian" };
      const languageOptions = Object.entries(languageLabels).map(([code, label]) => `<option value="${code}" ${selectedLanguage === code ? "selected" : ""}>${label}</option>`).join("");
      $("#settings-content").innerHTML = `<div class="kv">
        <label>Version</label><span>${esc(m.version)}</span>
        <label>Output</label><span>${m.output.width}x${m.output.height} @ ${m.output.fps}fps</span>
        <label>Layouts</label><span>${m.layouts.join(", ")}</span>
      </div>
      <section class="panel"><h3>Local transcription</h3>
        <p class="muted">Whisper runs on this server/computer. It is not a cloud account and does not send audio to a provider.</p>
        <label for="transcriber-choice">Transcription engine</label>
        <select id="transcriber-choice"><option value="mock" ${selected === "mock" ? "selected" : ""}>Demo only (synthetic captions)</option><option value="whisper" ${selected === "whisper" ? "selected" : ""} ${integrations.whisper_installed ? "" : "disabled"}>Whisper (local speech recognition)</option></select>
        <label for="whisper-model">Whisper model</label><select id="whisper-model">${modelOptions}</select>
        <label for="transcription-language">Audio language</label><select id="transcription-language">${languageOptions}</select>
        <button id="save-transcription">Save transcription settings</button>
        <p class="muted">${integrations.whisper_installed ? "Whisper package is installed; the selected model downloads on first use." : "To enable Whisper, install the optional extra in this app's Python environment: pip install -e '.[whisper]' then restart the app."}</p>
      </section>
      <details class="panel"><summary>Other optional integrations</summary><p class="muted">Gemini/Groq require your own API credentials in the local environment file. Google Drive, Telegram, n8n and GitHub Actions are separate optional automation components and need their own setup. None are required for local editing or private YouTube uploads; they are not pre-connected.</p></details>`;
      $("#save-transcription").addEventListener("click", () => {
        api("/api/integrations/transcriber", { method: "POST", body: JSON.stringify({
          transcriber: $("#transcriber-choice").value, whisper_model: $("#whisper-model").value,
          transcription_language: $("#transcription-language").value
        }) }).then((r) => { toast(r.message); loadSettings(); }).catch((e) => toast(e.message));
      });

      const box = $("#youtube-account-status");
      if (integrations.youtube_connected) {
        box.innerHTML = `${account.email ? `OAuth connected for ${esc(account.email)}. ` : "OAuth connected. "}<button id="verify-youtube-channel">Verify authorized channel</button><div id="youtube-channel-details" class="muted"></div><button id="youtube-disconnect">Remove saved authorization</button>`;
        $("#verify-youtube-channel").addEventListener("click", () => api("/api/youtube/channel")
          .then((channel) => { $("#youtube-channel-details").textContent = `${channel.title || "Untitled channel"} · ${channel.custom_url || channel.channel_id}`; })
          .catch((e) => toast(e.message)));
        $("#youtube-disconnect").addEventListener("click", () => api("/api/youtube/disconnect", { method: "POST", body: "{}" })
          .then(() => { toast("Saved local authorization removed"); loadSettings(); }).catch((e) => toast(e.message)));
      } else if (integrations.account_mode) {
        box.innerHTML = `No channel connected for ${esc(account.email || "this account")}. <a class="link" href="/api/youtube/connect">Connect your YouTube channel</a>`;
      } else if (integrations.local_oauth_setup_allowed) {
        const flow = integrations.oauth_flow || {};
        const status = flow.running ? "Waiting for Google authorization in the browser on this computer…" : flow.error ? esc(flow.error) : integrations.oauth_client_configured ? "OAuth Desktop client is stored locally." : "Import your OAuth Desktop client JSON to begin (get it from Google Cloud Console).";
        box.innerHTML = `<p>${status}</p>
          <input type="file" id="youtube-client-file" accept="application/json,.json"><button id="youtube-client-import">Import / replace OAuth client JSON</button>
          <button id="youtube-local-connect" ${!integrations.oauth_client_configured || flow.running ? "disabled" : ""}>${flow.running ? "Connecting…" : "Connect YouTube in browser"}</button>
          <p class="muted">This loopback authorization opens a browser on the computer running the app. Never upload this file to a hosted/public app.</p>`;
        const importButton = $("#youtube-client-import");
        if (importButton) importButton.addEventListener("click", () => {
          const file = $("#youtube-client-file").files[0];
          if (!file) return toast("Choose the Google OAuth Desktop client JSON file first");
          const form = new FormData(); form.append("file", file);
          apiForm("/api/youtube/client-config", form).then((r) => { toast(r.message); loadSettings(); }).catch((e) => toast(e.message));
        });
        const connectButton = $("#youtube-local-connect");
        if (connectButton) connectButton.addEventListener("click", () => {
          api("/api/youtube/local-connect", { method: "POST", body: "{}" }).then((r) => {
            toast(r.message);
            loadSettings();
            if (oauthPollTimer) clearInterval(oauthPollTimer);
            oauthPollTimer = setInterval(() => api("/api/integrations").then((state) => {
              if (!state.oauth_flow.running) {
                clearInterval(oauthPollTimer); oauthPollTimer = null;
                loadSettings();
                if (state.oauth_flow.complete) toast("YouTube channel connected");
                else if (state.oauth_flow.error) toast(state.oauth_flow.error);
              }
            }).catch(() => {}), 1500);
          }).catch((e) => toast(e.message));
        });
        if (flow.running && !oauthPollTimer) {
          oauthPollTimer = setInterval(() => api("/api/integrations").then((state) => {
            if (!state.oauth_flow.running) {
              clearInterval(oauthPollTimer); oauthPollTimer = null;
              loadSettings();
              if (state.oauth_flow.complete) toast("YouTube channel connected");
              else if (state.oauth_flow.error) toast(state.oauth_flow.error);
            }
          }).catch(() => {}), 1500);
        }
      } else {
        box.textContent = "YouTube connection is managed by the host configuration.";
      }
    }).catch((e) => toast(e.message));
  }

  // ---- init ----
  api("/api/meta").then((m) => {
    const warning = $("#runtime-warning");
    if (m.transcriber === "mock") {
      warning.textContent = "DEMO TRANSCRIPTION IS ACTIVE: generated captions are synthetic, not speech recognition. Install the Whisper extra, choose Whisper under Settings, and proofread captions before any real upload.";
      warning.classList.remove("hidden");
    }
    if (m.account_mode) {
      $("#import-path").classList.add("hidden");
      $("#btn-import-path").classList.add("hidden");
      $("#import-file").setAttribute("aria-label", "Upload video from this device");
    }
  }).catch(() => {});
  api("/api/health").then(() => { $("#status").textContent = "online"; loadDashboard(); })
    .catch(() => { $("#status").textContent = "offline"; });
})();
