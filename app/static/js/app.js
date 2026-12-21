const app = document.getElementById("app");
const toastEl = document.getElementById("toast");
const dialog = document.getElementById("cheer-dialog");
const cheerForm = document.getElementById("cheer-form");

const NAV = [
  ["#/", "Home"],
  ["#/meets", "Meets"],
  ["#/scores", "Scores"],
  ["#/gym", "Gym"],
];

const state = {
  gymnastId: Number(localStorage.getItem("gymnastId") || 0),
  visitor: JSON.parse(localStorage.getItem("visitor") || "null"),
};

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function toast(message) {
  toastEl.hidden = false;
  toastEl.textContent = message;
  clearTimeout(toastEl._timer);
  toastEl._timer = setTimeout(() => {
    toastEl.hidden = true;
  }, 2400);
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  const text = await response.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
  }
  if (!response.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : "";
    if (/cloudfront/i.test(detail)) {
      throw new Error("CloudFront blocked that photo before it reached Meet Day.");
    }
    throw new Error(detail.slice(0, 240) || "Something went wrong.");
  }
  return data;
}

function visitorQuery() {
  return state.visitor?.name ? `&visitor_name=${encodeURIComponent(state.visitor.name)}` : "";
}

function scoreText(value) {
  return value == null || value === "" ? "—" : Number(value).toFixed(3);
}

function placeText(value) {
  return value ? `${value}` : "";
}

function navHtml(target) {
  return NAV.map(([href, label]) => {
    const active = href === "#/" ? target === "#/" || target === "" : target.startsWith(href);
    return `<a href="${href}" class="${active ? "active" : ""}" data-nav>${label}</a>`;
  }).join("");
}

function paintNav() {
  const hash = location.hash || "#/";
  document.getElementById("top-nav").innerHTML = navHtml(hash);
  document.getElementById("tabbar").innerHTML = navHtml(hash);
}

function initials(name) {
  const parts = String(name || "").trim().split(/\s+/).filter(Boolean);
  return (parts.slice(0, 2).map((part) => part[0]).join("") || "?").toUpperCase();
}

function profilePhoto(gymnast, { editable = false, small = false } = {}) {
  const url = gymnast?.photo_url || "";
  const mark = url
    ? `<img alt="${escapeHtml(gymnast?.name || "Gymnast")} profile" src="${escapeHtml(url)}" />`
    : `<span>${initials(gymnast?.name)}</span>`;
  const classes = `profile-photo${small ? " small" : ""}${editable ? "" : " static"}`;
  if (!editable) return `<span class="${classes}">${mark}</span>`;
  return `<label class="${classes}" title="${url ? "Change profile picture" : "Add profile picture"}">${mark}<input id="profile-file" type="file" accept="image/*,.heic,.heif" /></label>`;
}

function paintGymnast(gymnast) {
  const slot = document.getElementById("brand-photo");
  const label = document.getElementById("brand-gymnast");
  if (slot) slot.outerHTML = profilePhoto(gymnast, { small: true }).replace('class="profile-photo small static"', 'id="brand-photo" class="profile-photo small static"');
  if (label) label.textContent = gymnast?.name ? `${gymnast.name} · CGA` : "Ella Corbin · CGA";
}

function loadPhoto(url) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error("That photo could not be opened. Open it in Photos so it finishes downloading, then try again."));
    img.src = url;
  });
}

function canvasBlob(canvas, quality) {
  return new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", quality));
}

async function smallJpeg(img) {
  const width = img.naturalWidth || img.width;
  const height = img.naturalHeight || img.height;
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("2d");
  let side = 256;
  let blob = null;
  while (side >= 96) {
    const scale = Math.min(1, side / Math.max(width, height, 1));
    canvas.width = Math.max(1, Math.round(width * scale));
    canvas.height = Math.max(1, Math.round(height * scale));
    context.drawImage(img, 0, 0, canvas.width, canvas.height);
    let quality = 0.72;
    while (quality >= 0.34) {
      blob = await canvasBlob(canvas, quality);
      if (blob && blob.size <= 6000) return blob;
      quality -= 0.08;
    }
    side = Math.round(side * 0.75);
  }
  if (!blob) throw new Error("That photo could not be prepared.");
  return blob;
}

