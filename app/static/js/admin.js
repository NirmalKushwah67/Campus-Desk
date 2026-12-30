const adminMsg = document.getElementById("admin-msg");

function showAdminMsg(text, isError = false) {
  adminMsg.className = `message ${isError ? "error" : "success"}`;
  adminMsg.textContent = text;
  adminMsg.scrollIntoView({ behavior: "smooth", block: "nearest" });
  if (typeof showToast === "function" && text) showToast(text, isError);
}

async function checkAdmin() {
  const loginPrompt = document.getElementById("admin-login-prompt");
  const panelBody = document.getElementById("admin-panel-body");

  if (!getToken()) {
    showAdminMsg("Please log in as an admin to use the Admin Dashboard.", true);
    if (loginPrompt) loginPrompt.hidden = false;
    if (panelBody) panelBody.hidden = true;
    return false;
  }
  try {
    const me = await apiFetch("/auth/me");
    if (me.role !== "admin") {
      showAdminMsg(`Access denied: logged in as ${me.role} (admin required).`, true);
      if (loginPrompt) loginPrompt.hidden = false;
      if (panelBody) panelBody.hidden = true;
      return false;
    }
    if (loginPrompt) loginPrompt.hidden = true;
    if (panelBody) panelBody.hidden = false;
    return true;
  } catch (err) {
    showAdminMsg(err.message, true);
    if (loginPrompt) loginPrompt.hidden = false;
    if (panelBody) panelBody.hidden = true;
    return false;
  }
}

async function refreshAll() {
  const [depts, teachers, courses] = await Promise.all([
    apiFetch("/public/departments"),
    apiFetch("/public/teachers"),
    apiFetch("/public/courses"),
  ]);

  populateSelect("teacher-dept", depts, "Select Department", (d) => `${d.code} - ${d.name}`);
  populateSelect("course-dept", depts, "Select Department", (d) => `${d.code} - ${d.name}`);
  populateSelect("course-teacher", teachers, "Select Teacher", (t) => t.full_name);

  renderDepts(depts);
  renderTeachers(teachers);
  renderCourses(courses);

  try {
    const [dashboard, admissions, notices, events, students, fees, complaints, kbDocs, tickets, locations] = await Promise.all([
      apiFetch("/admin/dashboard"),
      apiFetch("/admin/admissions"),
      apiFetch("/public/notices"),
      apiFetch("/public/events"),
      apiFetch("/admin/students"),
      apiFetch("/admin/fees"),
      apiFetch("/admin/complaints"),
      apiFetch("/admin/kb"),
      apiFetch("/admin/tickets"),
      apiFetch("/public/locations"),
    ]);
    renderDashboard(dashboard);
    populateSelect("fee-student", students, "Select Student", (s) => `${s.full_name} (${s.email})`);
    renderAdmissions(admissions);
    renderAdminNotices(notices);
    renderAdminEvents(events);
    renderAdminFees(fees);
    renderAdminComplaints(complaints);
    renderAdminKB(kbDocs);
    renderAdminTickets(tickets);
    renderAdminLocations(locations);
  } catch {
    // Non-admins won't load private records
  }
}

function populateSelect(id, items, placeholder, labelFn) {
  const el = document.getElementById(id);
  const firstOpt = createEl("option", { text: placeholder });
  firstOpt.value = "";
  el.replaceChildren(firstOpt);
  for (const item of items) {
    const opt = createEl("option", { text: labelFn(item) });
    opt.value = item.id;
    el.appendChild(opt);
  }
}

