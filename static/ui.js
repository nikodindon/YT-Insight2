const $ = (id) => document.getElementById(id),
  f = $("editor"),
  fields = f.elements;
let active = "",
  current,
  jobs = [],
  tab = "report",
  pasted = false,
  options,
  busy = false;
const show = (id, on) => ($(id).hidden = !on);
const error = (err) => ($("error").textContent = err.message || err);
const post = (data) => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(data),
});
async function api(path, opts) {
  const r = await fetch("/api/" + path, opts);
  if (!r.ok)
    throw Error(
      (await r.json().catch(() => ({}))).error ||
        (r.status === 413
          ? "Import trop volumineux."
          : "Action impossible. Vérifiez le studio."),
    );
  return r.json();
}
window.onunhandledrejection = (ev) => error(ev.reason);
document.body.classList.toggle("dark", localStorage.dark === "true");
$("theme").onclick = () =>
  (localStorage.dark = document.body.classList.toggle("dark"));
for (let i = 0; i < 39; i++) {
  const bar = document.createElement("b");
  bar.style.height =
    5 + 76 * Math.abs(Math.sin(i * 0.27) * Math.cos(i * 0.83)) + "%";
  document.querySelector(".wave").append(bar);
}
function source(p) {
  pasted = p;
  show("document", p);
  show("video", !p);
  fields.url.disabled = p;
  fields.text.disabled = !p;
  fields.text.required = p;
  $("paste").classList.toggle("selected", p);
  $("youtube").classList.toggle("selected", !p);
  estimate();
}
function estimate() {
  const n = fields.text.value.length;
  $("estimate").textContent =
    pasted && n
      ? n.toLocaleString("fr") +
        " caractères · ≈ " +
        Math.ceil(n / (+fields.budget.value || 12000)) +
        " extrait(s)"
      : "";
}
$("paste").onclick = () => source(true);
$("youtube").onclick = () => source(false);
f.oninput = estimate;
$("file").onchange = async () => {
  const file = $("file").files[0];
  if (!file) return;
  if (file.size > 3500000) return error("Fichier trop volumineux.");
  fields.text.value = await file.text();
  fields.title.value = file.name;
  estimate();
};
function configure(reset = true) {
  const p = fields.provider.value;
  fields.model.required = p === "LiteLLM";
  fields.model.placeholder = p === "LiteLLM" ? "Modèle requis" : "Automatique";
  if (reset) {
    fields.model.value = options.defaults[p] || "";
    $("models").replaceChildren();
  }
  document
    .querySelectorAll(".ai")
    .forEach((el) => (el.hidden = p === "Transcription"));
  show("refresh", p === "Local" || p === "LiteLLM");
  $("notice").textContent = {
    Local:
      "Serveur compatible OpenAI · LOCAL_URL (par défaut 127.0.0.1:8080/v1)",
    LiteLLM:
      "La transcription sera envoyée au proxy LITELLM_URL et au modèle choisi.",
    ChatGPT:
      "La transcription sera envoyée à OpenAI via Codex. Connectez-vous avec codex login.",
    Transcription: "Aucun appel à un modèle de langage.",
  }[p];
  $("submit").textContent =
    p === "Transcription"
      ? "Enregistrer la transcription →"
      : "Lancer l’analyse →";
}
$("provider").onchange = () => configure();
$("refresh").onclick = async () => {
  error("");
  const provider = fields.provider.value;
  const data = await api("models", post({ provider }));
  if (provider !== fields.provider.value) return;
  $("models").replaceChildren(...data.models.map((m) => new Option(m, m)));
  fields.model.value ||= data.models[0] || "";
};
function check(sections) {
  for (const el of document.querySelectorAll("#sections input"))
    el.checked = sections.includes(el.value);
}
$("depth").onchange = () =>
  check(options.sections.slice(0, [1, 3, 6, 8][$("depth").selectedIndex]));
$("sample").onclick = () => {
  source(true);
  fields.title.value = "Carnet de voyage · Hakone";
  fields.text.value = JSON.stringify(
    {
      segments: [
        {
          start: 0,
          text: "Depuis Tokyo, nous avons pris le train vers Hakone pour deux jours.",
        },
        {
          start: 42,
          text: "La pluie a retardé la traversée du lac Ashi. Nous avons choisi le musée en plein air.",
        },
        {
          start: 98,
          text: "Pour le prochain voyage, je garderai une journée libre pour les imprévus.",
        },
      ],
    },
    null,
    2,
  );
  fields.provider.value = "Transcription";
  configure();
  estimate();
};
function library() {
  $("list").replaceChildren();
  for (const j of jobs.filter((x) =>
    x.title.toLowerCase().includes($("search").value.toLowerCase()),
  )) {
    const b = document.createElement("button"),
      s = document.createElement("span");
    b.textContent = j.title;
    s.textContent =
      j.provider + " · " + (j.state === "error" ? "Erreur" : j.stage);
    b.append(s);
    b.classList.toggle("current", active === j.id);
    b.onclick = () => openJob(j.id);
    $("list").append(b);
  }
}
$("search").oninput = library;
function openJob(id) {
  active = id;
  current = null;
  tab = "report";
  error("");
  show("editor", !id);
  show("viewer", false);
  $("crumb").textContent = id ? "Dossier" : "Nouvelle analyse";
  $("filter").value = "";
  library();
  window.scrollTo(0, 0);
  if (id) poll();
}
$("new").onclick = () => {
  openJob("");
  f.reset();
  source(false);
  configure();
  $("depth").onchange();
};
f.onsubmit = async (ev) => {
  ev.preventDefault();
  error("");
  $("submit").disabled = true;
  const d = new FormData(f);
  try {
    const result = await api(
      "jobs",
      post({ ...Object.fromEntries(d), sections: d.getAll("sections") }),
    );
    openJob(result.id);
  } finally {
    $("submit").disabled = false;
  }
};
const timestamp = (t) =>
  t == null
    ? ""
    : "[" +
      String(Math.floor(t / 60)).padStart(2, "0") +
      ":" +
      String(Math.floor(t % 60)).padStart(2, "0") +
      "] ";