async function prepareProfilePhoto(file) {
  const url = URL.createObjectURL(file);
  try {
    const img = await loadPhoto(url);
    const blob = await smallJpeg(img);
    return new File([blob], "profile.jpg", { type: "image/jpeg" });
  } finally {
    URL.revokeObjectURL(url);
  }
}

function bindProfilePhoto(gymnast) {
  const input = document.getElementById("profile-file");
  if (!input || !gymnast?.id) return;
  input.addEventListener("change", async () => {
    const file = input.files?.[0];
    input.value = "";
    if (!file) return;
    toast("Saving profile picture…");
    try {
      const photo = await prepareProfilePhoto(file);
      const body = new FormData();
      body.append("photo", photo, "profile.jpg");
      await api(`/api/gymnasts/${gymnast.id}/photo`, { method: "POST", body });
      toast("Profile picture saved");
      render();
    } catch (error) {
      const message = /load failed|failed to fetch|networkerror/i.test(error.message || "")
        ? "The iPhone could not send that photo. Open it in Photos so it finishes downloading, then try again."
        : error.message;
      toast(message);
    }
  });
}

function gymnastPicker(gymnasts, selected, allowAdd = false) {
  if (!gymnasts?.length) return "";
  return `<label>Gymnast
    <select id="gymnast-picker">
      ${gymnasts.map((g) => `<option value="${g.id}" ${g.id === selected ? "selected" : ""}>${escapeHtml(g.name)}</option>`).join("")}
      ${allowAdd ? `<option value="add">Add a Gymnast</option>` : ""}
    </select>
  </label>`;
}

function bindPicker() {
  const picker = document.getElementById("gymnast-picker");
  if (!picker) return;
  picker.addEventListener("change", () => {
    if (picker.value === "add") {
      picker.value = String(state.gymnastId || picker.options[0]?.value || "");
      openGymnastDialog();
      return;
    }
    state.gymnastId = Number(picker.value);
    localStorage.setItem("gymnastId", String(state.gymnastId));
    render();
  });
}

function openGymnastDialog() {
  const sheet = document.getElementById("gymnast-dialog");
  const form = document.getElementById("gymnast-form");
  form.reset();
  const status = document.getElementById("gymnast-status");
  if (status) status.hidden = true;
  const save = form.querySelector('button[value="save"]');
  if (save) save.disabled = false;
  sheet.showModal();
}

function meetPlace(meet) {
  return [meet.venue, meet.place].filter(Boolean).join(" · ");
}

function meetBadge(meet) {
  if (meet.season !== "2026-27") return `<span class="badge past">Last season</span>`;
  if (meet.optional) return `<span class="badge optional">Optional</span>`;
  return `<span class="badge">${escapeHtml(meet.kind)}</span>`;
}

function eventPreview(event) {
  const item = (event.media || []).find((row) => row.kind === "photo") || (event.media || [])[0];
  if (!item) return "";
  return `<img class="event-preview" alt="${escapeHtml(event.label)} preview" src="${escapeHtml(item.thumb_url)}" onerror="this.remove()" />`;
}

function meetOpenBadges(meet) {
  return `<div class="card-badges">${meetBadge(meet)}<span class="badge open">Click for events · videos & pictures</span></div>`;
}

function scorePills(score) {
  if (!score) return `<p class="muted">Scores will land here after a screenshot upload.</p>`;
  return `<div class="score-pills">
    <span class="chip">VT ${scoreText(score.vault)}</span>
    <span class="chip">UB ${scoreText(score.bars)}</span>
    <span class="chip">BB ${scoreText(score.beam)}</span>
    <span class="chip">FX ${scoreText(score.floor)}</span>
    <span class="chip">AA ${scoreText(score.all_around)}</span>
  </div>`;
}

