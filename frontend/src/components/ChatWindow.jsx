import { useState, useRef, useEffect } from "react";
import axios from "axios";
import MessageBubble from "./MessageBubble";

const API = import.meta.env.VITE_API_URL ?? "";

export default function ChatWindow({ user, daysFilter, isRTL, isSynced }) {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const sendMessage = async (overrideMessage) => {
    const text = overrideMessage || input.trim();
    if (!text || !isSynced) return;
    setInput("");

    const userMsg = { role: "user", content: text };
    setMessages((prev) => [...prev, userMsg]);
    setLoading(true);

    try {
      const res = await axios.post(
        `${API}/chat/query`,
        { message: text, days_filter: daysFilter },
        {
          withCredentials: true,
          headers: {
            Authorization: `Bearer ${user.accessToken}`,
            "X-User-Id": user.userId,
          },
        }
      );
      const assistantMsg = {
        role: "assistant",
        content: res.data.answer,
        sources: res.data.sources,
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: isRTL
            ? "حدث خطأ. يرجى المحاولة مرة أخرى."
            : "An error occurred. Please try again.",
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const summarize = async () => {
    const summaryRequest = isRTL
      ? `لخّص بريدي الإلكتروني من آخر ${daysFilter} يوم`
      : `Summarize my emails from the last ${daysFilter} day(s)`;
    await sendMessage(summaryRequest);
  };

  return (
    <div className="flex flex-col h-[calc(100vh-200px)]">
      <div className="flex-1 overflow-y-auto space-y-4 pb-4">
        {messages.length === 0 && (
          <div className="text-center text-gray-400 mt-16">
            {isSynced
              ? isRTL
                ? "ابدأ بسؤال عن بريدك الإلكتروني"
                : "Ask anything about your emails"
              : isRTL
              ? "يرجى مزامنة صندوق الوارد أولاً"
              : "Please sync your inbox first"}
          </div>
        )}
        {messages.map((msg, i) => (
          <MessageBubble key={i} message={msg} isRTL={isRTL} />
        ))}
        {loading && (
          <div className="text-center text-blue-500 text-sm animate-pulse">
            {isRTL ? "جارٍ التفكير..." : "Thinking..."}
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <div className="border-t pt-3 flex gap-2">
        <button
          onClick={summarize}
          disabled={!isSynced || loading}
          className="px-4 py-2 bg-purple-600 text-white rounded-lg text-sm hover:bg-purple-700 disabled:opacity-40 whitespace-nowrap"
        >
          {isRTL ? "تلخيص" : "Summarize"}
        </button>
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && sendMessage()}
          placeholder={isRTL ? "اسأل عن بريدك الإلكتروني..." : "Ask about your emails..."}
          dir={isRTL ? "rtl" : "ltr"}
          disabled={!isSynced || loading}
          className="flex-1 border rounded-lg px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400 disabled:opacity-40"
        />
        <button
          onClick={() => sendMessage()}
          disabled={!isSynced || loading || !input.trim()}
          className="px-4 py-2 bg-blue-700 text-white rounded-lg text-sm hover:bg-blue-800 disabled:opacity-40"
        >
          {isRTL ? "إرسال" : "Send"}
        </button>
      </div>
    </div>
  );
}
