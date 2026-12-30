const statusMsg = document.getElementById("status-msg");

function showMsg(text, isError = false) {
  statusMsg.className = `message ${isError ? "error" : "success"}`;
  statusMsg.textContent = text;
  if (typeof showToast === "function" && text) showToast(text, isError);
}

document.getElementById("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const data = await apiFetch("/auth/login", {
      method: "POST",
      body: JSON.stringify({
        email: document.getElementById("login-email").value,
        password: document.getElementById("login-password").value,
      }),
    });
    setToken(data.access_token);
    const me = await apiFetch("/auth/me");
    showMsg(`Welcome ${me.full_name}! Redirecting...`);
    if (me.role === "admin") {
      window.location.href = "/admin";
    } else if (me.role === "student") {
      window.location.href = "/student";
    } else if (me.role === "teacher") {
      window.location.href = "/teacher";
    } else {
      window.location.href = "/";
    }
  } catch (err) {
    showMsg(err.message, true);
  }
});

document.getElementById("register-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await apiFetch("/auth/register", {
      method: "POST",
      body: JSON.stringify({
        full_name: document.getElementById("reg-name").value,
        email: document.getElementById("reg-email").value,
        password: document.getElementById("reg-password").value,
      }),
    });
    showMsg("Registration successful! You can now log in above.");
    e.target.reset();
  } catch (err) {
    showMsg(err.message, true);
  }
});