async function renderHome() {
  const data = await api(`/api/home${state.gymnastId ? `?gymnast_id=${state.gymnastId}` : ""}`);
  if (data.gymnast && !state.gymnastId) state.gymnastId = data.gymnast.id;
  paintGymnast(data.gymnast);
  const next = data.next_meet;
  app.innerHTML = `
    <section class="hero">
      <div class="kicker">Carolina Gymnastics Academy · Wilmington</div>
      <div class="name-row">
        ${profilePhoto(data.gymnast, { editable: true })}
        <div>
          <h1>${escapeHtml(data.gymnast?.name || "Meet Day")}</h1>
          <p class="level-line">${escapeHtml([data.gymnast?.level, data.gymnast?.division].filter(Boolean).join(" · "))}</p>
        </div>
      </div>
      <p>${escapeHtml(data.gymnast?.bio || "Track meets, scores, videos, and cheers.")}</p>
      <div class="hero-actions">
        <a class="btn primary" href="#/meets">Season meets</a>
        <a class="btn gold" href="#/scores">Score book</a>
        <a class="btn ghost" href="${escapeHtml(data.gym.website)}" target="_blank" rel="noopener">CGA website</a>
      </div>
    </section>
    <section class="section">
      ${gymnastPicker(data.gymnasts, data.gymnast?.id, true)}
    </section>
    ${next ? `<section class="section">
      <div class="section-head"><h2>Next up</h2>${meetBadge(next)}</div>
      <a class="meet-card" href="#/meets/${next.id}">
        <strong>${escapeHtml(next.name)}</strong>
        <span>${escapeHtml(next.dates_label)} · ${escapeHtml(next.venue)}</span>
        <span class="muted">${escapeHtml(next.place)}</span>
      </a>
    </section>` : ""}
    <section class="section">
      <div class="section-head"><h2>Season board</h2><a href="#/meets">All meets</a></div>
      <div class="meet-list">
        ${data.meets.filter((m) => m.season === "2026-27").map((meet) => `
          <a class="meet-card" href="#/meets/${meet.id}">
            ${meetOpenBadges(meet)}
            <strong>${escapeHtml(meet.short_name)}</strong>
            <span>${escapeHtml(meet.dates_label)}</span>
            ${meetPlace(meet) ? `<span class="muted">${escapeHtml(meetPlace(meet))}</span>` : ""}
          </a>`).join("")}
      </div>
    </section>
    <section class="section">
      <div class="section-head"><h2>Latest cheers</h2></div>
      <div class="card">
        ${data.cheers.length ? data.cheers.map((cheer) => `
          <div class="comment"><b>${escapeHtml(cheer.visitor_name)}</b><span class="role">${escapeHtml(cheer.role)}</span>
          <div>${escapeHtml(cheer.body)}</div>
          <div class="muted">${escapeHtml(cheer.meet_name)}</div></div>`).join("") : `<p class="muted">No cheers yet. Open a vault, bars, beam, or floor clip and leave the first one.</p>`}
      </div>
    </section>`;
  bindPicker();
  bindProfilePhoto(data.gymnast);
}

