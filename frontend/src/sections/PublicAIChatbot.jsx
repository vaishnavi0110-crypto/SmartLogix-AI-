
import { useEffect, useRef, useState } from "react";
import {
  X,
  Send,
  Minimize2,
  Sparkles,
  Headphones,
  User,
} from "lucide-react";

import "./PublicAIChatbot.css";

const API_URL = "http://127.0.0.1:8002/api";              

const QUICK_QUESTIONS = [
  "What shipping services do you provide?",
  "How can I track my shipment?",
  "Do you provide international shipping?",
  "What is the difference between FTL and LTL?",
  "What is an E-Way Bill?",
  "I need a shipping quote",
];

const QUOTE_OPTIONS = {
  service_type: ["Air", "Road", "Train"],
  shipping_type: ["FCL", "LCL"],
  container_type: ["20ft", "40ft"],
  material_type: [
    "General Goods",
    "Electronics",
    "Clothing",
    "Food",
    "Fragile Items",
    "Machinery",
    "Furniture",
  ],
  payment_mode: ["Cash", "ToPay", "Credit"],
};

const OPTION_TITLES = {
  service_type: "SELECT SERVICE TYPE",
  shipping_type: "SELECT SHIPPING TYPE",
  container_type: "SELECT CONTAINER SIZE",
  material_type: "SELECT MATERIAL TYPE",
  payment_mode: "SELECT PAYMENT MODE",
};

function AIOrb({ small = false }) {
  return (
    <div className={`slx-ai-orb ${small ? "small" : ""}`}>
      <div className="slx-orb-ring ring-one" />
      <div className="slx-orb-ring ring-two" />
      <div className="slx-orb-core">
        <div className="slx-orb-symbol">
          <span />
          <span />
          <span />
        </div>
      </div>
      <div className="slx-orb-glow" />
    </div>
  );
}