function renderDashboard(dash) {
  const el = document.getElementById("dashboard-summary");
  el.replaceChildren();

  const cards = [
    {
      badge: "ADMISSIONS",
      title: `${dash.admissions.pending} Pending`,
      meta: `Total: ${dash.admissions.total} | Approved: ${dash.admissions.approved} | Rejected: ${dash.admissions.rejected}`,
    },
    {
      badge: "COMPLAINTS",
      title: `${dash.complaints.open} Open`,
      meta: `Total: ${dash.complaints.total} | In Progress: ${dash.complaints.in_progress} | Resolved: ${dash.complaints.resolved}`,
    },
    {
      badge: "EVENTS",
      title: `${dash.events.total_events} Events`,
      meta: `Total Student Sign-ups: ${dash.events.total_registrations}`,
    },
    {
      badge: "UNPAID FEES",
      title: `${dash.unpaid_fees.count} Unpaid`,
      meta: `Total Due: ₹${dash.unpaid_fees.total_amount.toFixed(2)}`,
    },
  ];

  for (const c of cards) {
    const card = createEl("div", { className: "item-card" });
    card.appendChild(createEl("span", { className: "badge", text: c.badge }));
    const h3 = createEl("h3", { text: c.title });
    h3.style.margin = "8px 0 4px";
    card.appendChild(h3);
    const p = createEl("p", { className: "muted", text: c.meta });
    p.style.margin = "0";
    card.appendChild(p);
    el.appendChild(card);
  }
}

function renderDepts(depts) {
  const container = document.getElementById("admin-depts");
  container.replaceChildren();
  for (const d of depts) {
    const badge = createEl("span", { className: "badge" });
    badge.style.marginRight = "8px";
    badge.style.marginBottom = "6px";
    badge.appendChild(document.createTextNode(`${d.code}: ${d.name} `));

    const delLink = createEl("a", { text: "x" });
    delLink.href = "#";
    delLink.style.color = "#dc2626";
    delLink.style.marginLeft = "6px";
    delLink.addEventListener("click", (e) => {
      e.preventDefault();
      deleteDept(d.id);
    });
    badge.appendChild(delLink);
    container.appendChild(badge);
  }
}

function renderTeachers(teachers) {
  const container = document.getElementById("admin-teachers");
  container.replaceChildren();
  for (const t of teachers) {
    const card = createEl("div", { className: "item-card" });
    card.appendChild(createEl("strong", { text: t.full_name }));
    card.appendChild(document.createTextNode(` (${t.designation})`));

    const meta = createEl("p", {
      className: "muted",
      text: `${t.email} | ${t.department_name || "No Dept"}`,
    });
    card.appendChild(meta);

    const editBtn = createEl("button", { className: "btn-secondary", text: "Edit" });
    editBtn.addEventListener("click", () => editTeacher(t));
    card.appendChild(editBtn);

    const delBtn = createEl("button", { className: "btn-danger", text: "Delete" });
    delBtn.addEventListener("click", () => deleteTeacher(t.id));
    card.appendChild(delBtn);

    container.appendChild(card);
  }
}

function renderCourses(courses) {
  const container = document.getElementById("admin-courses");
  container.replaceChildren();
  for (const c of courses) {
    const card = createEl("div", { className: "item-card" });
    card.appendChild(createEl("strong", { text: `${c.code}: ${c.title}` }));

    const meta = createEl("p", {
      className: "muted",
      text: `Sem ${c.semester} | ${c.credits} Credits`,
    });
    card.appendChild(meta);

    const editBtn = createEl("button", { className: "btn-secondary", text: "Edit" });
    editBtn.addEventListener("click", () => editCourse(c));
    card.appendChild(editBtn);

    const delBtn = createEl("button", { className: "btn-danger", text: "Delete" });
    delBtn.addEventListener("click", () => deleteCourse(c.id));
    card.appendChild(delBtn);

    container.appendChild(card);
  }
}

document.getElementById("dept-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await apiFetch("/admin/departments", {
      method: "POST",
      body: JSON.stringify({
        name: document.getElementById("dept-name").value.trim(),
        code: document.getElementById("dept-code").value.trim(),
      }),
    });
    e.target.reset();
    showAdminMsg("Department added.");
    refreshAll();
  } catch (err) {
    showAdminMsg(err.message, true);
  }
});