async function renderMeets() {
  const gymnastId = state.gymnastId;
  const [gymnasts, meets] = await Promise.all([
    api("/api/gymnasts"),
    api(`/api/meets${gymnastId ? `?gymnast_id=${gymnastId}` : ""}`),
  ]);
  paintGymnast(gymnasts.find((gymnast) => gymnast.id === (gymnastId || gymnasts[0]?.id)));
  app.innerHTML = `
    <section class="section-head"><div><h1>Meets</h1><p class="muted">Tap a meet to open Vault, Bars, Beam, Floor, Award Ceremony, and pictures with friends, family, and coaches.</p></div></section>
    ${gymnastPicker(gymnasts, gymnastId || gymnasts[0]?.id)}
    <div class="meet-list" style="margin-top:14px">
      ${meets.map((meet) => `
        <a class="meet-card" href="#/meets/${meet.id}">
          ${meetOpenBadges(meet)}
          <strong>${escapeHtml(meet.name)}</strong>
          <span>${escapeHtml(meet.dates_label)}</span>
          ${meetPlace(meet) ? `<span class="muted">${escapeHtml(meetPlace(meet))}</span>` : ""}
          ${meet.score ? scorePills(meet.score) : ""}
        </a>`).join("")}
    </div>
    <section class="section card">
      <h2>Add a meet</h2>
      <form id="meet-form" class="stack">
        <label>Name <input name="name" required maxlength="160" /></label>
        <label>Dates <input name="dates_label" placeholder="March 12-14 2027" /></label>
        <label>Venue <input name="venue" /></label>
        <label>City <input name="city" /></label>
        <label>State <input name="state" maxlength="40" /></label>
        <button class="btn primary" type="submit">Save meet</button>
      </form>
    </section>`;
  bindPicker();
  document.getElementById("meet-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = new FormData(event.target);
    await api("/api/meets", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(Object.fromEntries(form.entries())),
    });
    toast("Meet added");
    render();
  });
}

async function renderMeet(id) {
  const params = new URLSearchParams();
  if (state.gymnastId) params.set("gymnast_id", String(state.gymnastId));
  if (state.visitor?.name) params.set("visitor_name", state.visitor.name);
  const query = params.toString();
  const meet = await api(`/api/meets/${id}${query ? `?${query}` : ""}`);
  if (meet.gymnast) state.gymnastId = meet.gymnast.id;
  paintGymnast(meet.gymnast);
  app.innerHTML = `
    <p><a class="back-link" href="#/meets">← All meets</a></p>
    <section class="hero">
      <div class="kicker">${escapeHtml(meet.season)} · ${escapeHtml(meet.kind)}</div>
      <h1>${escapeHtml(meet.name)}</h1>
      <p>${escapeHtml(meet.summary)}</p>
      <p>${escapeHtml(meet.dates_label)} · ${escapeHtml(meet.venue)} · ${escapeHtml(meet.address || meet.place)}</p>
      <div class="hero-actions">
        ${meet.maps_url ? `<a class="btn primary" target="_blank" rel="noopener" href="${escapeHtml(meet.maps_url)}">Map</a>` : ""}
        ${meet.website ? `<a class="btn gold" target="_blank" rel="noopener" href="${escapeHtml(meet.website)}">Meet info</a>` : ""}
      </div>
    </section>
    <section class="section">
      <div class="name-row">
        ${profilePhoto(meet.gymnast, { small: true })}
        <div style="flex:1">${gymnastPicker(meet.gymnasts, meet.gymnast?.id)}</div>
      </div>
    </section>
    <section class="section">
      <div class="section-head"><h2>Events</h2><span class="badge open">Click for videos & pictures</span></div>
      <div class="event-grid">
        ${meet.events.map((event) => `
          <a class="event-tile ${event.kind}" href="#/events/${event.id}">
            <div class="card-badges"><span class="muted">${escapeHtml(event.short)}</span><span class="badge open">Click for videos & pictures</span></div>
            ${eventPreview(event)}
            <strong>${escapeHtml(event.label)}</strong>
            <p class="muted">${event.video_count} videos · ${event.photo_count} pictures</p>
          </a>`).join("")}
      </div>
    </section>
    <section class="section scoreboard">
      <div class="section-head"><h2>Meet scores</h2></div>
      ${scoreTable(meet.scores)}
      <div class="score-actions">
        <button class="btn gold" type="button" id="check-scores">Check ScoreKing now</button>
      </div>
      <form id="scan-form" class="stack" style="margin-top:12px">
        <p>If ScoreKing scores are not available, load manually using a screenshot or in the fields below.</p>
        <label class="file-btn">Choose score screenshot
          <input id="score-file" type="file" accept="image/*,.heic,.heif" />
        </label>
      </form>
      <div id="scan-review"></div>
      <form id="manual-score" class="stack" style="margin-top:12px">
        <h3>Or type the scores</h3>
        <div class="scan-grid">
          ${["vault", "bars", "beam", "floor", "all_around"].map((key) => `
            <label>${key.replace("_", " ")} <input name="${key}" inputmode="decimal" value="${meet.score?.[key] ?? ""}" /></label>`).join("")}
        </div>
        <button class="btn primary" type="submit">Save scores</button>
      </form>
    </section>
    <section class="section card">
      <h2>Meet links</h2>
      <div class="links">${meet.links.map((link) => `<a href="${escapeHtml(link.url)}" target="_blank" rel="noopener">${escapeHtml(link.label)}</a>`).join("")}</div>
      ${meet.notes ? `<p class="muted" style="margin-top:12px">${escapeHtml(meet.notes)}</p>` : ""}
    </section>`;
  bindPicker();
  document.getElementById("check-scores").addEventListener("click", () => checkScoreKing());
  document.getElementById("score-file").addEventListener("change", (event) => scanScore(meet, event.target.files[0]));
  document.getElementById("manual-score").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = Object.fromEntries(new FormData(event.target).entries());
    await saveMeetScore(meet.id, meet.gymnast.id, form, "manual");
  });
}

