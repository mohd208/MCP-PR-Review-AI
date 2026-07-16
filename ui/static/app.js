const ICONS = { info: "•", action: "\u{1F527}", success: "✅", warning: "⚠️", error: "❌" };

function scopeKey(ev) {
  if (ev.repo && ev.pr_number) return `${ev.repo} #${ev.pr_number}`;
  if (ev.repo) return `${ev.repo}`;
  return "agent";
}

function fmtTime(iso) {
  const d = new Date(iso);
  return d.toLocaleTimeString([], { hour12: false });
}

function render(events) {
  const groupsEl = document.getElementById("groups");
  const status = document.getElementById("status");

  if (!events.length) {
    groupsEl.innerHTML = '<div class="empty">No events yet. Waiting for the agent to poll GitHub…</div>';
    return;
  }

  // group, preserving last-active order (most recently touched group first)
  const order = [];
  const groups = {};
  for (const ev of events) {
    const key = scopeKey(ev);
    if (!groups[key]) {
      groups[key] = [];
      order.push(key);
    }
    groups[key].push(ev);
  }
  order.reverse(); // most recently touched first, since events[] is chronological

  const openState = {};
  groupsEl.querySelectorAll("details.group").forEach((d) => (openState[d.dataset.key] = d.open));

  groupsEl.innerHTML = order
    .map((key, idx) => {
      const evs = groups[key];
      const last = evs[evs.length - 1];
      const isOpen = key in openState ? openState[key] : idx === 0;
      const rows = evs
        .map(
          (ev) => `
        <div class="ev level-${ev.level}">
          <span class="time">${fmtTime(ev.ts)}</span>
          <span class="icon">${ICONS[ev.level] || "•"}</span>
          <span class="msg">${escapeHtml(ev.message)}</span>
        </div>`
        )
        .join("");
      return `
      <details class="group" data-key="${escapeHtml(key)}" ${isOpen ? "open" : ""}>
        <summary><span>${escapeHtml(key)}</span><span class="meta">${evs.length} events · last: ${fmtTime(last.ts)}</span></summary>
        <div class="events">${rows}</div>
      </details>`;
    })
    .join("");

  status.textContent = `live · ${events.length} events`;
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

async function poll() {
  try {
    const res = await fetch("/api/events?limit=1000");
    const events = await res.json();
    render(events);
  } catch (e) {
    document.getElementById("status").textContent = "disconnected, retrying…";
  } finally {
    setTimeout(poll, 3000);
  }
}

poll();
