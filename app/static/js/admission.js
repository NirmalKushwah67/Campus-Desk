const admMsg = document.getElementById("admission-msg");
const statusResult = document.getElementById("status-result");

function showAdmissionMsg(text, isError = false) {
  admMsg.className = `message ${isError ? "error" : "success"}`;
  admMsg.textContent = text;
  if (typeof showToast === "function" && text) showToast(text, isError);
}

async function loadCoursesForAdmission() {
  const courses = await apiFetch("/public/courses");
  const select = document.getElementById("adm-course");
  for (const c of courses) {
    const opt = createEl("option", { text: `${c.code} - ${c.title}` });
    opt.value = c.id;
    select.appendChild(opt);
  }
}

document.getElementById("admission-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fileInput = document.getElementById("adm-doc");
  if (!fileInput.files.length) {
    showAdmissionMsg("Please select a PDF or image document.", true);
    return;
  }
  const file = fileInput.files[0];
  if (file.size > 2 * 1024 * 1024) {
    showAdmissionMsg("File size must be 2 MB or less.", true);
    return;
  }

  const formData = new FormData();
  formData.append("full_name", document.getElementById("adm-name").value.trim());
  formData.append("email", document.getElementById("adm-email").value.trim());
  formData.append("phone", document.getElementById("adm-phone").value.trim());
  const courseId = document.getElementById("adm-course").value;
  if (courseId) formData.append("course_id", courseId);
  const statement = document.getElementById("adm-statement").value.trim();
  if (statement) formData.append("statement", statement);
  formData.append("document", file);

  try {
    const res = await fetch("/admissions/apply", { method: "POST", body: formData });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(formatErrorDetail(data.detail, "Submission failed"));

    showAdmissionMsg(
      `Application submitted! Save your Tracking Code: ${data.tracking_code}`
    );
    document.getElementById("chk-code").value = data.tracking_code;
    document.getElementById("chk-email").value = data.email;
    e.target.reset();
  } catch (err) {
    showAdmissionMsg(err.message, true);
  }
});

document.getElementById("status-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const code = document.getElementById("chk-code").value.trim();
  const email = document.getElementById("chk-email").value.trim();

  statusResult.replaceChildren();
  try {
    const params = new URLSearchParams({ tracking_code: code, email });
    const data = await apiFetch(`/admissions/status?${params.toString()}`);

    const card = createEl("div", { className: "item-card" });
    card.appendChild(createEl("span", { className: "badge", text: data.status.toUpperCase() }));

    const title = createEl("h3", { text: `${data.full_name} (${data.tracking_code})` });
    title.style.margin = "8px 0 4px";
    card.appendChild(title);

    const courseEl = createEl("p", {
      className: "muted",
      text: `Course: ${data.course_title || "General"}`,
    });
    courseEl.style.margin = "0";
    card.appendChild(courseEl);

    const remarksEl = createEl("p", {
      className: "muted",
      text: `Remarks: ${data.admin_remarks || "None yet"}`,
    });
    remarksEl.style.margin = "4px 0 0";
    card.appendChild(remarksEl);

    statusResult.appendChild(card);
  } catch (err) {
    statusResult.appendChild(createEl("div", { className: "message error", text: err.message }));
  }
});

loadCoursesForAdmission();