function scoreTable(scores) {
  if (!scores?.length) return `<p class="muted">No scores saved for this meet yet.</p>`;
  return `<div class="table-wrap"><table class="score-table">
    <thead><tr><th>Gymnast</th><th class="num">VT</th><th class="num">UB</th><th class="num">BB</th><th class="num">FX</th><th class="num">AA</th></tr></thead>
    <tbody>
      ${scores.map((score) => `<tr>
        <td>${escapeHtml(score.gymnast_name || "Gymnast")}</td>
        <td class="num">${scoreText(score.vault)}${score.vault_place ? ` <small>(${score.vault_place})</small>` : ""}</td>
        <td class="num">${scoreText(score.bars)}</td>
        <td class="num">${scoreText(score.beam)}</td>
        <td class="num">${scoreText(score.floor)}</td>
        <td class="num">${scoreText(score.all_around)}</td>
      </tr>`).join("")}
    </tbody>
  </table></div>`;
}

async function scanScore(meet, file) {
  if (!file) return;
  const body = new FormData();
  body.append("gymnast_id", String(meet.gymnast.id));
  body.append("screenshot", file);
  toast("Reading screenshot…");
  try {
    const parsed = await api(`/api/meets/${meet.id}/scores/scan`, { method: "POST", body });
    const box = document.getElementById("scan-review");
    box.innerHTML = `
      <div class="card" style="margin-top:12px">
        <h3>Check the numbers</h3>
        ${parsed.screenshot_url ? `<img class="preview" alt="Score screenshot" src="${parsed.screenshot_url}" />` : ""}
        <form id="confirm-scan" class="stack">
          <div class="scan-grid">
            ${["vault", "bars", "beam", "floor", "all_around"].map((key) => `
              <label>${key.replace("_", " ")} <input name="${key}" inputmode="decimal" value="${parsed[key] ?? ""}" /></label>`).join("")}
          </div>
          <details><summary>Text the reader saw</summary><pre>${escapeHtml(parsed.ocr_text || "")}</pre></details>
          <button class="btn primary" type="submit">Save these scores</button>
        </form>
      </div>`;
    document.getElementById("confirm-scan").addEventListener("submit", async (event) => {
      event.preventDefault();
      const form = Object.fromEntries(new FormData(event.target).entries());
      form.ocr_text = parsed.ocr_text || "";
      form.screenshot_name = parsed.screenshot_name || "";
      await saveMeetScore(meet.id, meet.gymnast.id, form, "screenshot");
    });
  } catch (error) {
    toast(error.message);
  }
}

