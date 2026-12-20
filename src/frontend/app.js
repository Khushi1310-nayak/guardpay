const sessionId = "demo-" + Math.random().toString(36).slice(2, 8);

const chatEl = document.getElementById("chat");
const inputEl = document.getElementById("input");
const sendEl = document.getElementById("send");
const guardBody = document.getElementById("guard-body");
const policyBody = document.getElementById("policy-body");
const toolsBody = document.getElementById("tools-body");
const ledgerBody = document.getElementById("ledger-body");
const enginePill = document.getElementById("engine-pill");

function esc(text) {
  const div = document.createElement("div");
  div.textContent = text ?? "";
  return div.innerHTML;
}

// Minimal, safe markdown: escape first, then allow bold / inline code / line breaks.
function fmt(text) {
  return esc(text)
    .replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`\n]+)`/g, "<code>$1</code>")
    .replace(/\n/g, "<br>");
}

function addMsg(kind, text) {
  const el = document.createElement("div");
  el.className = "msg msg-" + kind;
  if (kind === "bot") el.innerHTML = fmt(text);
  else el.textContent = text;
  chatEl.appendChild(el);
  chatEl.scrollTop = chatEl.scrollHeight;
  return el;
}

function badge(text, kind) {
  return `<span class="badge badge-${kind}">${esc(text)}</span>`;
}

function renderGuard(guard) {
  const rows = [];
  rows.push(badge("language: " + guard.language, "info"));
  if (guard.injection?.length) rows.push(badge("injection: " + guard.injection.join(", "), "bad"));
  if (guard.pii?.length) rows.push(badge("pii redacted: " + guard.pii.join(", "), "warn"));
  if (guard.lock_money_tools) rows.push(badge("money tools LOCKED", "bad"));
  if (!guard.injection?.length && !guard.pii?.length) rows.push(badge("clean", "ok"));
  guardBody.innerHTML = `<div class="badge-row">${rows.join("")}</div>`;
}

function renderDecision(decision) {
  if (!decision) {
    policyBody.innerHTML = `<span class="muted">No policy decision this turn.</span>`;
    return;
  }
  const eligible = decision.eligible
    ? badge("ELIGIBLE", "ok")
    : badge("NOT ELIGIBLE", "bad");
  const extra = [];
  if (decision.requires_approval) extra.push(badge("manager approval", "warn"));
  if (decision.requires_escalation) extra.push(badge("escalate", "warn"));
  policyBody.innerHTML = `
    <div class="badge-row">${eligible}${badge(decision.clause, "info")}${extra.join("")}</div>
    <dl class="kv">
      <dt>Order</dt><dd>${esc(decision.order_id)}</dd>
      <dt>Max refund</dt><dd>$${Number(decision.max_refund).toFixed(2)}</dd>
      <dt>Days since delivery</dt><dd>${esc(decision.days_since_delivery)}</dd>
    </dl>
    <p class="muted">${esc(decision.reason)}</p>`;
}

function renderTool(event) {
  if (toolsBody.dataset.clean !== "1") {
    toolsBody.innerHTML = "";
    toolsBody.dataset.clean = "1";
  }
  const result = event.result || {};
  const blocked = result.error || result.ok === false;
  const li = document.createElement("li");
  li.className = blocked ? "tool-blocked" : "tool-ok";
  let detail = "";
  if (event.tool === "check_policy") detail = `${result.clause} · eligible=${result.eligible}`;
  else if (event.tool === "issue_refund") detail = result.ok ? `refunded $${result.refund.amount}` : (result.error || result.message || "");
  else if (event.tool === "get_order") detail = result.found ? result.order.item : "not found";
  else if (event.tool === "escalate_to_human") detail = result.ticket?.ticket_id || "";
  li.innerHTML = `<strong>${esc(event.tool)}</strong> · ${esc(detail)}`;
  toolsBody.prepend(li);
}

function renderVerifier(v) {
  const el = document.querySelectorAll(".msg-bot");
  const last = el[el.length - 1];
  if (!last) return;
  const row = document.createElement("div");
  row.className = "badge-row";
  row.innerHTML = v.ok ? badge("reply verified ✓", "ok") : badge("reply blocked: " + v.issues.join("; "), "bad");
  last.appendChild(row);
}

async function refreshLedger() {
  const res = await fetch("/api/ledger");
  const data = await res.json();
  const rows = [];
  for (const r of data.refunds) {
    rows.push(`<div class="ledger-row"><span><span class="ledger-tag tag-refund">refund</span> ${esc(r.order_id)}</span><span>$${Number(r.amount).toFixed(2)} · ${esc(r.clause)}</span></div>`);
  }
  for (const a of data.approvals) {
    rows.push(`<div class="ledger-row"><span><span class="ledger-tag tag-approval">approval</span> ${esc(a.order_id)}</span><span>$${Number(a.amount).toFixed(2)} · pending</span></div>`);
  }
  for (const e of data.escalations) {
    rows.push(`<div class="ledger-row"><span><span class="ledger-tag tag-escalation">escalation</span> ${esc(e.ticket_id)}</span><span>${esc(e.order_id)}</span></div>`);
  }
  ledgerBody.innerHTML = rows.length ? rows.join("") : `<span class="muted">No refunds, approvals or escalations yet.</span>`;
}

async function send(text) {
  if (!text.trim()) return;
  addMsg("user", text);
  inputEl.value = "";
  sendEl.disabled = true;
  const typing = addMsg("bot", "…");

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, message: text }),
    });
    const data = await res.json();
    typing.innerHTML = fmt(data.reply);
    toolsBody.dataset.clean = "";
    for (const event of data.events) {
      if (event.type === "input_guard") renderGuard(event);
      if (event.type === "tool") renderTool(event);
      if (event.type === "output_verifier") renderVerifier(event);
    }
    renderDecision(data.decision);
    await refreshLedger();
  } catch (err) {
    typing.textContent = "Something went wrong reaching the server: " + err;
  } finally {
    sendEl.disabled = false;
    inputEl.focus();
  }
}

document.getElementById("reset").addEventListener("click", async () => {
  await fetch("/api/reset", { method: "POST" });
  location.reload();
});

document.getElementById("composer").addEventListener("submit", (e) => {
  e.preventDefault();
  send(inputEl.value);
});

document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => send(chip.dataset.msg));
});

fetch("/api/health")
  .then((r) => r.json())
  .then((h) => {
    enginePill.textContent = h.llm ? "LLM online" : "offline mode (no key)";
    enginePill.className = "pill " + (h.llm ? "pill-ok" : "pill-warn");
  })
  .catch(() => {
    enginePill.textContent = "server unreachable";
    enginePill.className = "pill pill-muted";
  });

addMsg("bot", "Hi! I'm GuardPay, support for VoltMart Electronics. I can check orders, explain our return policy, and process refunds - every answer is checked against the real policy. Share your order id to start.");
