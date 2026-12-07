// Advisor chat: sends messages to /api/chat and renders the reply without a page reload.
(function () {
  const log = document.getElementById("chatLog");
  const form = document.getElementById("chatForm");
  const input = document.getElementById("chatInput");
  const suggestions = document.getElementById("chatSuggestions");
  if (!form || !log || !input) return;

  function appendMessage(sender, text) {
    const div = document.createElement("div");
    div.className = "chat-msg chat-" + sender;
    const p = document.createElement("p");
    p.textContent = text;
    div.appendChild(p);
    log.appendChild(div);
    log.scrollTop = log.scrollHeight;
    return div;
  }

  async function send(message) {
    if (!message.trim()) return;
    appendMessage("user", message);
    input.value = "";
    if (suggestions) suggestions.style.display = "none";

    const thinking = appendMessage("advisor", "Thinking…");
    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message }),
      });
      const data = await res.json();
      if (!res.ok) {
        thinking.querySelector("p").textContent = data.error || "Something went wrong. Please try again.";
        return;
      }
      thinking.querySelector("p").textContent = data.reply;
    } catch (err) {
      thinking.querySelector("p").textContent =
        "I couldn't reach the server just now. Please check your connection and try again.";
    }
  }

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    send(input.value);
  });

  if (suggestions) {
    suggestions.addEventListener("click", (e) => {
      if (e.target.classList.contains("suggestion-chip")) send(e.target.textContent);
    });
  }

  log.scrollTop = log.scrollHeight;
})();
