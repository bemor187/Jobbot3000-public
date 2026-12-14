const state = {
  profileId: localStorage.getItem("jobbot.profileId") || "",
  tier: localStorage.getItem("jobbot.tier") || "free",
  packet: null,
  step: 0,
  applicationId: "",
  hosted: false,
  payments: false,
  signedOut: false,
};

const $ = (id) => document.getElementById(id);

// Where data lives, said truthfully for both setups (issue 173): self-hosted it is this
// machine; on a hosted server (JOBBOT_ACCOUNTS=1) it is the person's account on our server.
function where() {
  return state.hosted ? "in your account" : "on this machine";
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  const text = await response.text();
  let body = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = { detail: text };
  }
  if (!response.ok) {
    const detail = body && body.detail ? body.detail : response.statusText;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return body;
}

function show(panel) {
  if (state.signedOut) return;
  for (const name of ["setup", "jobs", "packet", "plan"]) {
    $(name).classList.toggle("hidden", name !== panel);
  }
  $("load-code").addEventListener("click", loadFromCode);
$("copy-code").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(state.profileId);
    $("copy-status").textContent = "Copied.";
  } catch {
    $("copy-status").textContent = "Copying isn't allowed here. Select the code and copy it by hand.";
  }
});

document.querySelectorAll("nav button").forEach((button) => {
    button.setAttribute("aria-current", button.dataset.panel === panel ? "true" : "false");
  });
  if (panel === "plan") {
    refreshPlan();
  }
  if (panel === "packet") {
    refreshSaved();
  }
}

function when(stamp) {
  const date = new Date(stamp);
  return Number.isNaN(date.getTime()) ? stamp || "" : date.toLocaleString();
}

async function refreshSaved() {
  const list = $("saved-list");
  list.innerHTML = "";
  if (!state.profileId) {
    $("saved-status").textContent = "Save a profile to keep packets.";
    return;
  }
  try {
    const body = await api(`/api/v1/documents?profile_id=${encodeURIComponent(state.profileId)}`);
    $("saved-status").textContent = body.documents.length
      ? `${body.documents.length} saved ${where()}.`
      : "No saved packets yet.";
    for (const row of body.documents) {
      const card = document.createElement("article");
      card.className = "queue-card";
      const head = document.createElement("strong");
      head.textContent = row.company ? `${row.title} at ${row.company}` : row.title || "Packet";
      const meta = document.createElement("div");
      const decision = row.decision || {};
      meta.textContent = `${decision.status || ""} · score ${decision.score ?? ""} · ${when(row.created_at)}`;
      const open = document.createElement("button");
      open.type = "button";
      open.textContent = "Open";
      open.addEventListener("click", async () => {
        try {
          renderPacket(await api(`/api/v1/documents/${row.id}`));
        } catch (error) {
          $("saved-status").textContent = error.message;
        }
      });
      const pdf = document.createElement("button");
      pdf.type = "button";
      pdf.textContent = "Resume PDF";
      pdf.addEventListener("click", () => {
        window.location = `/api/v1/documents/${row.id}/resume.pdf`;
      });
      card.append(head, meta, open, pdf);
      list.appendChild(card);
    }
  } catch (error) {
    $("saved-status").textContent = error.message;
  }
}

function renderDecisions(results) {
  const list = $("job-list");
  list.innerHTML = "";
  for (const { job, decision } of results) {
    const row = document.createElement("article");
    row.className = "decision-row";
    if (decision) row.dataset.status = decision.status;
    const head = document.createElement("strong");
    head.textContent = job.company ? `${job.title} · ${job.company}` : job.title;
    const meta = document.createElement("div");
    meta.className = "status";
    meta.textContent = decision
      ? `${decision.status} · score ${decision.score} · ${decision.reason || ""}`
      : "Not scored yet.";
    const use = document.createElement("button");
    use.type = "button";
    use.textContent = "Use this job";
    use.addEventListener("click", () => {
      fillJob(job);
      $("decision").textContent = decision ? `${decision.status} · ${decision.reason || ""}` : "";
    });
    row.append(head, meta, use);
    if (!decision || decision.status !== "skipped") {
      const write = document.createElement("button");
      write.type = "button";
      write.className = "primary";
      write.textContent = "Write the packet";
      write.addEventListener("click", () => {
        fillJob(job);
        $("generate").click();
      });
      row.appendChild(write);
    }
    list.appendChild(row);
  }
}