async function deleteDept(id) {
  try {
    await apiFetch(`/admin/departments/${id}`, { method: "DELETE" });
    showAdminMsg("Department deleted.");
    refreshAll();
  } catch (err) {
    showAdminMsg(err.message, true);
  }
}

function editTeacher(t) {
  document.getElementById("teacher-form-title").textContent = "Edit Teacher";
  document.getElementById("teacher-edit-id").value = t.id;
  document.getElementById("teacher-name").value = t.full_name;
  document.getElementById("teacher-email").value = t.email;
  document.getElementById("teacher-designation").value = t.designation;
  document.getElementById("teacher-qual").value = t.qualification || "";
  document.getElementById("teacher-dept").value = t.department_id || "";
  document.getElementById("teacher-office").value = t.office_room || "";
  document.getElementById("teacher-bio").value = t.bio || "";
  document.getElementById("teacher-cancel").hidden = false;
}

function resetTeacherForm() {
  document.getElementById("teacher-form-title").textContent = "Add Teacher";
  document.getElementById("teacher-edit-id").value = "";
  document.getElementById("teacher-form").reset();
  document.getElementById("teacher-cancel").hidden = true;
}

document.getElementById("teacher-cancel").addEventListener("click", resetTeacherForm);

document.getElementById("teacher-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const editId = document.getElementById("teacher-edit-id").value;
  const payload = {
    full_name: document.getElementById("teacher-name").value.trim(),
    email: document.getElementById("teacher-email").value.trim(),
    designation: document.getElementById("teacher-designation").value.trim(),
    qualification: document.getElementById("teacher-qual").value.trim() || null,
    department_id: document.getElementById("teacher-dept").value
      ? Number(document.getElementById("teacher-dept").value)
      : null,
    office_room: document.getElementById("teacher-office").value.trim() || null,
    bio: document.getElementById("teacher-bio").value.trim() || null,
  };

  try {
    if (editId) {
      await apiFetch(`/admin/teachers/${editId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      showAdminMsg("Teacher updated.");
    } else {
      await apiFetch("/admin/teachers", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      showAdminMsg("Teacher added.");
    }
    resetTeacherForm();
    await refreshAll();
  } catch (err) {
    showAdminMsg(err.message, true);
  }
});

async function deleteTeacher(id) {
  try {
    await apiFetch(`/admin/teachers/${id}`, { method: "DELETE" });
    showAdminMsg("Teacher deleted.");
    refreshAll();
  } catch (err) {
    showAdminMsg(err.message, true);
  }
}

function editCourse(c) {
  document.getElementById("course-form-title").textContent = "Edit Course";
  document.getElementById("course-edit-id").value = c.id;
  document.getElementById("course-title").value = c.title;
  document.getElementById("course-code").value = c.code;
  document.getElementById("course-sem").value = c.semester;
  document.getElementById("course-credits").value = c.credits;
  document.getElementById("course-dept").value = c.department_id || "";
  document.getElementById("course-teacher").value = c.teacher_id || "";
  document.getElementById("course-desc").value = c.description || "";
  document.getElementById("course-cancel").hidden = false;
}

function resetCourseForm() {
  document.getElementById("course-form-title").textContent = "Add Course";
  document.getElementById("course-edit-id").value = "";
  document.getElementById("course-form").reset();
  document.getElementById("course-cancel").hidden = true;
}

document.getElementById("course-cancel").addEventListener("click", resetCourseForm);

document.getElementById("course-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const editId = document.getElementById("course-edit-id").value;
  const payload = {
    title: document.getElementById("course-title").value.trim(),
    code: document.getElementById("course-code").value.trim(),
    semester: Number(document.getElementById("course-sem").value),
    credits: Number(document.getElementById("course-credits").value),
    department_id: document.getElementById("course-dept").value
      ? Number(document.getElementById("course-dept").value)
      : null,
    teacher_id: document.getElementById("course-teacher").value
      ? Number(document.getElementById("course-teacher").value)
      : null,
    description: document.getElementById("course-desc").value.trim() || null,
  };

  try {
    if (editId) {
      await apiFetch(`/admin/courses/${editId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      showAdminMsg("Course updated.");
    } else {
      await apiFetch("/admin/courses", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      showAdminMsg("Course added.");
    }
    resetCourseForm();
    refreshAll();
  } catch (err) {
    showAdminMsg(err.message, true);
  }
});

async function deleteCourse(id) {
  try {
    await apiFetch(`/admin/courses/${id}`, { method: "DELETE" });
    showAdminMsg("Course deleted.");
    refreshAll();
  } catch (err) {
    showAdminMsg(err.message, true);
  }
}

function renderAdmissions(admissions) {
  const container = document.getElementById("admin-admissions");
  container.replaceChildren();
  if (admissions.length === 0) {
    container.appendChild(
      createEl("p", { className: "muted", text: "No admission applications yet." })
    );
    return;
  }

  for (const app of admissions) {
    const card = createEl("div", { className: "item-card" });
    card.appendChild(createEl("span", { className: "badge", text: app.status.toUpperCase() }));

    const title = createEl("h3", { text: app.full_name });
    title.style.margin = "8px 0 4px";
    card.appendChild(title);

    const meta = createEl("p", {
      className: "muted",
      text: `${app.tracking_code} | ${app.email}`,
    });
    meta.style.margin = "0";
    card.appendChild(meta);

    const courseEl = createEl("p", {
      className: "muted",
      text: `Course: ${app.course_title || "General"}`,
    });
    courseEl.style.margin = "4px 0 8px";
    card.appendChild(courseEl);

    const viewBtn = createEl("button", { className: "btn-secondary", text: "View Doc" });
    viewBtn.addEventListener("click", () => viewPrivateDoc(app.id));
    card.appendChild(viewBtn);

    const approveBtn = createEl("button", { className: "btn-primary", text: "Approve" });
    approveBtn.addEventListener("click", () => reviewAdmission(app.id, "approved"));
    card.appendChild(approveBtn);

    const rejectBtn = createEl("button", { className: "btn-danger", text: "Reject" });
    rejectBtn.addEventListener("click", () => reviewAdmission(app.id, "rejected"));
    card.appendChild(rejectBtn);

    container.appendChild(card);
  }
}

async function viewPrivateDoc(id) {
  try {
    const res = await fetch(`/admin/admissions/${id}/document`, {
      headers: { Authorization: `Bearer ${getToken()}` },
    });
    if (!res.ok) throw new Error("Unable to fetch document");
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    window.open(url, "_blank");
  } catch (err) {
    showAdminMsg(err.message, true);
  }
}

async function reviewAdmission(id, decision) {
  const remarks = window.prompt(`Optional remarks for ${decision}:`, "") || null;
  try {
    await apiFetch(`/admin/admissions/${id}/review`, {
      method: "PATCH",
      body: JSON.stringify({ status: decision, admin_remarks: remarks }),
    });
    showAdminMsg(`Application ${decision}.`);
    refreshAll();
  } catch (err) {
    showAdminMsg(err.message, true);
  }
}

function renderAdminNotices(notices) {
  const container = document.getElementById("admin-notices");
  container.replaceChildren();
  for (const n of notices) {
    const card = createEl("div", { className: "item-card" });
    card.appendChild(createEl("span", { className: "badge", text: n.target_role.toUpperCase() }));
    const title = createEl("h3", { text: n.title });
    title.style.margin = "8px 0 4px";
    card.appendChild(title);
    const content = createEl("p", { className: "muted", text: n.content });
    content.style.margin = "0 0 8px";
    card.appendChild(content);
    const delBtn = createEl("button", { className: "btn-danger", text: "Delete" });
    delBtn.addEventListener("click", () => deleteNotice(n.id));
    card.appendChild(delBtn);
    container.appendChild(card);
  }
}

document.getElementById("notice-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await apiFetch("/admin/notices", {
      method: "POST",
      body: JSON.stringify({
        title: document.getElementById("notice-title").value.trim(),
        target_role: document.getElementById("notice-role").value,
        content: document.getElementById("notice-content").value.trim(),
      }),
    });
    e.target.reset();
    showAdminMsg("Notice posted.");
    refreshAll();
  } catch (err) {
    showAdminMsg(err.message, true);
  }
});