async function saveMeetScore(meetId, gymnastId, form, source) {
  const payload = { gymnast_id: gymnastId, source };
  for (const key of ["vault", "bars", "beam", "floor", "all_around"]) {
    payload[key] = form[key] === "" || form[key] == null ? null : Number(form[key]);
  }
  if (form.ocr_text) payload.ocr_text = form.ocr_text;
  if (form.screenshot_name) payload.screenshot_name = form.screenshot_name;
  await api(`/api/meets/${meetId}/scores`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  toast("Scores saved");
  render();
}

async function renderEvent(id) {
  const event = await api(`/api/events/${id}?visitor_name=${encodeURIComponent(state.visitor?.name || "")}`);
  paintGymnast({ id: event.gymnast_id, name: event.gymnast_name, photo_url: event.photo_url });
  app.innerHTML = `
    <p><a class="back-link" href="#/meets/${event.meet_id}">← ${escapeHtml(event.meet_name)}</a></p>
    <section class="hero">
      <div class="name-row">${profilePhoto({ name: event.gymnast_name, photo_url: event.photo_url }, { small: true })}<div class="kicker">${escapeHtml(event.gymnast_name)}</div></div>
      <h1>${escapeHtml(event.label)}</h1>
      <p>Upload videos and pictures from the phone. Friends, family, and coaches can like and cheer each one.</p>
    </section>
    <section class="section">
      <div class="section-head"><h2>Clips and pictures</h2></div>
      <div class="media-grid">
        ${event.media.length ? event.media.map(mediaCard).join("") : `<div class="empty">Nothing uploaded for this event yet.</div>`}
      </div>
    </section>
    <section class="section card">
      <h2>Add from the phone</h2>
      <div class="stack">
        <label>Caption <input id="media-caption" maxlength="240" placeholder="Stick the landing!" /></label>
        <label class="file-btn">Choose videos or pictures
          <input id="media-files" name="files" type="file" accept="image/*,video/*,.heic,.heif,.mov" multiple />
        </label>
        <label class="file-btn">Take a picture or video
          <input id="media-camera" type="file" accept="image/*,video/*" capture="environment" />
        </label>
        <p class="muted">Picked files upload as soon as you choose them.</p>
      </div>
    </section>`;
  const upload = async (files) => {
    if (!files?.length) return;
    const body = new FormData();
    [...files].forEach((file) => body.append("files", file));
    body.append("caption", document.getElementById("media-caption")?.value || "");
    toast("Uploading…");
    try {
      await api(`/api/events/${id}/media`, { method: "POST", body });
      toast("Saved to the drive");
      render();
    } catch (error) {
      toast(error.message);
    }
  };
  document.getElementById("media-files").addEventListener("change", (event) => upload(event.target.files));
  document.getElementById("media-camera").addEventListener("change", (event) => upload(event.target.files));
  bindMedia(event);
}

function mediaCard(item) {
  const visual = item.kind === "video"
    ? `<video controls playsinline webkit-playsinline preload="metadata" poster="${item.thumb_url}" src="${item.file_url}"></video>`
    : `<img alt="${escapeHtml(item.caption || item.original_name)}" src="${item.file_url}" />`;
  return `<article class="card media-card" data-media="${item.id}">
    ${visual}
    <div class="media-body">
      <p>${escapeHtml(item.caption || item.original_name)}</p>
      <div class="row">
        <button class="btn ghost like-btn ${item.liked ? "liked" : ""}" data-like="${item.id}">♥ ${item.like_count}</button>
        <button class="btn ghost tiny" data-delete="${item.id}" data-kind="${item.kind}">Remove</button>
      </div>
      <div class="comments">
        ${item.comments.map((comment) => `<div class="comment"><b>${escapeHtml(comment.visitor_name)}</b><span class="role">${escapeHtml(comment.role)}</span><div>${escapeHtml(comment.body)}</div></div>`).join("")}
      </div>
      <form class="stack comment-form" data-comment="${item.id}">
        <textarea name="body" maxlength="800" placeholder="Leave a cheer" required></textarea>
        <button class="btn primary" type="submit">Send cheer</button>
      </form>
    </div>
  </article>`;
}

function bindMedia(event) {
  app.querySelectorAll("[data-like]").forEach((button) => {
    button.addEventListener("click", async () => {
      const visitor = await ensureVisitor();
      if (!visitor) return;
      await api(`/api/media/${button.dataset.like}/likes`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ visitor_name: visitor.name }),
      });
      render();
    });
  });
  app.querySelectorAll("[data-delete]").forEach((button) => {
    button.addEventListener("click", async () => {
      const kind = button.dataset.kind === "video" ? "video" : "picture";
      if (!confirm(`Are you sure you want to remove this ${kind}?`)) return;
      await api(`/api/media/${button.dataset.delete}`, { method: "DELETE" });
      render();
    });
  });
  app.querySelectorAll(".comment-form").forEach((form) => {
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const visitor = await ensureVisitor();
      if (!visitor) return;
      await api(`/api/media/${form.dataset.comment}/comments`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          visitor_name: visitor.name,
          role: visitor.role,
          body: form.body.value,
        }),
      });
      render();
    });
  });
}