async function scoreSampleJobs() {
  if (!state.profileId) {
    $("score-status").textContent = "Save a profile first.";
    return;
  }
  const jobs = state.sampleJobs || [];
  if (!jobs.length) {
    $("score-status").textContent = "No sample jobs to score.";
    return;
  }
  $("score-status").textContent = state.hosted ? "Scoring…" : "Scoring on this machine…";
  try {
    const body = await api("/api/v1/match", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ profile_id: state.profileId, jobs: jobs.slice(0, 20) }),
    });
    renderDecisions(body.results);
    $("score-status").textContent = `${body.results.length} jobs scored. Nothing was submitted.`;
  } catch (error) {
    $("score-status").textContent = error.message;
  }
}

function formJob() {
  return {
    title: $("job-title").value.trim(),
    company: $("job-company").value.trim(),
    location: $("job-location").value.trim(),
    description: $("job-description").value.trim(),
  };
}

function fillJob(job) {
  $("job-title").value = job.title || "";
  $("job-company").value = job.company || "";
  $("job-location").value = job.location || "";
  $("job-description").value = job.description || "";
}

const STEPS = [
  { field: "full-name", question: "What name goes on your resume?", hint: "", autocomplete: "name" },
  { field: "city", question: "What city do you live in?", hint: "Used to judge commute and local jobs.", autocomplete: "address-level2" },
  {
    field: "floor",
    question: "What yearly pay are you aiming for?",
    hint: "Jobs that clearly pay less are held back. Numbers only, like 48000.",
    inputmode: "numeric",
  },
  { field: "employer", question: "Who did you work for most recently?", hint: "One employer is enough to start." },
  { field: "role-title", question: "What was your job title there?", hint: "" },
  {
    field: "bullets",
    question: "What did you do there?",
    hint: "One fact per line. Only what is true. Delete anything you do not want claimed.",
    multiline: true,
  },
  {
    field: "skills",
    question: "What skills and programs do you use?",
    hint: "Separate them with commas.",
  },
];

function wizardBox() {
  return STEPS[state.step].multiline ? $("wizard-text") : $("wizard-input");
}

function showStep(focus = true) {
  const done = state.step >= STEPS.length;
  $("wizard-back").disabled = state.step === 0;
  if (done) {
    $("wizard-count").textContent = "Ready to save";
    $("wizard-label").textContent = `${$("full-name").value || "Your profile"} · ${$("city").value || "no city"} · ${$("employer").value || "no employer yet"}`;
    $("wizard-input").classList.add("hidden");
    $("wizard-text").classList.add("hidden");
    $("wizard-hint").textContent = "Nothing is stored until you tap Save. Open Show every field to check the rest.";
    $("wizard-next").classList.add("hidden");
    return;
  }
  const step = STEPS[state.step];
  $("wizard-next").classList.remove("hidden");
  $("wizard-count").textContent = `Question ${state.step + 1} of ${STEPS.length}`;
  $("wizard-label").textContent = step.question;
  $("wizard-hint").textContent = step.hint;
  $("wizard-input").classList.toggle("hidden", Boolean(step.multiline));
  $("wizard-text").classList.toggle("hidden", !step.multiline);
  const box = wizardBox();
  $("wizard-label").setAttribute("for", box.id);
  box.value = $(step.field).value;
  if (!step.multiline) {
    box.setAttribute("inputmode", step.inputmode || "text");
    box.setAttribute("autocomplete", step.autocomplete || "off");
  }
  if (focus) box.focus();
}

function keepStep() {
  if (state.step < STEPS.length) {
    $(STEPS[state.step].field).value = wizardBox().value.trim();
  }
}

function restartWizard() {
  state.step = 0;
  showStep();
}

function skillText(profile) {
  return (profile.skills || []).flatMap((group) => group.items || []).join(", ");
}