async function deleteNotice(id) {
  try {
    await apiFetch(`/admin/notices/${id}`, { method: "DELETE" });
    showAdminMsg("Notice deleted.");
    refreshAll();
  } catch (err) {
    showAdminMsg(err.message, true);
  }
}

function renderAdminEvents(events) {
  const container = document.getElementById("admin-events");
  container.replaceChildren();
  for (const ev of events) {
    const card = createEl("div", { className: "item-card" });
    card.appendChild(createEl("span", { className: "badge", text: ev.kind.toUpperCase() }));
    const title = createEl("h3", { text: ev.title });
    title.style.margin = "8px 0 4px";
    card.appendChild(title);
    const joined = createEl("p", { className: "muted", text: `Joined: ${ev.registration_count}` });
    joined.style.margin = "0 0 8px";
    card.appendChild(joined);
    const delBtn = createEl("button", { className: "btn-danger", text: "Delete" });
    delBtn.addEventListener("click", () => deleteEvent(ev.id));
    card.appendChild(delBtn);
    container.appendChild(card);
  }
}

document.getElementById("event-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await apiFetch("/admin/events", {
      method: "POST",
      body: JSON.stringify({
        title: document.getElementById("event-title").value.trim(),
        kind: document.getElementById("event-kind").value,
        event_date: new Date(document.getElementById("event-date").value).toISOString(),
        location: document.getElementById("event-location").value.trim() || null,
        description: document.getElementById("event-desc").value.trim() || null,
      }),
    });
    e.target.reset();
    showAdminMsg("Event/Activity created.");
    refreshAll();
  } catch (err) {
    showAdminMsg(err.message, true);
  }
});