export default function PublicAIChatbot() {
  const [isOpen, setIsOpen] = useState(false);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [conversationState, setConversationState] = useState({});

  const [messages, setMessages] = useState([
    {
      role: "assistant",
      content:
        "Hello! Welcome to SMARTLOGIX. I'm your customer shipping assistant. I can help with shipping services, shipment tracking and actual database-based freight quotes. How can I help you today?",
    },
  ]);

  const messagesEndRef = useRef(null);
  const inputRef = useRef(null);

  const currentStep = conversationState?.current_step;
  const currentOptions = QUOTE_OPTIONS[currentStep] || [];
  const isChoiceStep = currentOptions.length > 0;

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({
      behavior: "smooth",
    });
  }, [messages, loading, isOpen]);

  useEffect(() => {
    if (isOpen && !isChoiceStep) {
      inputRef.current?.focus();
    }
  }, [isOpen, isChoiceStep]);

  const sendMessage = async (selectedQuestion) => {
    const message = String(selectedQuestion || input).trim();

    if (!message || loading) return;

    setInput("");

    setMessages((previous) => [
      ...previous,
      { role: "user", content: message },
    ]);

    setLoading(true);

    try {
      const response = await fetch(
        `${API_URL}/support/customer-chat`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            message,
            conversation_state: conversationState || {},
          }),
        }
      );

      let data;

      try {
        data = await response.json();
      } catch {
        throw new Error(
          "Invalid response from shipping server. Please try again."
        );
      }

      if (!response.ok) {
        throw new Error(
          data?.detail ||
            data?.message ||
            "Unable to process your question right now."
        );
      }

      if (!data || typeof data !== "object") {
        throw new Error(
          "Server returned an empty response. Please try again."
        );
      }

      if (
        typeof data.reply !== "string" ||
        !data.reply.trim()
      ) {
        throw new Error(
          "The assistant could not generate a reply. Please try again."
        );
      }

      setConversationState(
        data.conversation_state &&
          typeof data.conversation_state === "object"
          ? data.conversation_state
          : {}
      );

      setMessages((previous) => [
        ...previous,
        {
          role: "assistant",
          content: data.reply,
        },
      ]);
    } catch (error) {
      setMessages((previous) => [
        ...previous,
        {
          role: "assistant",
          content:
            error.message ||
            "Sorry, I am unable to connect right now.",
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    sendMessage(input);
  };

  const startNewChat = () => {
    setConversationState({});

    setMessages([
      {
        role: "assistant",
        content:
          "Welcome back to SMARTLOGIX! I can help you get a new shipping quote or answer logistics questions. What would you like to do?",
      },
    ]);

    setInput("");
  };

  return (
    <div className="slx-ai-widget">
      {isOpen && (
        <section
          className="slx-ai-window"
          aria-label="SMARTLOGIX customer assistant"
        >
          <header className="slx-ai-header">
            <div className="slx-ai-brand">
              <AIOrb small />

              <div className="slx-ai-heading">
                <h3>SMARTLOGIX</h3>
                <p>
                  <span className="slx-status-dot" />
                  Customer Shipping Assistant
                </p>
              </div>
            </div>

            <div className="slx-ai-header-actions">
              <button
                type="button"
                onClick={startNewChat}
                title="Start new chat"
                aria-label="Start new chat"
              >
                <Sparkles size={18} />
              </button>

              <button
                type="button"
                onClick={() => setIsOpen(false)}
                aria-label="Minimize chat"
              >
                <Minimize2 size={19} />
              </button>

              <button
                type="button"
                onClick={() => setIsOpen(false)}
                aria-label="Close chat"
              >
                <X size={21} />
              </button>
            </div>
          </header>

          <div className="slx-ai-welcome">
            <AIOrb small />

            <div>
              <span className="slx-welcome-tag">
                YOUR LOGISTICS ASSISTANT
              </span>
              <h2>Hello! Welcome</h2>
              <p>How can I help with your shipment today?</p>
            </div>
          </div>

          <div className="slx-ai-messages">
            {messages.map((message, index) => (
              <div
                className={`slx-message-row ${
                  message.role === "user"
                    ? "user"
                    : "assistant"
                }`}
                key={index}
              >
                <div className="slx-message-avatar">
                  {message.role === "user" ? (
                    <User size={18} />
                  ) : (
                    <AIOrb small />
                  )}
                </div>

                <div className="slx-message-content">
                  <div className="slx-message-name">
                    {message.role === "user"
                      ? "YOU"
                      : "SMARTLOGIX"}
                  </div>

                  <div className="slx-message-bubble">
                    <p style={{ whiteSpace: "pre-line" }}>
                      {message.content}
                    </p>
                  </div>
                </div>
              </div>
            ))}

            {loading && (
              <div className="slx-message-row assistant">
                <div className="slx-message-avatar">
                  <AIOrb small />
                </div>

                <div className="slx-message-content">
                  <div className="slx-message-name">
                    SMARTLOGIX
                  </div>

                  <div className="slx-message-bubble">
                    <div className="slx-thinking">
                      <span />
                      <span />
                      <span />
                      <small>Thinking...</small>
                    </div>
                  </div>
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {messages.length === 1 && (
            <div className="slx-quick-section">
              <p>QUICK QUESTIONS</p>

              <div className="slx-quick-questions">
                {QUICK_QUESTIONS.map((question) => (
                  <button
                    type="button"
                    key={question}
                    disabled={loading}
                    onClick={() => sendMessage(question)}
                  >
                    {question}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="slx-ai-input-area">
            {isChoiceStep ? (
              <div className="slx-quote-options">
                <p className="slx-quote-options-title">
                  {OPTION_TITLES[currentStep]}
                </p>

                <div className="slx-quote-options-list">
                  {currentOptions.map((option) => (
                    <button
                      type="button"
                      className="slx-quote-option"
                      key={option}
                      disabled={loading}
                      onClick={() => sendMessage(option)}
                    >
                      {option}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <form
                className="slx-ai-input-box"
                onSubmit={handleSubmit}
              >
                <Sparkles
                  size={19}
                  className="slx-input-sparkle"
                />

                <input
                  ref={inputRef}
                  type="text"
                  value={input}
                  onChange={(event) =>
                    setInput(event.target.value)
                  }
                  placeholder="Type your answer or ask a question..."
                  disabled={loading}
                  aria-label="Type your question or answer"
                />

                <button
                  type="submit"
                  disabled={!input.trim() || loading}
                  aria-label="Send message"
                >
                  <Send size={18} />
                </button>
              </form>
            )}
          </div>

          <div className="slx-ai-footer">
            <Headphones size={14} />
            SMARTLOGIX Customer Support
          </div>
        </section>
      )}

      <button
        type="button"
        className={`slx-ai-launcher ${
          isOpen ? "active" : ""
        }`}
        onClick={() =>
          setIsOpen((previous) => !previous)
        }
        aria-label={
          isOpen
            ? "Close AI assistant"
            : "Open AI assistant"
        }
      >
        {isOpen ? <X size={26} /> : <AIOrb />}

        {!isOpen && (
          <>
            <span className="slx-launcher-online" />
            <span className="slx-launcher-label">
              Ask AI
            </span>
          </>
        )}
      </button>
    </div>
  );
}


