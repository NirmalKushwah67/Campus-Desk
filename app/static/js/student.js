const studentMsg = document.getElementById("student-msg");
const authLink = document.getElementById("auth-link");

function showStudentMsg(text, isError = false) {
  studentMsg.className = `message ${isError ? "error" : "success"}`;
  studentMsg.textContent = text;
  if (typeof showToast === "function" && text) showToast(text, isError);
}

async function initStudent() {
  if (!getToken()) {
    showStudentMsg("Please log in as a student to view your portal.", true);
    return false;
  }
  try {
    const me = await apiFetch("/auth/me");
    if (me.role !== "student") {
      showStudentMsg(`Logged in as ${me.role}. Student role required.`, true);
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
    showStudentMsg(err.message, true);
    return false;
  }
}

async function loadStudentPortal() {
  const [teachers, fees, meetings, complaints] = await Promise.all([
    apiFetch("/public/teachers"),
    apiFetch("/student/fees"),
    apiFetch("/student/meetings"),
    apiFetch("/student/complaints"),
  ]);

  const teacherSelect = document.getElementById("meeting-teacher");
  const placeholder = createEl("option", { text: "Select Teacher" });
  placeholder.value = "";
  teacherSelect.replaceChildren(placeholder);
  for (const t of teachers) {
    const opt = createEl("option", { text: `${t.full_name} (${t.designation})` });
    opt.value = t.id;
    teacherSelect.appendChild(opt);
  }

  const feesContainer = document.getElementById("student-fees");
  feesContainer.replaceChildren();
  if (!fees.length) {
    feesContainer.appendChild(createEl("p", { className: "muted", text: "No fee records found." }));
  } else {
    for (const f of fees) {
      const card = createEl("div", { className: "item-card" });
      card.appendChild(createEl("span", { className: "badge", text: f.status.toUpperCase() }));
      const title = createEl("h3", { text: `${f.semester} - ₹${f.amount.toFixed(2)}` });
      title.style.margin = "8px 0 4px";
      card.appendChild(title);
      const desc = createEl("p", { className: "muted", text: f.description || "Tuition / Campus Fee" });
      desc.style.margin = "0";
      card.appendChild(desc);
      const due = createEl("p", { className: "muted", text: `Due: ${f.due_date || "N/A"}` });
      due.style.margin = "4px 0 0";
      card.appendChild(due);
      feesContainer.appendChild(card);
    }
  }

  const meetingsContainer = document.getElementById("student-meetings");
  meetingsContainer.replaceChildren();
  if (!meetings.length) {
    meetingsContainer.appendChild(
      createEl("p", { className: "muted", text: "No meetings booked yet." })
    );
  } else {
    for (const m of meetings) {
      const card = createEl("div", { className: "item-card" });
      card.appendChild(createEl("span", { className: "badge", text: m.status.toUpperCase() }));
      const title = createEl("h3", { text: m.teacher_name || "Teacher" });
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
        const cancelBtn = createEl("button", { className: "btn-danger", text: "Cancel" });
        cancelBtn.addEventListener("click", () => cancelMeeting(m.id));
        card.appendChild(cancelBtn);
      }
      meetingsContainer.appendChild(card);
    }
  }

  const complaintsContainer = document.getElementById("student-complaints");
  complaintsContainer.replaceChildren();
  if (!complaints.length) {
    complaintsContainer.appendChild(
      createEl("p", { className: "muted", text: "No complaints submitted." })
    );
  } else {
    for (const c of complaints) {
      const card = createEl("div", { className: "item-card" });
      card.appendChild(createEl("span", { className: "badge", text: c.status.toUpperCase() }));
      const title = createEl("h3", { text: c.subject });
      title.style.margin = "8px 0 4px";
      card.appendChild(title);
      const msg = createEl("p", { className: "muted", text: c.message });
      msg.style.margin = "0 0 6px";
      card.appendChild(msg);
      const reply = createEl("p", {
        className: "muted",
        text: `Admin Reply: ${c.admin_reply || "Pending"}`,
      });
      reply.style.margin = "0";
      card.appendChild(reply);
      complaintsContainer.appendChild(card);
    }
  }
}

document.getElementById("meeting-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await apiFetch("/student/meetings", {
      method: "POST",
      body: JSON.stringify({
        teacher_id: Number(document.getElementById("meeting-teacher").value),
        slot_time: new Date(document.getElementById("meeting-slot").value).toISOString(),
        topic: document.getElementById("meeting-topic").value.trim(),
      }),
    });
    e.target.reset();
    showStudentMsg("Meeting booked!");
    loadStudentPortal();
  } catch (err) {
    showStudentMsg(err.message, true);
  }
});

async function cancelMeeting(id) {
  try {
    await apiFetch(`/student/meetings/${id}/cancel`, { method: "PATCH" });
    showStudentMsg("Meeting cancelled.");
    loadStudentPortal();
  } catch (err) {
    showStudentMsg(err.message, true);
  }
}

document.getElementById("complaint-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await apiFetch("/student/complaints", {
      method: "POST",
      body: JSON.stringify({
        subject: document.getElementById("complaint-subject").value.trim(),
        message: document.getElementById("complaint-message").value.trim(),
      }),
    });
    e.target.reset();
    showStudentMsg("Complaint submitted.");
    loadStudentPortal();
  } catch (err) {
    showStudentMsg(err.message, true);
  }
});

initStudent().then((ok) => {
  if (ok) loadStudentPortal();
});