async function deleteEvent(id) {
  try {
    await apiFetch(`/admin/events/${id}`, { method: "DELETE" });
    showAdminMsg("Event deleted.");
    refreshAll();
  } catch (err) {
    showAdminMsg(err.message, true);
  }
}

function renderAdminFees(fees) {
  const container = document.getElementById("admin-fees");
  container.replaceChildren();
  for (const f of fees) {
    const card = createEl("div", { className: "item-card" });
    card.appendChild(createEl("span", { className: "badge", text: f.status.toUpperCase() }));
    const title = createEl("h3", {
      text: `${f.student_name || "Student"} - ₹${f.amount.toFixed(2)}`,
    });
    title.style.margin = "8px 0 4px";
    card.appendChild(title);
    const meta = createEl("p", {
      className: "muted",
      text: `${f.semester} | ${f.description || ""}`,
    });
    meta.style.margin = "0 0 8px";
    card.appendChild(meta);
    if (f.status === "pending") {
      const paidBtn = createEl("button", { className: "btn-primary", text: "Mark Paid" });
      paidBtn.addEventListener("click", () => markFeePaid(f.id));
      card.appendChild(paidBtn);
    }
    container.appendChild(card);
  }
}

document.getElementById("fee-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await apiFetch("/admin/fees", {
      method: "POST",
      body: JSON.stringify({
        student_id: Number(document.getElementById("fee-student").value),
        semester: document.getElementById("fee-semester").value.trim(),
        amount: Number(document.getElementById("fee-amount").value),
        status: document.getElementById("fee-status").value,
        description: document.getElementById("fee-desc").value.trim() || null,
      }),
    });
    e.target.reset();
    showAdminMsg("Fee record added.");
    refreshAll();
  } catch (err) {
    showAdminMsg(err.message, true);
  }
});