function render() {
  const j = current,
    body = $("content"),
    report = tab === "report";
  show("filter", !report);
  for (const id of ["report", "transcript"])
    $(id).classList.toggle("selected", id === tab);
  body.replaceChildren();
  if (report) {
    for (const line of j.report.split("\n")) {
      const el = document.createElement(/^#{1,4} /.test(line) ? "h3" : "span");
      el.textContent = line.replace(/^#{1,4} /, "") + "\n";
      body.append(el);
    }
  } else
    for (const r of j.segments) {
      if (!r.text.toLowerCase().includes($("filter").value.toLowerCase()))
        continue;
      const div = document.createElement("div");
      if (j.url && r.start != null) {
        const a = document.createElement("a");
        a.textContent = timestamp(r.start);
        a.href = j.url + "&t=" + Math.floor(r.start) + "s";
        a.target = "_blank";
        a.rel = "noreferrer";
        div.append(a);
      } else div.append(timestamp(r.start));
      div.append(r.text);
      body.append(div);
    }
}
$("filter").oninput = render;
for (const id of ["report", "transcript"])
  $(id).onclick = () => {
    tab = id;
    render();
  };
async function poll() {
  if (busy) return;
  busy = true;
  try {
    jobs = await api("jobs");
    library();
    if (!active) return;
    const id = active,
      summary = jobs.find((j) => j.id === id);
    if (!summary) return openJob("");
    if (
      current &&
      current.stage === summary.stage &&
      current.state === summary.state
    )
      return;
    const j = await api("jobs/" + id);
    if (active !== id) return;
    current = j;
    show("viewer", true);
    $("title").textContent = j.title;
    $("meta").textContent = [
      j.date.slice(0, 10),
      j.provider,
      j.model,
      j.depth,
      j.device_used,
      j.detected,
      j.cached ? "Cache utilisé" : "",
    ]
      .filter(Boolean)
      .join("  ·  ");
    $("stage").textContent = j.stage;
    $("stage").className = j.state;
    const running = ["waiting", "running"].includes(j.state);
    document.querySelector("progress").hidden = !running;
    for (const name of ["again", "delete"]) show(name, !running);
    for (const name of ["md", "json", "transcript"])
      show(name, j.segments.length);
    show("report", !!j.report);
    tab = j.report ? "report" : "transcript";
    render();
  } finally {
    busy = false;
  }
}
$("again").onclick = () => {
  const j = current;
  openJob("");
  source(!j.url);
  for (const k of [
    "title",
    "url",
    "provider",
    "model",
    "budget",
    "depth",
    "focus",
    "device",
    "whisper",
    "language",
  ])
    fields[k].value = j[k];
  fields.text.value = j.url ? "" : JSON.stringify({ segments: j.segments });
  check(j.sections);
  configure(false);
  estimate();
};
$("delete").onclick = async () => {
  if (!confirm("Supprimer ce dossier et sa transcription ?")) return;
  await api("jobs/" + active, { ...post({}), method: "DELETE" });
  openJob("");
  await poll();
};
function download(ext) {
  const j = current;
  const data =
    ext === "json"
      ? JSON.stringify(j, null, 2)
      : [
          "# " + j.title,
          j.url,
          j.date + " · " + j.provider + " " + j.model,
          j.report,
          "## Transcription",
          j.segments.map((r) => timestamp(r.start) + r.text).join("\n\n"),
        ].join("\n\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([data], { type: "text/plain;charset=utf-8" }),
  );
  a.download = "insight-" + j.id + "." + ext;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
$("md").onclick = () => download("md");
$("json").onclick = () => download("json");
async function init() {
  options = await api("options");
  for (const p of options.providers) $("provider").add(new Option(p, p));
  for (const d of options.depth)
    $("depth").add(new Option(d, d, d === "Standard", d === "Standard"));
  for (const s of options.sections) {
    const l = document.createElement("label"),
      c = document.createElement("input");
    c.type = "checkbox";
    c.name = "sections";
    c.value = s;
    l.append(c, s);
    $("sections").append(l);
  }
  $("new").click();
  setInterval(poll, 1800);
  await poll();
}
init();
