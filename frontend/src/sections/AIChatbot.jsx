
import { useState, useEffect, useRef } from "react";
import ladyAssistant from "../assets/lady-assistant.png";
import { getAccessToken } from "../api";
import "./AIChatbot.css";

const API_URL = "http://127.0.0.1:8000/api";

const quickQuestions = [
  "How many total shipment orders?",
  "Show destination-wise orders",
  "Show shipment status summary",
  "Show total freight revenue",
];

export default function AIChatbot() {
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const [showQuickQuestions, setShowQuickQuestions] = useState(true);

  const messagesEndRef = useRef(null);

  const [sessionId] = useState(
    () => "web-" + Date.now() + "-" + Math.random().toString(36).slice(2)
  );

  const [messages, setMessages] = useState([
    {
      role: "bot",
      text: "Hello! 👋 Welcome to LOGI AI. I'm your intelligent logistics assistant. Ask me about shipments, bookings, tracking, customers, analytics and more. எப்படி உதவ வேண்டும்?",
      source: "LOGI AI",
    },
  ]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({
      behavior: "smooth",
    });
  }, [messages, loading]);

  const updateBotMessage = (id, updates) => {
    setMessages((prev) =>
      prev.map((item) =>
        item.id === id ? { ...item, ...updates } : item
      )
    );
  };

  const sendMessage = async (e, selectedQuestion) => {
    if (e) e.preventDefault();

    const question = (selectedQuestion || message).trim();

    if (!question || loading) return;

    const botMessageId =
      Date.now() + "-" + Math.random().toString(36).slice(2);

    setMessages((prev) => [
      ...prev,
      {
        role: "user",
        text: question,
      },
      {
        id: botMessageId,
        role: "bot",
        text: "",
        source: "LOGI AI",
        streaming: true,
      },
    ]);

    setMessage("");
    setShowQuickQuestions(false);
    setLoading(true);

    try {
      const token = getAccessToken();

      const headers = {
        "Content-Type": "application/json",
      };

      if (token) {
        headers.Authorization = `Bearer ${token}`;
      }

      const response = await fetch(`${API_URL}/support/chat`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          message: question,
          session_id: sessionId,
          stream: true,
        }),
      });

      const contentType = response.headers.get("content-type") || "";

      if (!response.ok) {
        let errorMessage = `Request failed (${response.status})`;

        try {
          const errorData = await response.json();

          errorMessage =
            errorData.detail ||
            errorData.message ||
            errorMessage;
        } catch {
          // Keep default error message
        }

        throw new Error(errorMessage);
      }

      if (contentType.includes("application/json")) {
        const data = await response.json();

        updateBotMessage(botMessageId, {
          text:
            data.reply ||
            data.response ||
            "Sorry, I could not generate an answer.",
          source: data.source || "LOGI AI",
          streaming: false,
        });

        return;
      }

      if (!response.body) {
        throw new Error(
          "Streaming is not supported by this browser."
        );
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder("utf-8");

      let fullAnswer = "";

      while (true) {
        const { value, done } = await reader.read();

        if (done) break;

        const chunk = decoder.decode(value, {
          stream: true,
        });

        if (chunk) {
          fullAnswer += chunk;

          updateBotMessage(botMessageId, {
            text: fullAnswer,
            streaming: true,
          });
        }
      }

      fullAnswer += decoder.decode();

      updateBotMessage(botMessageId, {
        text:
          fullAnswer.trim() ||
          "Sorry, I could not generate an answer.",
        source: "LOGI AI · Local Ollama",
        streaming: false,
      });
    } catch (error) {
      console.error("LOGI AI error:", error);

      updateBotMessage(botMessageId, {
        text: `Unable to process your question. ${
          error.message || "Please check the backend server."
        }`,
        source: "LOGI AI Support",
        streaming: false,
      });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="slx-ai-widget">
      {!open && (
        <button
          className="slx-ai-launcher"
          onClick={() => setOpen(true)}
          title="Chat with LOGI AI"
          type="button"
        >
          <img src={ladyAssistant} alt="LOGI AI Assistant" />
          <span className="slx-launcher-online" />
          <span className="slx-launcher-label">Ask AI</span>
        </button>
      )}

      {open && (
        <section className="slx-ai-window">
          <header className="slx-ai-header">
            <div className="slx-ai-brand">
              <div className="slx-ai-avatar">
                <img src={ladyAssistant} alt="AI Assistant" />
                <span className="slx-avatar-online" />
              </div>

              <div className="slx-ai-heading">
                <h3>LOGI AI</h3>
                <p>
                  <span className="slx-status-dot" />
                  Your Logistics Intelligence Partner
                </p>
              </div>
            </div>

            <button
              className="slx-ai-close"
              onClick={() => setOpen(false)}
              type="button"
              aria-label="Close chatbot"
            >
              ×
            </button>
          </header>

          <div className="slx-ai-welcome">
            <div className="slx-welcome-avatar">
              <img src={ladyAssistant} alt="LOGI AI Assistant" />
            </div>

            <div>
              <span className="slx-welcome-tag">
                AI POWERED ASSISTANT
              </span>

              <h2>How can I help you?</h2>

              <p>
                Ask anything about your shipments and logistics operations.
              </p>
            </div>
          </div>

          <main className="slx-ai-messages">
            {messages.map((item, index) => (
              <div
                key={item.id || index}
                className={`slx-message-row ${item.role}`}
              >
                {item.role === "bot" && (
                  <div className="slx-message-avatar">
                    <img src={ladyAssistant} alt="AI" />
                  </div>
                )}

                <div className="slx-message-content">
                  <div className="slx-message-name">
                    {item.role === "bot" ? "LOGI AI" : "YOU"}
                  </div>

                  <div className="slx-message-bubble">
                    <p>
                      {item.text}

                      {item.streaming && (
                        <span className="slx-stream-cursor">
                          ▍
                        </span>
                      )}
                    </p>
                  </div>

                  {item.source && !item.streaming && (
                    <small className="slx-message-source">
                      ✦ {item.source}
                    </small>
                  )}
                </div>
              </div>
            ))}

            {loading && (
              <div className="slx-message-row bot">
                <div className="slx-message-avatar">
                  <img src={ladyAssistant} alt="AI" />
                </div>

                <div className="slx-message-content">
                  <div className="slx-message-name">
                    LOGI AI
                  </div>

                  <div className="slx-message-bubble slx-thinking">
                    <span />
                    <span />
                    <span />
                    <small>Analyzing your request...</small>
                  </div>
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
          </main>

          {messages.length === 1 && showQuickQuestions && (
            <div className="slx-quick-section">
              <div className="slx-quick-heading">
                <p>TRY ASKING</p>

                <button
                  type="button"
                  className="slx-quick-close"
                  onClick={() => setShowQuickQuestions(false)}
                  aria-label="Hide quick questions"
                  title="Hide quick questions"
                >
                  ×
                </button>
              </div>

              <div className="slx-quick-questions">
                {quickQuestions.map((question) => (
                  <button
                    key={question}
                    type="button"
                    disabled={loading}
                    onClick={() => setMessage(question)}
                  >
                    ✦ {question}
                  </button>
                ))}
              </div>
            </div>
          )}

          <form
            className="slx-ai-input-area"
            onSubmit={sendMessage}
          >
            <div className="slx-ai-input-box">
              <span className="slx-input-sparkle">✧</span>

              <input
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                placeholder="Ask anything about your shipments..."
                disabled={loading}
                autoComplete="off"
              />

              <button
                type="submit"
                disabled={loading || !message.trim()}
                aria-label="Send message"
              >
                ➤
              </button>
            </div>
          </form>

          <footer className="slx-ai-footer">
            <span>✦</span> LOGI AI · Smart Logistics. Powered by AI.
          </footer>
        </section>
      )}
    </div>
  );
}