function profileFromForm(base) {
  const profile = base || {
    schema_version: "1.0.0",
    identity: {},
    compensation: { currency: "USD", salary_floor_annual: 48000, desired_pay_annual: 56000 },
    location: { home_city: "", remote_ok: true, relocate: false },
    experience: [],
    education: [],
    skills: [],
    honesty: {
      never_claim: [],
      not_held: [],
      needs_confirmation: [],
      rules: ["Never invent experience, credentials, metrics, employers, dates, roles, or year counts."],
    },
  };
  profile.identity.full_name = $("full-name").value.trim() || profile.identity.full_name || "New user";
  // Sensitive answers are used only with this optional consent (issue 172).
  profile.work_authorization = { ...(profile.work_authorization || {}), share_sensitive: $("share-sensitive").checked };
  delete profile.work_authorization.sms_consent;
  profile.location.home_city = $("city").value.trim();
  const floor = Number($("floor").value || 0);
  profile.compensation.salary_floor_annual = floor;
  profile.compensation.desired_pay_annual = Math.max(floor, profile.compensation.desired_pay_annual || floor);
  const skills = $("skills").value.split(",").map((item) => item.trim()).filter(Boolean);
  if (skills.join(", ") !== skillText(profile)) {
    profile.skills = skills.length ? [{ group: "Skills", items: skills }] : [];
  }
  const lines = $("bullets").value.split("\n").map((line) => line.trim()).filter(Boolean);
  const alreadyRich = (profile.experience || []).length > 1;
  const kept = confirmedRoles();
  if (kept.length) {
    profile.experience = kept;
  } else if (!alreadyRich && $("employer").value.trim() && lines.length) {
    profile.experience = [
      {
        employer: $("employer").value.trim(),
        titles: [$("role-title").value.trim() || "Experience"],
        bullets: lines,
        is_employer: true,
      },
    ];
  }
  return profile;
}

function field(label, value, multiline) {
  const wrap = document.createElement("label");
  wrap.textContent = label;
  const box = document.createElement(multiline ? "textarea" : "input");
  if (multiline) box.rows = 5;
  box.value = value || "";
  wrap.appendChild(box);
  return { wrap, box };
}

function renderRoles(roles) {
  const list = $("role-list");
  list.innerHTML = "";
  state.roleCards = [];
  $("roles-review").classList.toggle("hidden", !roles.length);
  for (const role of roles) {
    const card = document.createElement("article");
    card.className = "queue-card";
    const keep = document.createElement("label");
    keep.className = "keep";
    const tick = document.createElement("input");
    tick.type = "checkbox";
    keep.append(tick, " Keep this job");
    const employer = field("Employer", role.employer);
    const title = field("Title", (role.titles || [])[0]);
    const start = field("Start (like 2019 or 2019-03)", role.start);
    const end = field("End (a date or present)", role.end);
    const lines = field("What you did, one fact per line", (role.bullets || []).join("\n"), true);
    card.append(keep, employer.wrap, title.wrap, start.wrap, end.wrap, lines.wrap);
    if ((role.needs_review || []).length) {
      const note = document.createElement("p");
      note.className = "status";
      note.textContent = `Check this one: ${role.needs_review.join(", ")}.`;
      card.appendChild(note);
    }
    list.appendChild(card);
    state.roleCards.push({ tick, employer: employer.box, title: title.box, start: start.box, end: end.box, lines: lines.box, location: role.location || "" });
  }
}

function confirmedRoles() {
  const kept = [];
  for (const card of state.roleCards || []) {
    if (!card.tick.checked) continue;
    const employer = card.employer.value.trim();
    const bullets = card.lines.value.split("\n").map((line) => line.trim()).filter(Boolean);
    if (!employer) continue;
    const role = {
      employer,
      titles: [card.title.value.trim() || "Experience"],
      bullets,
      is_employer: true,
    };
    if (card.location) role.location = card.location;
    const start = card.start.value.trim();
    const end = card.end.value.trim();
    if (start) {
      role.start = start;
      if (end) role.end = end;
    } else {
      role.omit_dates = true;
    }
    kept.push(role);
  }
  return kept;
}

function showProfile(profile) {
  $("full-name").value = profile.identity.full_name || "";
  $("city").value = (profile.location && profile.location.home_city) || "";
  $("floor").value = (profile.compensation && profile.compensation.salary_floor_annual) || "";
  $("skills").value = skillText(profile);
  $("share-sensitive").checked = Boolean(profile.work_authorization && profile.work_authorization.share_sensitive === true);
  const role = (profile.experience || [])[0];
  if (role) {
    $("employer").value = role.employer || "";
    $("role-title").value = (role.titles || [])[0] || "";
    $("bullets").value = (role.bullets || []).join("\n");
  }
}

