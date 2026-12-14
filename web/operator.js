// Operator page. The token lives in this variable only, never in storage.
const $ = (id) => document.getElementById(id);

function headers(extra = {}) {
  const token = $("token").value.trim();
  return token ? { ...extra, "x-jobbot-token": token } : extra;
}

async function api(path, options = {}) {
  const response = await fetch(path, { ...options, headers: headers(options.headers || {}) });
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

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function link(href, text) {
  const node = el("a", text);
  node.href = href;
  node.className = "button-link";
  return node;
}

function queueCard(row) {
  const card = el("article", undefined, "queue-card");
  card.dataset.applicationId = row.id;
  card.append(el("h3", `${row.title || "Untitled job"} at ${row.company || "unknown company"}`));
  card.append(el("p", `${row.profile_name || "Unnamed profile"} · ${row.decision_status || "no status"} · queued ${row.created_at}`, "status"));
  if (row.url) {
    card.append(link(row.url, "Open the job posting"));
  }
  if (row.document_id) {
    const files = el("div", undefined, "row");
    files.append(link(`/api/v1/documents/${encodeURIComponent(row.document_id)}/resume.pdf`, "Resume PDF"));
    files.append(link(`/api/v1/documents/${encodeURIComponent(row.document_id)}/cover-letter.pdf`, "Letter PDF"));
    card.append(files);
  }
  const label = el("label", "Confirmation you saw");
  const note = el("input");
  note.placeholder = "Thank-you page, confirmation number";
  label.append(note);
  card.append(label);
  const button = el("button", "Record confirmation");
  button.type = "button";
  const result = el("p", "", "status");
  button.addEventListener("click", async () => {
    if (note.value.trim().length < 3) {
      result.textContent = "Write what the confirmation said. Record it only after you see it.";
      return;
    }
    button.disabled = true;
    try {
      const body = await api(`/api/v1/applications/${encodeURIComponent(row.id)}/confirm`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ note: note.value.trim() }),
      });
      result.textContent = `Recorded as ${body.application.status}. The confirmation file is written.`;
      note.disabled = true;
    } catch (error) {
      result.textContent = error.message;
      button.disabled = false;
    }
  });
  card.append(button, result);
  return card;
}

async function loadQueue() {
  $("queue-status").textContent = "Loading…";
  $("queue-rows").replaceChildren();
  try {
    const body = await api("/api/v1/operator/queue");
    $("capacity").textContent = `${body.period}: ${body.used} of ${body.capacity} premium packets used, ${body.applied_this_period} submitted.`;
    $("queue-rows").replaceChildren(...body.package_ready.map(queueCard));
    $("queue-status").textContent = body.package_ready.length
      ? `${body.package_ready.length} waiting, oldest first.`
      : "Nothing is waiting.";
  } catch (error) {
    $("queue-status").textContent = error.message;
  }
}

function refundCard(row) {
  const card = el("article", undefined, "queue-card");
  card.append(el("h3", row.profile_name || "Unnamed profile"));
  const words = { due: "Refund due", issued: "Refund recorded", not_due: "No refund" };
  const paid = row.paid ? "Payment recorded." : "No payment recorded.";
  card.append(el("p", `${words[row.status] || row.status}. Jobs found ${row.matches_found}, submitted ${row.applications_submitted}. ${paid}`, "status"));
  card.append(el("p", `Profile ${row.profile_id}`, "status"));
  if (row.note) {
    card.append(el("p", row.note, "status"));
  }
  return card;
}

async function loadRefunds() {
  const period = $("period").value;
  $("refund-rows").replaceChildren();
  if (!/^\d{4}-\d{2}$/.test(period)) {
    $("refund-summary").textContent = "Pick a month.";
    return;
  }
  $("refund-summary").textContent = "Loading…";
  try {
    const body = await api(`/api/v1/operator/refunds/${period}`);
    $("refund-summary").textContent = `${body.due} due in ${body.period}. ${body.rule} Send money from the payment account, then note it.`;
    $("refund-rows").replaceChildren(...body.profiles.map(refundCard));
  } catch (error) {
    $("refund-summary").textContent = error.message;
  }
}

