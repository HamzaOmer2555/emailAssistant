import { useState } from "react";
import axios from "axios";

const API = import.meta.env.VITE_API_URL ?? "";

const TIME_OPTIONS = [
  { label: "1d", days: 1 },
  { label: "2d", days: 2 },
  { label: "5d", days: 5 },
  { label: "7d", days: 7 },
  { label: "14d", days: 14 },
  { label: "30d", days: 30 },
];

export default function TimeFilterBar({ daysFilter, setDaysFilter, user, isSynced, setIsSynced, isRTL }) {
  const [syncing, setSyncing] = useState(false);
  const [syncMsg, setSyncMsg] = useState("");

  const syncInbox = async () => {
    setSyncing(true);
    setSyncMsg("");
    try {
      const res = await axios.post(
        `${API}/email/sync`,
        { days: daysFilter, folder: "inbox" },
        {
          withCredentials: true,
          headers: {
            Authorization: `Bearer ${user.accessToken}`,
            "X-User-Id": user.userId,
          },
        }
      );
      setSyncMsg(
        isRTL
          ? `تمت المزامنة: ${res.data.emails_fetched} بريد`
          : `Synced: ${res.data.emails_fetched} emails`
      );
      setIsSynced(true);
    } catch (err) {
      setSyncMsg(isRTL ? "فشل في المزامنة" : "Sync failed");
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div className="flex flex-wrap items-center gap-2 py-3 border-b mb-4">
      <span className="text-sm text-gray-500 font-medium">
        {isRTL ? "النطاق الزمني:" : "Time range:"}
      </span>
      {TIME_OPTIONS.map((opt) => (
        <button
          key={opt.days}
          onClick={() => setDaysFilter(opt.days)}
          className={`px-3 py-1 rounded text-sm border transition-colors ${
            daysFilter === opt.days
              ? "bg-blue-700 text-white border-blue-700"
              : "bg-white text-gray-700 border-gray-300 hover:border-blue-400"
          }`}
        >
          {opt.label}
        </button>
      ))}
      <button
        onClick={syncInbox}
        disabled={syncing}
        className="ml-auto px-4 py-1 bg-green-600 text-white rounded text-sm hover:bg-green-700 disabled:opacity-50"
      >
        {syncing
          ? isRTL ? "جارٍ المزامنة..." : "Syncing..."
          : isRTL ? "مزامنة البريد الوارد" : "Sync Inbox"}
      </button>
      {syncMsg && (
        <span className="text-sm text-green-700">{syncMsg}</span>
      )}
    </div>
  );
}