async function remember(id, tier) {
  state.profileId = id;
  state.tier = tier;
  localStorage.setItem("jobbot.profileId", id);
  localStorage.setItem("jobbot.tier", tier);
  $("setup-status").textContent = `Saved ${where()}. It is encrypted at rest.`;
  $("ask").classList.remove("hidden");
  showAccessCode();
}

function showAccessCode() {
  $("access-code").textContent = state.profileId;
  $("copy-status").textContent = "";
  $("access").classList.toggle("hidden", !state.profileId);
}

async function loadFromCode() {
  const code = $("code-input").value.trim();
  if (!/^[0-9a-fA-F-]{36}$/.test(code)) {
    $("setup-status").textContent = "That doesn't look like an access code. It has 36 letters, numbers and dashes.";
    return;
  }
  try {
    const saved = await api(`/api/v1/profiles/${encodeURIComponent(code)}`);
    showProfile(saved.profile);
    await remember(saved.id, saved.tier);
    state.step = STEPS.length;
    showStep(false);
    $("code-input").value = "";
    $("setup-status").textContent = "Opened your profile on this device.";
  } catch {
    $("setup-status").textContent = "No profile has that code. Check it and try again.";
  }
}

const PAID_PLAN_REFUSED =
  "A person turns on paid plans. Your plan stays on Free / slow for now. When you pay, send us your access code from the Setup screen.";

async function setTier(tier) {
  $("tier-status").textContent = "";
  if (state.payments && tier !== "free" && tier !== state.tier) {
    // Card payment through Stripe: show the renewal terms first; checkout needs the box ticked.
    showRenewal(tier);
    return;
  }
  try {
    const result = await api(`/api/v1/profiles/${state.profileId}/tier`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tier }),
    });
    state.tier = result.tier;
  } catch (error) {
    const saved = await api(`/api/v1/profiles/${state.profileId}`);
    state.tier = saved.tier;
    $("tier-status").textContent = PAID_PLAN_REFUSED;
  }
  localStorage.setItem("jobbot.tier", state.tier);
}