async function renderScores() {
  const data = await api(`/api/scores${state.gymnastId ? `?gymnast_id=${state.gymnastId}` : ""}`);
  window.__gymnastNames = Object.fromEntries((data.gymnasts || []).map((g) => [g.id, g.name]));
  paintGymnast(data.gymnast);
  app.innerHTML = `
    <section class="section-head"><div class="name-row">${profilePhoto(data.gymnast, { small: true })}<div><h1>Score book</h1><p class="muted">${escapeHtml(data.gymnast?.name || "")} across every meet.</p></div></div></section>
    ${gymnastPicker(data.gymnasts, data.gymnast?.id)}
    <section class="section scoreboard">
      <p class="muted">Meet Day checks ScoreKing once a day, and every 30 minutes on meet dates, including meets listed under another name such as Let It Snow.</p>
      <div class="score-actions">
        <button class="btn gold" type="button" id="check-scores">Check ScoreKing now</button>
      </div>
      ${data.scores.length ? `<div class="table-wrap"><table class="score-table">
        <thead><tr><th>Meet</th><th class="num">VT</th><th class="num">UB</th><th class="num">BB</th><th class="num">FX</th><th class="num">AA</th></tr></thead>
        <tbody>
          ${data.scores.map((score) => `<tr>
            <td><a href="#/meets/${score.meet_id}">${escapeHtml(score.meet_name)}</a><div class="muted">${escapeHtml(score.meet_dates)}</div></td>
            <td class="num">${scoreText(score.vault)}</td>
            <td class="num">${scoreText(score.bars)}</td>
            <td class="num">${scoreText(score.beam)}</td>
            <td class="num">${scoreText(score.floor)}</td>
            <td class="num">${scoreText(score.all_around)}</td>
          </tr>`).join("")}
        </tbody>
      </table></div>` : `<p class="muted">No scores yet. Check ScoreKing now, or open a meet and upload a screenshot.</p>`}
    </section>`;
  bindPicker();
  document.getElementById("check-scores")?.addEventListener("click", () => checkScoreKing());
}

