const chatBox = document.getElementById("chat-box");
const chatForm = document.getElementById("chat-form");
const chatInput = document.getElementById("chat-input");
const ticketCard = document.getElementById("ticket-card");
const hdMsg = document.getElementById("hd-msg");
const hdRoleInfo = document.getElementById("hd-role-info");
const authLink = document.getElementById("auth-link");

function showHdMsg(text, isError = false) {
  hdMsg.className = `message ${isError ? "error" : "success"}`;
  hdMsg.textContent = text;
  if (typeof showToast === "function" && text) showToast(text, isError);
}

function appendMessage(text, isUser = false) {
  const div = document.createElement("div");
  div.className = `chat-msg ${isUser ? "chat-user" : "chat-bot"}`;
  div.textContent = text;
  chatBox.appendChild(div);
  chatBox.scrollTop = chatBox.scrollHeight;
}

async function initHelpdeskUser() {
  if (!getToken()) return;
  try {
    const me = await apiFetch("/auth/me");
    hdRoleInfo.textContent = `Asking as: ${me.full_name} (${me.role})`;
    authLink.textContent = "Logout";
    authLink.href = "#";
    authLink.onclick = (e) => {
      e.preventDefault();
      clearToken();
      window.location.reload();
    };
  } catch (err) {
    if (err.status === 401) clearToken();
  }
}

const chatHistory = [];

chatForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const question = chatInput.value.trim();
  if (!question) return;

  appendMessage(question, true);
  chatInput.value = "";
  ticketCard.hidden = true;

  try {
    const data = await apiFetch("/helpdesk/chat", {
      method: "POST",
      body: JSON.stringify({
        question,
        history: chatHistory.slice(-8),
      }),
    });
    appendMessage(data.answer, false);
    chatHistory.push({ role: "user", content: question.slice(0, 1000) });
    chatHistory.push({ role: "assistant", content: String(data.answer || "").slice(0, 1000) });
    if (chatHistory.length > 10) {
      chatHistory.splice(0, chatHistory.length - 10);
    }
    if (data.offer_ticket) {
      document.getElementById("ticket-subject").value = question.slice(0, 120);
      document.getElementById("ticket-message").value = question;
      ticketCard.hidden = false;
    }
  } catch (err) {
    appendMessage(`Error: ${err.message}`, false);
  }
});

document.getElementById("ticket-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await apiFetch("/helpdesk/tickets", {
      method: "POST",
      body: JSON.stringify({
        visitor_email: document.getElementById("ticket-email").value || null,
        subject: document.getElementById("ticket-subject").value,
        message: document.getElementById("ticket-message").value,
      }),
    });
    showHdMsg("Help ticket submitted! An admin will review it shortly.");
    ticketCard.hidden = true;
    e.target.reset();
  } catch (err) {
    showHdMsg(err.message, true);
  }
});

initHelpdeskUser();