async function markFeePaid(id) {
  try {
    await apiFetch(`/admin/fees/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ status: "paid" }),
    });
    showAdminMsg("Fee marked as paid.");
    refreshAll();
  } catch (err) {
    showAdminMsg(err.message, true);
  }
}

function renderAdminComplaints(complaints) {
  const container = document.getElementById("admin-complaints");
  container.replaceChildren();
  for (const c of complaints) {
    const card = createEl("div", { className: "item-card" });
    card.appendChild(createEl("span", { className: "badge", text: c.status.toUpperCase() }));
    const title = createEl("h3", { text: c.subject });
    title.style.margin = "8px 0 4px";
    card.appendChild(title);
    const by = createEl("p", {
      className: "muted",
      text: `By: ${c.student_name || "Student"}`,
    });
    by.style.margin = "0 0 4px";
    card.appendChild(by);
    const msg = createEl("p", { className: "muted", text: c.message });
    msg.style.margin = "0 0 8px";
    card.appendChild(msg);
    const btn = createEl("button", { className: "btn-primary", text: "Reply & Resolve" });
    btn.addEventListener("click", () => resolveComplaint(c.id));
    card.appendChild(btn);
    container.appendChild(card);
  }
}

async function resolveComplaint(id) {
  const reply = window.prompt("Admin reply:", "Issue resolved.");
  if (reply === null) return;
  try {
    await apiFetch(`/admin/complaints/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ status: "resolved", admin_reply: reply }),
    });
    showAdminMsg("Complaint updated.");
    refreshAll();
  } catch (err) {
    showAdminMsg(err.message, true);
  }
}

function renderAdminKB(docs) {
  const container = document.getElementById("admin-kb");
  container.replaceChildren();
  for (const d of docs) {
    const card = createEl("div", { className: "item-card" });
    card.appendChild(createEl("span", { className: "badge", text: d.category.toUpperCase() }));
    const title = createEl("h3", { text: d.title });
    title.style.margin = "8px 0 4px";
    card.appendChild(title);
    const content = createEl("p", { className: "muted", text: d.content });
    content.style.margin = "0 0 8px";
    card.appendChild(content);
    const delBtn = createEl("button", { className: "btn-danger", text: "Delete" });
    delBtn.addEventListener("click", () => deleteKB(d.id));
    card.appendChild(delBtn);
    container.appendChild(card);
  }
}

document.getElementById("kb-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await apiFetch("/admin/kb", {
      method: "POST",
      body: JSON.stringify({
        title: document.getElementById("kb-title").value.trim(),
        category: document.getElementById("kb-cat").value.trim() || "general",
        content: document.getElementById("kb-content").value.trim(),
        is_public: true,
      }),
    });
    e.target.reset();
    showAdminMsg("Knowledge base entry added.");
    refreshAll();
  } catch (err) {
    showAdminMsg(err.message, true);
  }
});

async function deleteKB(id) {
  try {
    await apiFetch(`/admin/kb/${id}`, { method: "DELETE" });
    showAdminMsg("KB entry deleted.");
    refreshAll();
  } catch (err) {
    showAdminMsg(err.message, true);
  }
}

function renderAdminTickets(tickets) {
  const container = document.getElementById("admin-tickets");
  container.replaceChildren();
  for (const t of tickets) {
    const card = createEl("div", { className: "item-card" });
    card.appendChild(createEl("span", { className: "badge", text: t.status.toUpperCase() }));
    const title = createEl("h3", { text: t.subject });
    title.style.margin = "8px 0 4px";
    card.appendChild(title);
    const who = createEl("p", {
      className: "muted",
      text: t.visitor_email || "Logged-in User",
    });
    who.style.margin = "0 0 4px";
    card.appendChild(who);
    const msg = createEl("p", { className: "muted", text: t.message });
    msg.style.margin = "0 0 8px";
    card.appendChild(msg);
    const btn = createEl("button", { className: "btn-primary", text: "Reply & Resolve" });
    btn.addEventListener("click", () => resolveTicket(t.id));
    card.appendChild(btn);
    container.appendChild(card);
  }
}

