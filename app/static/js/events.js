const eventsMsg = document.getElementById("events-msg");
const noticesList = document.getElementById("notices-list");
const eventsList = document.getElementById("events-list");
const authLink = document.getElementById("auth-link");

let currentRole = "visitor";

function showEventsMsg(text, isError = false) {
  eventsMsg.className = `message ${isError ? "error" : "success"}`;
  eventsMsg.textContent = text;
  if (typeof showToast === "function" && text) showToast(text, isError);
}

async function initUser() {
  if (!getToken()) return;
  try {
    const me = await apiFetch("/auth/me");
    currentRole = me.role;
    authLink.textContent = "Logout";
    authLink.href = "#";
    authLink.addEventListener("click", (e) => {
      e.preventDefault();
      clearToken();
      window.location.reload();
    });
  } catch (err) {
    if (err.status === 401) clearToken();
  }
}

async function loadNoticesAndEvents() {
  const [notices, events] = await Promise.all([
    apiFetch("/public/notices"),
    apiFetch("/public/events"),
  ]);

  noticesList.replaceChildren();
  if (notices.length === 0) {
    noticesList.appendChild(createEl("p", { className: "muted", text: "No notices posted." }));
  } else {
    for (const n of notices) {
      const card = createEl("div", { className: "item-card" });
      card.appendChild(createEl("span", { className: "badge", text: n.target_role.toUpperCase() }));
      const title = createEl("h3", { text: n.title });
      title.style.margin = "8px 0 4px";
      card.appendChild(title);
      const content = createEl("p", { className: "muted", text: n.content });
      content.style.margin = "0";
      card.appendChild(content);
      noticesList.appendChild(card);
    }
  }

  eventsList.replaceChildren();
  if (events.length === 0) {
    eventsList.appendChild(
      createEl("p", { className: "muted", text: "No upcoming events or activities." })
    );
    return;
  }

  for (const ev of events) {
    const card = createEl("div", { className: "item-card" });
    card.appendChild(createEl("span", { className: "badge", text: ev.kind.toUpperCase() }));

    const title = createEl("h3", { text: ev.title });
    title.style.margin = "8px 0 4px";
    card.appendChild(title);

    const desc = createEl("p", { className: "muted", text: ev.description || "" });
    desc.style.margin = "0 0 6px";
    card.appendChild(desc);

    const dateEl = createEl("p", {
      className: "muted",
      text: `When: ${new Date(ev.event_date).toLocaleString()}`,
    });
    dateEl.style.margin = "0";
    card.appendChild(dateEl);

    const locEl = createEl("p", {
      className: "muted",
      text: `Where: ${ev.location || "TBA"} | Joined: ${ev.registration_count}`,
    });
    locEl.style.margin = "4px 0 8px";
    card.appendChild(locEl);

    if (currentRole === "student") {
      if (ev.is_registered) {
        card.appendChild(createEl("span", { className: "badge", text: "Signed Up" }));
      } else if (new Date(ev.event_date) <= new Date()) {
        card.appendChild(createEl("span", { className: "badge", text: "Past Event" }));
      } else {
        const btn = createEl("button", { className: "btn-primary", text: "Sign Up" });
        btn.addEventListener("click", () => signupEvent(ev.id));
        card.appendChild(btn);
      }
    }

    eventsList.appendChild(card);
  }
}

async function signupEvent(eventId) {
  try {
    await apiFetch(`/student/events/${eventId}/signup`, { method: "POST" });
    showEventsMsg("Successfully signed up!");
    loadNoticesAndEvents();
  } catch (err) {
    showEventsMsg(err.message, true);
  }
}

initUser().then(loadNoticesAndEvents);