async function renderGym() {
  const gym = await api("/api/gym");
  app.innerHTML = `
    <section class="gym-logo-card">
      <img class="gym-logo" src="/static/cga-logo.png" alt="Carolina Gymnastics Academy logo" />
    </section>
    <section class="hero gym-hero">
      <div class="kicker">Home gym</div>
      <h1>${escapeHtml(gym.name)}</h1>
      <p>${escapeHtml(gym.address)}</p>
      <p>${escapeHtml(gym.phone)} · ${escapeHtml(gym.email)}</p>
      <div class="hero-actions">
        <a class="btn primary" target="_blank" rel="noopener" href="${escapeHtml(gym.website)}">Website</a>
        <a class="btn gold" target="_blank" rel="noopener" href="${escapeHtml(gym.maps)}">Directions</a>
      </div>
    </section>
    <section class="section card">
      <h2>Links</h2>
      <div class="links">
        <a target="_blank" rel="noopener" href="${escapeHtml(gym.story)}">Our story</a>
        <a target="_blank" rel="noopener" href="${escapeHtml(gym.contact)}">Contact</a>
        <a target="_blank" rel="noopener" href="${escapeHtml(gym.team_nc)}">Team NC AAU</a>
        <a target="_blank" rel="noopener" href="${escapeHtml(gym.scorebook)}">Ella on Meet Scorebook</a>
        <a target="_blank" rel="noopener" href="${escapeHtml(gym.club_scores)}">CGA scores</a>
      </div>
    </section>`;
}

async function checkScoreKing() {
  toast("Checking ScoreKing…");
  try {
    const result = await api("/api/scores/sync", { method: "POST" });
    if (result.busy) {
      toast("A ScoreKing check is already running.");
      return;
    }
    toast(result.saved ? `Updated ${result.saved} score${result.saved === 1 ? "" : "s"}` : "No new ScoreKing scores");
    render();
  } catch (error) {
    toast(error.message);
  }
}

function ensureVisitor() {
  if (state.visitor?.name) return Promise.resolve(state.visitor);
  dialog.showModal();
  return new Promise((resolve) => {
    cheerForm.onsubmit = (event) => {
      const submitter = event.submitter;
      if (submitter?.value === "cancel") {
        resolve(null);
        return;
      }
      event.preventDefault();
      const visitor = {
        name: cheerForm.visitor_name.value.trim(),
        role: cheerForm.role.value,
      };
      if (!visitor.name) return;
      state.visitor = visitor;
      localStorage.setItem("visitor", JSON.stringify(visitor));
      dialog.close();
      resolve(visitor);
    };
  });
}

async function render() {
  paintNav();
  const hash = location.hash || "#/";
  app.innerHTML = `<p class="muted">Loading…</p>`;
  try {
    const meet = hash.match(/^#\/meets\/(\d+)/);
    const event = hash.match(/^#\/events\/(\d+)/);
    if (meet) await renderMeet(meet[1]);
    else if (event) await renderEvent(event[1]);
    else if (hash.startsWith("#/meets")) await renderMeets();
    else if (hash.startsWith("#/scores")) await renderScores();
    else if (hash.startsWith("#/gym")) await renderGym();
    else await renderHome();
    window.__gymnastNames = window.__gymnastNames || {};
    window.scrollTo(0, 0);
  } catch (error) {
    app.innerHTML = `<div class="empty"><h2>Could not load</h2><p>${escapeHtml(error.message)}</p></div>`;
  }
}

document.getElementById("gymnast-form").addEventListener("submit", async (event) => {
  const submitter = event.submitter;
  if (submitter?.value === "cancel") return;
  event.preventDefault();
  const form = document.getElementById("gymnast-form");
  const payload = Object.fromEntries(new FormData(form).entries());
  const status = document.getElementById("gymnast-status");
  const save = form.querySelector('button[value="save"]');
  if (status) status.hidden = false;
  if (save) save.disabled = true;
  try {
    const created = await api("/api/gymnasts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    state.gymnastId = created.id;
    localStorage.setItem("gymnastId", String(created.id));
    document.getElementById("gymnast-dialog").close();
    const scores = await api(`/api/scores?gymnast_id=${created.id}`);
    const count = scores.scores?.length || 0;
    toast(count ? `Gymnast added. Found scores for ${count} meet${count === 1 ? "" : "s"}.` : "Gymnast added. No ScoreKing scores found yet.");
    render();
  } catch (error) {
    if (status) status.hidden = true;
    if (save) save.disabled = false;
    toast(error.message);
  }
});

window.addEventListener("hashchange", render);
render();