async function recordPayment() {
  const status = $("payment-status");
  const amount = Number($("payment-amount").value);
  if (!$("payment-profile").value.trim() || !/^\d{4}-\d{2}$/.test($("payment-period").value) || $("payment-amount").value === "" || !Number.isFinite(amount)) {
    status.textContent = "Fill in the profile, the month and the amount.";
    return;
  }
  status.textContent = "Saving…";
  try {
    const body = await api("/api/v1/operator/payments", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        profile_id: $("payment-profile").value.trim(),
        period: $("payment-period").value,
        plan: $("payment-plan").value,
        amount,
        note: $("payment-note").value,
      }),
    });
    status.textContent = `Recorded $${body.payment.amount} for ${body.payment.plan} in ${body.payment.period}. This changes no plan and moves no money.`;
  } catch (error) {
    status.textContent = error.message;
  }
}

function jobsPayload(text) {
  const trimmed = text.trim();
  if (trimmed.startsWith("[")) {
    return { jobs: JSON.parse(trimmed) };
  }
  return { csv: text };
}

async function addJobs() {
  const status = $("jobs-status");
  const file = $("jobs-file").files[0];
  const text = file ? await file.text() : $("jobs-text").value;
  if (!text.trim()) {
    status.textContent = "Paste postings or pick a file first.";
    return;
  }
  status.textContent = "Adding…";
  try {
    const body = await api("/api/v1/operator/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(jobsPayload(text)),
    });
    const bad = body.errors.map((item) => `row ${item.row}: ${item.error}`).join("; ");
    status.textContent = `Added ${body.added}, already loaded ${body.duplicates}, ${body.total} in all.${bad ? ` Skipped ${bad}` : ""}`;
  } catch (error) {
    status.textContent = error instanceof SyntaxError ? "That JSON can't be read." : error.message;
  }
}

function matchCard(profileRow, pick) {
  const card = el("article", undefined, "queue-card");
  card.append(el("h3", `${pick.job.title || "Untitled job"} at ${pick.job.company || "unknown company"}`));
  card.append(el("p", `${profileRow.profile_name || "Unnamed profile"} · ${pick.status} · score ${pick.score} · ${pick.reason}`, "status"));
  if (pick.job.url) {
    card.append(link(pick.job.url, "Open the job posting"));
  }
  const button = el("button", "Queue this job");
  button.type = "button";
  const result = el("p", "", "status");
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      await api("/api/v1/applications", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ profile_id: profileRow.profile_id, job: pick.job }),
      });
      result.textContent = "Queued. The packet is in the queue above.";
    } catch (error) {
      result.textContent = error.message;
      button.disabled = false;
    }
  });
  card.append(button, result);
  return card;
}

async function loadMatches() {
  const status = $("matches-status");
  $("match-rows").replaceChildren();
  status.textContent = "Loading…";
  try {
    const body = await api("/api/v1/operator/matches");
    if (!body.jobs_loaded) {
      status.textContent = "No jobs are loaded yet.";
      return;
    }
    if (!body.capacity_left) {
      status.textContent = `Premium capacity for ${body.period} is full.`;
      return;
    }
    const cards = body.profiles.flatMap((row) => row.matches.map((pick) => matchCard(row, pick)));
    status.textContent = cards.length
      ? `${cards.length} matches across ${body.profiles.length} premium profiles, ${body.capacity_left} packets left this month.`
      : "No loaded job suits a premium profile.";
    $("match-rows").replaceChildren(...cards);
  } catch (error) {
    status.textContent = error.message;
  }
}

$("period").value = new Date().toISOString().slice(0, 7);
$("add-jobs").addEventListener("click", addJobs);
$("load-matches").addEventListener("click", loadMatches);
$("payment-period").value = $("period").value;
$("record-payment").addEventListener("click", recordPayment);
$("load-queue").addEventListener("click", loadQueue);
$("load-refunds").addEventListener("click", loadRefunds);
