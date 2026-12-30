const teacherMsg = document.getElementById("teacher-msg");
const authLink = document.getElementById("auth-link");

function showTeacherMsg(text, isError = false) {
  teacherMsg.className = `message ${isError ? "error" : "success"}`;
  teacherMsg.textContent = text;
  if (typeof showToast === "function" && text) showToast(text, isError);
}

async function initTeacher() {
  if (!getToken()) {
    showTeacherMsg("Please log in as a teacher to view your meetings.", true);
    return false;
  }
  try {
    const me = await apiFetch("/auth/me");
    if (me.role !== "teacher") {
      showTeacherMsg(`Logged in as ${me.role}. Teacher role required.`, true);
      return false;
    }
    authLink.textContent = "Logout";
    authLink.href = "#";
    authLink.addEventListener("click", (e) => {
      e.preventDefault();
      clearToken();
      window.location.href = "/login";
    });
    return true;
  } catch (err) {
    showTeacherMsg(err.message, true);
    return false;
  }
}

async function loadTeacherMeetings() {
  const meetings = await apiFetch("/teacher/meetings");
  const container = document.getElementById("teacher-meetings");
  container.replaceChildren();
  if (!meetings.length) {
    container.appendChild(createEl("p", { className: "muted", text: "No student meetings booked yet." }));
    return;
  }

  for (const m of meetings) {
    const card = createEl("div", { className: "item-card" });
    card.appendChild(createEl("span", { className: "badge", text: m.status.toUpperCase() }));

    const title = createEl("h3", { text: m.student_name || "Student" });
    title.style.margin = "8px 0 4px";
    card.appendChild(title);

    const topic = createEl("p", { className: "muted", text: m.topic });
    topic.style.margin = "0";
    card.appendChild(topic);

    const slot = createEl("p", {
      className: "muted",
      text: new Date(m.slot_time).toLocaleString(),
    });
    slot.style.margin = "4px 0 8px";
    card.appendChild(slot);

    if (m.status === "booked") {
      const completeBtn = createEl("button", { className: "btn-primary", text: "Mark Completed" });
      completeBtn.addEventListener("click", () => updateMeeting(m.id, "completed"));
      card.appendChild(completeBtn);

      const cancelBtn = createEl("button", { className: "btn-danger", text: "Cancel" });
      cancelBtn.addEventListener("click", () => updateMeeting(m.id, "cancelled"));
      card.appendChild(cancelBtn);
    }

    container.appendChild(card);
  }
}

async function updateMeeting(id, status) {
  try {
    await apiFetch(`/teacher/meetings/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
    showTeacherMsg(`Meeting marked as ${status}.`);
    loadTeacherMeetings();
  } catch (err) {
    showTeacherMsg(err.message, true);
  }
}

initTeacher().then((ok) => {
  if (ok) loadTeacherMeetings();
});
