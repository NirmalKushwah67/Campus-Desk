const searchInput = document.getElementById("search-input");
const deptFilter = document.getElementById("dept-filter");
const searchBtn = document.getElementById("search-btn");
const coursesList = document.getElementById("courses-list");
const userStatus = document.getElementById("user-status");
const authLink = document.getElementById("auth-link");

async function loadUserStatus() {
  if (!getToken()) return;
  try {
    const me = await apiFetch("/auth/me");
    userStatus.textContent = `Logged in as: ${me.full_name} (${me.role})`;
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

async function loadDepartments() {
  const departments = await apiFetch("/public/departments");
  for (const dept of departments) {
    const opt = createEl("option", { text: `${dept.code} - ${dept.name}` });
    opt.value = dept.id;
    deptFilter.appendChild(opt);
  }
}

async function loadDirectory() {
  const params = new URLSearchParams();
  if (searchInput.value.trim()) params.set("q", searchInput.value.trim());
  if (deptFilter.value) params.set("department_id", deptFilter.value);

  const query = params.toString() ? `?${params.toString()}` : "";
  const courses = await apiFetch(`/public/courses${query}`);
  renderCourses(courses);
}

function renderCourses(courses) {
  coursesList.replaceChildren();
  if (courses.length === 0) {
    coursesList.appendChild(createEl("p", { className: "muted", text: "No courses found." }));
    return;
  }

  for (const course of courses) {
    const card = createEl("div", { className: "item-card" });
    card.appendChild(createEl("span", { className: "badge", text: course.code }));

    const title = createEl("h3", { text: course.title });
    title.style.margin = "8px 0 4px";
    card.appendChild(title);

    const desc = createEl("p", {
      className: "muted",
      text: course.description || "No description",
    });
    desc.style.margin = "0 0 8px";
    card.appendChild(desc);

    const meta = createEl("p", {
      className: "muted",
      text: `Dept: ${course.department_name || "General"} | Sem ${course.semester} | ${course.credits} Credits`,
    });
    meta.style.margin = "0";
    card.appendChild(meta);

    coursesList.appendChild(card);
  }
}

searchBtn.addEventListener("click", loadDirectory);
deptFilter.addEventListener("change", loadDirectory);
searchInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") loadDirectory();
});

loadUserStatus();
loadDepartments().then(loadDirectory);