async function saveProfile(profile) {
  const payload = { profile, tier: state.tier || "free" };
  if (state.profileId) {
    const updated = await api(`/api/v1/profiles/${state.profileId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    await remember(updated.id, updated.tier);
    return;
  }
  const wanted = payload.tier;
  const created = await api("/api/v1/profiles", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ profile, tier: "free" }),
  });
  await remember(created.id, created.tier);
  if (wanted !== "free") {
    await setTier(wanted);
  }
}

function boldThen(element, bold, rest) {
  element.replaceChildren();
  const strong = document.createElement("strong");
  strong.textContent = bold;
  element.append(strong, document.createTextNode(rest));
}

function renderPacket(packet) {
  state.packet = packet;
  const decision = packet.decision || {};
  const source = packet.ollama_rejected
    ? "template (the model's draft failed the honesty check)"
    : packet.generator === "ollama"
      ? `rewritten by ${packet.model || "the local model"}, honesty check passed`
      : packet.generator;
  boldThen($("packet-meta"), decision.status || "", ` · score ${decision.score} · ${source}`);
  $("resume-view").textContent = (packet.documents && packet.documents.resume_markdown) || "No resume. The job was skipped.";
  $("letter-view").textContent = (packet.documents && packet.documents.cover_letter_markdown) || "";
  $("letter-view").classList.toggle("hidden", !$("letter-view").textContent.trim());
  const notes = (packet.documents && packet.documents.notes_markdown) || "";
  $("notes-view").textContent = notes;
  $("notes-box").classList.toggle("hidden", !notes.trim());
  $("download-notes").disabled = !notes.trim();
  boldThen($("decision"), decision.status || "", ` · ${decision.reason || ""}`);
  show("packet");
}

function download(name, text) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type: "text/markdown" }));
  link.download = name;
  link.click();
}

async function refreshPlan() {
  document.querySelectorAll("[data-tier]").forEach((button) => {
    button.setAttribute("aria-pressed", button.dataset.tier === state.tier ? "true" : "false");
  });
  $("manage-plan").classList.toggle("hidden", !(state.payments && state.profileId && state.tier !== "free"));
  if (!state.profileId) {
    $("usage").textContent = "Save a profile to see the daily limit.";
    return;
  }
  const usage = await api(`/api/v1/usage/${state.profileId}`);
  const answers = usage.model_answers || { used: 0, limit: usage.limit };
  $("usage").textContent = `${usage.tier}: ${usage.used} of ${usage.limit} packets used today. ${usage.remaining} left${usage.month ? `, ${usage.month.used} of ${usage.month.limit} this month` : ""}. ${answers.used} of ${answers.limit} model-worded answers used.`;
  const rows = await api(`/api/v1/applications?profile_id=${state.profileId}`);
  const list = $("queue-list");
  list.innerHTML = "";
  for (const row of rows.applications) {
    const card = document.createElement("article");
    card.className = "queue-card";
    boldThen(card, row.status, ` ${row.title} at ${row.company}`);
    card.append(document.createElement("br"), document.createTextNode(`${row.score ?? ""}`));
    if (row.status === "package_ready") {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = "Record confirmation";
      button.addEventListener("click", async () => {
        const note = $("confirm-note").value.trim();
        try {
          await api(`/api/v1/applications/${row.id}/confirm`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ note }),
          });
          await refreshPlan();
        } catch (error) {
          $("refund-result").textContent = error.message;
        }
      });
      card.appendChild(button);
    }
    list.appendChild(card);
  }
}

function priceText(plan) {
  return Number(plan.monthly_price_usd) > 0 ? "$" + plan.monthly_price_usd + " a month" : "Free";
}

function part(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  element.textContent = text;
  return element;
}

// A paid plan with the launch offer: a 50% OFF badge, the full price crossed out beside the
// sale price, and how long the sale price lasts. Without an offer, just the monthly price.
function renderPrice(label, plan) {
  const offer = plan.launch_offer;
  label.textContent = "";
  if (!offer || !(Number(plan.monthly_price_usd) > 0)) {
    label.textContent = priceText(plan);
    return;
  }
  const line = part("span", "price-line", "");
  line.append(part("s", "was", "$" + plan.monthly_price_usd), " ", part("strong", "now", "$" + offer.intro_monthly_price_usd), " a month");
  label.append(
    part("span", "sale-badge", `${offer.percent_off}% OFF`),
    line,
    part("span", "offer-line", `First ${offer.months} months, then $${plan.monthly_price_usd} a month`),
  );
}

// The renewal disclosure shown beside Pay (issue 170). Built from /plans, so it matches the price.
function renewalText(plan) {
  const offer = plan.launch_offer;
  const full = `$${plan.monthly_price_usd} a month`;
  const start = offer
    ? `You pay $${offer.intro_monthly_price_usd} a month for the first ${offer.months} months (${offer.percent_off}% off), then ${full}.`
    : `You pay ${full}.`;
  return (
    `${start} The plan renews automatically every month and your card is charged each month until you cancel. ` +
    "Cancel online any time with Manage or cancel plan on this screen; the plan stays active until the end of the month you paid for."
  );
}

function showRenewal(tier) {
  const plan = (state.plans || []).find((item) => item.tier === tier);
  if (!plan) return;
  state.pendingPlan = tier;
  $("renewal-terms").textContent = renewalText(plan);
  $("renewal-consent").checked = false;
  $("renewal-pay").disabled = true;
  $("renewal").classList.remove("hidden");
}

$("renewal-consent").addEventListener("change", () => {
  $("renewal-pay").disabled = !$("renewal-consent").checked;
});

$("renewal-cancel").addEventListener("click", () => {
  state.pendingPlan = "";
  $("renewal").classList.add("hidden");
});

$("renewal-pay").addEventListener("click", async () => {
  if (!$("renewal-consent").checked || !state.pendingPlan) return;
  try {
    const result = await api("/api/v1/checkout", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ profile_id: state.profileId, plan: state.pendingPlan, consent: true }),
    });
    window.location.href = result.url;
  } catch (error) {
    $("tier-status").textContent = error.message;
  }
});

$("manage-plan").addEventListener("click", async () => {
  try {
    const result = await api("/api/v1/billing-portal", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ profile_id: state.profileId }),
    });
    window.location.href = result.url;
  } catch (error) {
    $("tier-status").textContent = error.message;
  }
});

async function showPrices() {
  const result = await api("/api/v1/plans");
  state.plans = result.plans;
  for (const plan of result.plans) {
    const label = document.querySelector('[data-price="' + plan.tier + '"]');
    if (label) renderPrice(label, plan);
    const button = document.querySelector('[data-tier="' + plan.tier + '"]');
    if (button && plan.available === false) {
      // Held until a lawyer clears it (issue 177).
      button.disabled = true;
      button.classList.add("unavailable");
      label.append(part("span", "soon", "Not yet available"));
    }
  }
}

// Hosted servers (JOBBOT_ACCOUNTS=1) need a signed-in account. The account decides the profile,
// so the access code is not used there.
async function startAccount() {
  state.hosted = true;
  document.body.classList.add("hosted");
  document.querySelector(".eyebrow").textContent = "Your account";
  $("save-profile").textContent = "Save to my account";
  $("jobs-blurb").textContent = "Paste one description. It is matched on our server and never sent to an outside AI company. Nothing is submitted.";
  $("have-code").classList.add("hidden");
  $("delete-account").classList.remove("hidden");
  try {
    const account = await api("/api/v1/account");
    state.profileId = account.profile_id || "";
    if (state.profileId) localStorage.setItem("jobbot.profileId", state.profileId);
    else localStorage.removeItem("jobbot.profileId");
    $("account-email").textContent = account.email;
    $("account-bar").classList.remove("hidden");
    return true;
  } catch {
    localStorage.removeItem("jobbot.profileId");
    state.profileId = "";
    for (const name of ["setup", "jobs", "packet", "plan"]) $(name).classList.add("hidden");
    document.querySelector("nav").classList.add("hidden");
    $("signin").classList.remove("hidden");
    state.signedOut = true;
    return false;
  }
}

async function accountRequest(path, extra = {}) {
  $("signin-status").textContent = "";
  try {
    await api(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: $("signin-email").value, password: $("signin-password").value, ...extra }),
    });
    window.location.reload();
  } catch (error) {
    $("signin-status").textContent = error.message;
  }
}

$("signin-form").addEventListener("submit", (event) => {
  event.preventDefault();
  accountRequest("/api/v1/account/signin");
});

$("signup-button").addEventListener("click", () => {
  if (!$("signin-form").reportValidity()) return;
  if (!$("signup-agree").checked) {
    $("signin-status").textContent = "To create an account, confirm you are 18 or older and agree to the Terms and Privacy Policy.";
    $("signup-agree").focus();
    return;
  }
  // One box covers both: age 18+ and agreement to the current terms and privacy policy (issue 171).
  accountRequest("/api/v1/account/signup", { agree: true, adult: true });
});

$("signout").addEventListener("click", async () => {
  await api("/api/v1/account/signout", { method: "POST" });
  localStorage.removeItem("jobbot.profileId");
  window.location.reload();
});

$("delete-account").addEventListener("click", async () => {
  const password = window.prompt("This deletes your account, profile, packets and applications for good. Enter your password to confirm.");
  if (!password) return;
  try {
    await api("/api/v1/account", {
      method: "DELETE",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password }),
    });
    localStorage.removeItem("jobbot.profileId");
    window.location.reload();
  } catch (error) {
    $("account-status").textContent = error.message;
  }
});

// First-run guide (issue 158). Shown until dismissed or a profile exists.
function showWelcome() {
  const seen = localStorage.getItem("jobbot.welcomeDone") === "1";
  $("welcome").classList.toggle("hidden", seen || Boolean(state.profileId));
}

function dismissWelcome() {
  localStorage.setItem("jobbot.welcomeDone", "1");
  $("welcome").classList.add("hidden");
}

$("welcome-dismiss").addEventListener("click", dismissWelcome);
$("welcome-sample").addEventListener("click", () => {
  dismissWelcome();
  $("use-sample").click();
});

async function boot() {
  showPrices().catch(() => {});
  let health = null;
  try {
    health = await api("/api/v1/health");
    $("health").textContent = health.ollama
      ? "The local model is up. Packets still have to pass the fact check."
      : "The local model is not running. Packets use the verified template.";
  } catch (error) {
    $("health").textContent = error.message;
  }
  if (health && health.accounts && !(await startAccount())) return;
  state.payments = Boolean(health && health.payments);
  const checkout = new URLSearchParams(window.location.search).get("checkout");
  if (checkout) {
    history.replaceState(null, "", window.location.pathname);
    $("health").textContent =
      checkout === "success"
        ? "Payment received. Your plan changes as soon as Stripe confirms it, usually within a minute."
        : "Checkout was cancelled. Nothing was charged.";
  }
  state.sampleJobs = await api("/api/v1/sample-jobs");
  renderDecisions(state.sampleJobs.map((job) => ({ job, decision: null })));
  if (state.profileId) {
    try {
      const saved = await api(`/api/v1/profiles/${state.profileId}`);
      state.tier = saved.tier;
      showProfile(saved.profile);
      state.step = STEPS.length;
      showStep(false);
      $("setup-status").textContent = `Loaded the profile saved ${where()}.`;
      $("ask").classList.remove("hidden");
      showAccessCode();
    } catch {
      localStorage.removeItem("jobbot.profileId");
      state.profileId = "";
    }
  }
  showWelcome();
}

document.querySelectorAll("nav button").forEach((button) => {
  button.addEventListener("click", () => show(button.dataset.panel));
});

$("use-sample").addEventListener("click", async () => {
  try {
    const profile = await api("/api/v1/demo-profile");
    showProfile(profile);
    await saveProfile(profile);
    state.step = STEPS.length;
    showStep();
  } catch (error) {
    $("setup-status").textContent = error.message;
  }
});

$("resume-file").addEventListener("change", async (event) => {
  const file = event.target.files && event.target.files[0];
  if (!file) return;
  const body = new FormData();
  body.append("file", file);
  try {
    const parsed = await api("/api/v1/parse", { method: "POST", body });
    renderRoles(parsed.roles || []);
    const draft = parsed.draft_profile;
    $("full-name").value = draft.identity.full_name || "";
    $("bullets").value = (parsed.suggestions || []).slice(0, 12).join("\n");
    $("setup-status").textContent = "Your upload is a draft. Check each answer, then save. Unchecked text is not a fact.";
    restartWizard();
  } catch (error) {
    $("setup-status").textContent = error.message;
  }
});

$("wizard-next").addEventListener("click", () => {
  keepStep();
  state.step += 1;
  showStep();
});

$("wizard-back").addEventListener("click", () => {
  keepStep();
  state.step = Math.max(0, state.step - 1);
  showStep();
});

for (const step of STEPS) {
  // An edit under Show every field shows up in the question that asks for it.
  $(step.field).addEventListener("input", () => {
    if (STEPS[state.step] && STEPS[state.step].field === step.field) {
      wizardBox().value = $(step.field).value;
    }
  });
}

$("wizard-input").addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    $("wizard-next").click();
  }
});

$("save-profile").addEventListener("click", async () => {
  keepStep();
  try {
    let base = null;
    if (state.profileId) {
      base = (await api(`/api/v1/profiles/${state.profileId}`)).profile;
    }
    await saveProfile(profileFromForm(base));
  } catch (error) {
    $("setup-status").textContent = error.message;
  }
});

$("score-jobs").addEventListener("click", scoreSampleJobs);

$("generate").addEventListener("click", async () => {
  if (!state.profileId) {
    $("decision").textContent = "Save a profile first.";
    return;
  }
  const job = formJob();
  if (!job.title || !job.description) {
    $("decision").textContent = "Add a title and a description.";
    return;
  }
  // The local model takes up to a couple of minutes on the M3. A second click would queue
  // a second rewrite behind the first, so the button stays off until this one is back.
  const button = $("generate");
  if (button.disabled) return;
  button.disabled = true;
  const started = Date.now();
  const tick = () => {
    const seconds = Math.round((Date.now() - started) / 1000);
    $("decision").textContent = `Writing from the profile… ${seconds}s. The local model usually takes 30 to 90 seconds.`;
  };
  tick();
  const timer = setInterval(tick, 1000);
  try {
    const packet = await api("/api/v1/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ profile_id: state.profileId, job, options: { use_ollama: true } }),
    });
    renderPacket(packet);
  } catch (error) {
    $("decision").textContent = error.message;
  } finally {
    clearInterval(timer);
    button.disabled = false;
  }
});

$("queue").addEventListener("click", async () => {
  if (!state.profileId) return;
  try {
    if (state.tier !== "premium") {
      $("decision").textContent = "Switch to We apply on the Plan tab before queueing. You apply uses Write the packet.";
      return;
    }
    const result = await api("/api/v1/applications", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ profile_id: state.profileId, job: formJob() }),
    });
    state.applicationId = result.application.id;
    renderPacket(result.packet);
    $("packet-meta").textContent += " · queued for a person";
  } catch (error) {
    $("decision").textContent = error.message;
  }
});

$("download-resume").addEventListener("click", () => {
  if (state.packet) download("resume.md", state.packet.documents.resume_markdown || "");
});
$("download-letter").addEventListener("click", () => {
  if (state.packet) download("cover_letter.md", state.packet.documents.cover_letter_markdown || "");
});

$("download-notes").addEventListener("click", () => {
  if (state.packet) download("notes.md", state.packet.documents.notes_markdown || "");
});
$("download-pdf").addEventListener("click", () => {
  if (state.packet && state.packet.id) {
    window.location = `/api/v1/documents/${state.packet.id}/resume.pdf`;
  }
});

document.querySelectorAll("[data-tier]").forEach((button) => {
  button.addEventListener("click", async () => {
    if (state.profileId) {
      await setTier(button.dataset.tier);
    } else {
      state.tier = button.dataset.tier;
      localStorage.setItem("jobbot.tier", state.tier);
    }
    refreshPlan();
  });
});

$("check-refund").addEventListener("click", async () => {
  if (!state.profileId) return;
  const period = new Date().toISOString().slice(0, 7);
  try {
    const result = await api(`/api/v1/billing/${state.profileId}/${period}`);
    $("refund-result").textContent = result.status === "not_premium"
      ? "The refund guarantee is part of the premium plan (We apply). This plan has no monthly refund."
      : result.refund_due
      ? `Refund due for ${period}. No qualifying job and no submitted application. Money is not moved from here.`
      : `No refund for ${period}. Found ${result.matches_found}, submitted ${result.applications_submitted}.`;
  } catch (error) {
    $("refund-result").textContent = error.message;
  }
});

$("export-profile").addEventListener("click", () => {
  if (!state.profileId) return;
  window.location.href = `/api/v1/profiles/${encodeURIComponent(state.profileId)}/export`;
});

$("delete-profile").addEventListener("click", async () => {
  if (!state.profileId) return;
  await api(`/api/v1/profiles/${state.profileId}`, { method: "DELETE" });
  localStorage.removeItem("jobbot.profileId");
  state.profileId = "";
  state.packet = null;
  $("setup-status").textContent = "Profile deleted from this machine.";
  showAccessCode();
  $("ask").classList.add("hidden");
  $("ask-answer").textContent = "";
  show("setup");
});

const ASK_MODEL_NOTE = "Worded by the local model from these lines:";
const ASK_REJECTED_NOTE = "The model's wording did not pass the fact check, so these are the profile's own lines.";

function showAnswer(result) {
  const box = $("ask-answer");
  box.textContent = "";
  const answer = document.createElement("p");
  answer.textContent = result.generator === "model" ? result.answer : "";
  if (result.generator !== "model") {
    const lines = result.sources || [];
    answer.textContent = lines.length ? "From the profile only:" : result.answer;
  }
  box.append(answer);
  if (result.model_limit_reached) {
    const note = document.createElement("p");
    const usage = result.model_usage || {};
    note.textContent = `You've used today's ${usage.limit} model-worded answers, so these are the profile's own lines. Plain answers have no limit.`;
    box.append(note);
  } else if (result.model_rejected) {
    const note = document.createElement("p");
    note.textContent = ASK_REJECTED_NOTE;
    box.append(note);
  } else if (result.generator === "model") {
    const note = document.createElement("p");
    note.textContent = ASK_MODEL_NOTE;
    box.append(note);
  }
  if ((result.sources || []).length) {
    const list = document.createElement("ul");
    for (const line of result.sources) {
      const item = document.createElement("li");
      item.textContent = line;
      list.append(item);
    }
    box.append(list);
  }
}

$("ask-button").addEventListener("click", async () => {
  const question = $("ask-question").value.trim();
  if (!state.profileId || !question) return;
  $("ask-answer").textContent = "Looking at your profile…";
  try {
    const result = await api("/api/v1/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        profile_id: state.profileId,
        question,
        options: { use_model: $("ask-model").checked },
      }),
    });
    showAnswer(result);
    if (result.model_usage) refreshPlan().catch(() => {});
  } catch (error) {
    $("ask-answer").textContent = error.message;
  }
});

show("setup");
showStep(false);
boot();
