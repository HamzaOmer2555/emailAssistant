import { useState } from "react";

export default function MessageBubble({ message, isRTL }) {
  const isUser = message.role === "user";
  const [showSources, setShowSources] = useState(false);

  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
      <div
        className={`max-w-[80%] rounded-2xl px-4 py-3 text-sm shadow-sm ${
          isUser
            ? "bg-blue-700 text-white rounded-br-sm"
            : "bg-white text-gray-800 border border-gray-100 rounded-bl-sm"
        }`}
        dir={isRTL ? "rtl" : "ltr"}
      >
        <p className="whitespace-pre-wrap leading-relaxed">{message.content}</p>

        {!isUser && message.sources && message.sources.length > 0 && (
          <div className="mt-2 pt-2 border-t border-gray-100">
            <button
              onClick={() => setShowSources((s) => !s)}
              className="text-xs text-blue-500 hover:text-blue-700"
            >
              {showSources
                ? isRTL ? "إخفاء المصادر" : "Hide sources"
                : isRTL
                ? `${message.sources.length} مصادر`
                : `${message.sources.length} source${message.sources.length > 1 ? "s" : ""}`}
            </button>
            {showSources && (
              <ul className="mt-1 space-y-1">
                {message.sources.map((src, i) => (
                  <li key={i} className="text-xs text-gray-500">
                    <span className="font-medium text-gray-700">{src.subject}</span>
                    {" · "}
                    {src.from_name}
                    {" · "}
                    {new Date(src.received_at).toLocaleDateString()}
                    {" · "}
                    <span className="text-gray-400">
                      {Math.round(src.relevance_score * 100)}% match
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
