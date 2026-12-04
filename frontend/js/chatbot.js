/* Floating Learnova AI Assistant Widget Controller */

(() => {
  const SESSION_KEY = "learnova_chat_session";
  const GREETING_DISMISSED_KEY = "learnova_greeting_dismissed";
  const MAX_HISTORY_MESSAGES = 6;
  const MAX_HISTORY_MESSAGE_CHARS = 1000;
  const MAX_ASSISTANT_HISTORY_CHARS = 600;
  const WELCOME_MESSAGE =
    "Hello. I am the Learnova AI Assistant by Codenixia. Ask me about our demo courses, syllabi, prerequisites, or learning paths.";

  let lastFailedPrompt = null;
  let isSending = false;

  function loadSessionState() {
    try {
      const raw = sessionStorage.getItem(SESSION_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed.messages)) {
          return parsed;
        }
      }
    } catch {
      // Ignore corrupt session storage
    }
    return {
      sessionId: null,
      isOpen: false,
      messages: [{ role: "assistant", content: WELCOME_MESSAGE, sources: [] }],
    };
  }

  function saveSessionState(state) {
    try {
      sessionStorage.setItem(SESSION_KEY, JSON.stringify(state));
    } catch {
      // Ignore storage quota issues
    }
  }

  function buildChatHistory(messages) {
    return messages
      .filter((msg) => msg.content !== WELCOME_MESSAGE)
      .slice(-MAX_HISTORY_MESSAGES)
      .map((msg) => {
        const content = Array.from(String(msg.content || "").trim());
        const maxLength =
          msg.role === "assistant"
            ? MAX_ASSISTANT_HISTORY_CHARS
            : MAX_HISTORY_MESSAGE_CHARS;
        return {
          role: msg.role,
          content:
            content.length > maxLength
              ? `${content.slice(0, maxLength - 3).join("")}...`
              : content.join(""),
        };
      });
  }

  function renderMessages(container, state) {
    container.innerHTML = "";
    for (const msg of state.messages) {
      const div = document.createElement("div");
      div.className = `ln-chat-msg ${msg.role === "user" ? "ln-chat-msg-user" : "ln-chat-msg-bot"}`;
      div.textContent = msg.content;
      if (msg.role === "assistant" && Array.isArray(msg.sources) && msg.sources.length > 0) {
        const src = document.createElement("div");
        src.className = "ln-chat-sources";
        src.textContent = `Sources: ${msg.sources.join(", ")}`;
        div.appendChild(src);
      }
      container.appendChild(div);
    }
    container.scrollTop = container.scrollHeight;
  }

  function showTyping(container) {
    const typing = document.createElement("div");
    typing.id = "ln-chat-typing";
    typing.className = "ln-chat-typing";
    typing.textContent = "Learnova AI is thinking...";
    container.appendChild(typing);
    container.scrollTop = container.scrollHeight;
  }

  function removeTyping() {
    const el = document.getElementById("ln-chat-typing");
    if (el) el.remove();
  }

  function showError(container, errorMessage, retryFn) {
    const existing = document.getElementById("ln-chat-error");
    if (existing) existing.remove();

    const box = document.createElement("div");
    box.id = "ln-chat-error";
    box.className = "ln-chat-error";

    const text = document.createElement("span");
    text.textContent = errorMessage;

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn btn-sm btn-outline-danger";
    btn.textContent = "Retry";
    btn.addEventListener("click", () => {
      box.remove();
      retryFn();
    });

    box.appendChild(text);
    box.appendChild(btn);
    container.appendChild(box);
    container.scrollTop = container.scrollHeight;
  }

  async function initChatbotWidget() {
    if (document.getElementById("learnova-chatbot-root")) return;

    const resp = await fetch("/components/chatbot-widget.html");
    if (!resp.ok) return;
    const html = await resp.text();
    const wrapper = document.createElement("div");
    wrapper.innerHTML = html;
    document.body.appendChild(wrapper.firstElementChild);

    const panel = document.getElementById("ln-chat-panel");
    const launcher = document.getElementById("ln-chat-launcher");
    const greeting = document.getElementById("ln-chat-greeting");
    const greetingClose = document.getElementById("ln-chat-greeting-close");
    const closeBtn = document.getElementById("ln-chat-close");
    const minimizeBtn = document.getElementById("ln-chat-minimize");
    const messagesEl = document.getElementById("ln-chat-messages");
    const form = document.getElementById("ln-chat-form");
    const input = document.getElementById("ln-chat-input");
    const sendBtn = document.getElementById("ln-chat-send");
    const counterEl = document.getElementById("ln-chat-counter");
    const chipsContainer = document.getElementById("ln-chat-chips");

    const state = loadSessionState();
    renderMessages(messagesEl, state);

    function hideGreeting(persist) {
      if (!greeting) return;
      greeting.hidden = true;
      if (persist) {
        try {
          sessionStorage.setItem(GREETING_DISMISSED_KEY, "1");
        } catch {
          // Ignore
        }
      }
    }

    if (greeting) {
      const dismissed = sessionStorage.getItem(GREETING_DISMISSED_KEY) === "1";
      if (dismissed || state.isOpen) {
        greeting.hidden = true;
      } else {
        greeting.addEventListener("click", (e) => {
          if (e.target === greetingClose) return;
          setOpen(true);
        });
      }
    }

    if (greetingClose) {
      greetingClose.addEventListener("click", (e) => {
        e.stopPropagation();
        hideGreeting(true);
      });
    }

    function setOpen(open) {
      state.isOpen = open;
      panel.hidden = !open;
      launcher.setAttribute("aria-expanded", String(open));
      if (open) hideGreeting(true);
      saveSessionState(state);
      if (open) {
        setTimeout(() => input.focus(), 50);
      }
    }

    window.LearnovaChatbot = {
      open: () => setOpen(true),
      close: () => setOpen(false),
      ask: (text) => {
        setOpen(true);
        sendMessage(text);
      },
    };

    if (state.isOpen) {
      setOpen(true);
    }

    launcher.addEventListener("click", () => setOpen(panel.hidden));
    closeBtn.addEventListener("click", () => setOpen(false));
    minimizeBtn.addEventListener("click", () => setOpen(false));

    input.addEventListener("input", () => {
      counterEl.textContent = `${input.value.length} / 500`;
    });

    chipsContainer.querySelectorAll(".ln-chat-chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        const question = chip.textContent.trim();
        sendMessage(question);
      });
    });

    async function sendMessage(rawText) {
      const text = rawText.trim();
      if (!text || isSending) return;

      isSending = true;
      sendBtn.disabled = true;
      lastFailedPrompt = text;

      const existingErr = document.getElementById("ln-chat-error");
      if (existingErr) existingErr.remove();

      const priorHistory = buildChatHistory(state.messages);

      state.messages.push({ role: "user", content: text, sources: [] });
      if (state.messages.length > 24) {
        state.messages = state.messages.slice(-24);
      }
      saveSessionState(state);
      renderMessages(messagesEl, state);
      input.value = "";
      counterEl.textContent = "0 / 500";
      showTyping(messagesEl);

      try {
        const data = await LearnovaAPI.request("/api/chat", {
          method: "POST",
          body: JSON.stringify({
            message: text,
            session_id: state.sessionId,
            history: priorHistory,
          }),
        });
        removeTyping();
        state.sessionId = data.session_id || state.sessionId;
        state.messages.push({
          role: "assistant",
          content: data.reply,
          sources: data.sources || [],
        });
        saveSessionState(state);
        renderMessages(messagesEl, state);
        lastFailedPrompt = null;
      } catch (err) {
        removeTyping();
        showError(
          messagesEl,
          err.message || "Unable to reach Learnova AI Assistant.",
          () => sendMessage(lastFailedPrompt)
        );
      } finally {
        isSending = false;
        sendBtn.disabled = false;
      }
    }

    form.addEventListener("submit", (e) => {
      e.preventDefault();
      sendMessage(input.value);
    });
  }

  document.addEventListener("DOMContentLoaded", initChatbotWidget);
})();