async function resolveTicket(id) {
  const reply = window.prompt("Admin reply:", "Answered by admin.");
  if (reply === null) return;
  try {
    await apiFetch(`/admin/tickets/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ status: "resolved", admin_reply: reply }),
    });
    showAdminMsg("Ticket resolved.");
    refreshAll();
  } catch (err) {
    showAdminMsg(err.message, true);
  }
}

function renderAdminLocations(locations) {
  const container = document.getElementById("admin-locations");
  container.replaceChildren();
  for (const loc of locations) {
    const card = createEl("div", { className: "item-card" });
    const title = createEl("h3", { text: loc.name });
    title.style.margin = "0 0 4px";
    card.appendChild(title);

    const meta = createEl("p", {
      className: "muted",
      text: `${loc.building} | ${loc.phone}`,
    });
    meta.style.margin = "0 0 4px";
    card.appendChild(meta);

    const coords = createEl("p", {
      className: "muted",
      text: `Lat: ${loc.latitude}, Lng: ${loc.longitude} | ${loc.hours}`,
    });
    coords.style.margin = "0 0 8px";
    card.appendChild(coords);

    const editBtn = createEl("button", { className: "btn-secondary", text: "Edit" });
    editBtn.addEventListener("click", () => editLocation(loc));
    card.appendChild(editBtn);

    const delBtn = createEl("button", { className: "btn-danger", text: "Delete" });
    delBtn.addEventListener("click", () => deleteLocation(loc.id));
    card.appendChild(delBtn);

    container.appendChild(card);
  }
}

function editLocation(loc) {
  document.getElementById("loc-form-title").textContent = "Edit Campus Map Location";
  document.getElementById("loc-edit-id").value = loc.id;
  document.getElementById("loc-name").value = loc.name;
  document.getElementById("loc-building").value = loc.building;
  document.getElementById("loc-phone").value = loc.phone;
  document.getElementById("loc-hours").value = loc.hours;
  document.getElementById("loc-lat").value = loc.latitude;
  document.getElementById("loc-lng").value = loc.longitude;
  document.getElementById("loc-cancel").hidden = false;
}

function resetLocationForm() {
  document.getElementById("loc-form-title").textContent = "Manage Campus Map Locations";
  document.getElementById("loc-edit-id").value = "";
  document.getElementById("loc-form").reset();
  document.getElementById("loc-cancel").hidden = true;
}

document.getElementById("loc-cancel").addEventListener("click", resetLocationForm);

document.getElementById("loc-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const editId = document.getElementById("loc-edit-id").value;
  const payload = {
    name: document.getElementById("loc-name").value.trim(),
    building: document.getElementById("loc-building").value.trim(),
    phone: document.getElementById("loc-phone").value.trim(),
    hours: document.getElementById("loc-hours").value.trim(),
    latitude: Number(document.getElementById("loc-lat").value),
    longitude: Number(document.getElementById("loc-lng").value),
  };

  try {
    if (editId) {
      await apiFetch(`/admin/locations/${editId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      showAdminMsg("Map location updated.");
    } else {
      await apiFetch("/admin/locations", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      showAdminMsg("Map location added.");
    }
    resetLocationForm();
    refreshAll();
  } catch (err) {
    showAdminMsg(err.message, true);
  }
});

async function deleteLocation(id) {
  try {
    await apiFetch(`/admin/locations/${id}`, { method: "DELETE" });
    showAdminMsg("Map location deleted.");
    refreshAll();
  } catch (err) {
    showAdminMsg(err.message, true);
  }
}

checkAdmin().then((ok) => {
  if (ok) refreshAll();
});
