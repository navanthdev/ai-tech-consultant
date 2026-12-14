
import React from "react";
import "./AIThinkingLoader.css";

const messages = {
  knowledge: "Searching the knowledge base",
  inbox: "Processing your email",
  scope: "Preparing your project scope",
};

export default function AIThinkingLoader({
  module = "general",
}) {
  return (
    <div className="ai-loader" role="status">
      <div className="ai-loader-header">

        <div className="ai-spinner">
          <svg
            width="40"
            height="40"
            viewBox="0 0 48 48"
            fill="none"
            aria-hidden="true"
          >
            <g stroke="#818cf8" strokeWidth="1.7">
              <path d="M24 7L40 17L40 33L24 42L8 33L8 17Z" />
              <path d="M24 7L24 24L40 17" />
              <path d="M40 33L24 24L24 42" />
              <path d="M8 33L24 24L8 17" />
            </g>

            <g fill="#818cf8">
              <circle cx="24" cy="7" r="3" />
              <circle cx="40" cy="17" r="3" />
              <circle cx="40" cy="33" r="3" />
              <circle cx="24" cy="42" r="3" />
              <circle cx="8" cy="33" r="3" />
              <circle cx="8" cy="17" r="3" />
            </g>

            <circle
              className="ai-core"
              cx="24"
              cy="24"
              r="5"
              fill="#22d3ee"
            />
          </svg>
        </div>

        <span className="ai-thinking-text">
          {messages[module] || "Thinking"}
        </span>

        <div className="ai-dots">
          <span />
          <span />
          <span />
        </div>
      </div>

      <div className="ai-skeleton">
        <div className="skeleton-line" />
        <div className="skeleton-line" />
        <div className="skeleton-line" />
      </div>
    </div>
  );
}
