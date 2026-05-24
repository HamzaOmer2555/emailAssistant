import { useState, useEffect } from "react";
import { useTranslation } from "react-i18next";
import "./i18n";
import ChatWindow from "./components/ChatWindow";
import TimeFilterBar from "./components/TimeFilterBar";

const API = import.meta.env.VITE_API_URL ?? "";

export default function App() {
  const { i18n } = useTranslation();
  const [isRTL, setIsRTL] = useState(false);
  const [user, setUser] = useState(null);
  const [daysFilter, setDaysFilter] = useState(7);
  const [isSynced, setIsSynced] = useState(false);

  const [loginForm, setLoginForm] = useState({ username: "", password: "" });
  const [loginError, setLoginError] = useState("");
  const [loginLoading, setLoginLoading] = useState(false);

  const toggleLanguage = () => {
    const newLang = i18n.language === "ar" ? "en" : "ar";
    i18n.changeLanguage(newLang);
    setIsRTL(newLang === "ar");
  };

  const handleLogin = async (e) => {
    e.preventDefault();
    setLoginLoading(true);
    setLoginError("");
    try {
      const res = await fetch(`${API}/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({
          username: loginForm.username.trim(),
          password: loginForm.password,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        setLoginError(err.detail || (isRTL ? "فشل تسجيل الدخول" : "Login failed"));
        return;
      }
      const data = await res.json();
      const userData = {
        userId: data.user_id,
        accessToken: data.session_token,
        displayName: data.display_name || data.user_id,
        email: data.user_email || "",
      };
      setUser(userData);
      sessionStorage.setItem("user", JSON.stringify(userData));
    } catch {
      setLoginError(isRTL ? "خطأ في الاتصال، يرجى المحاولة مجدداً" : "Connection error. Please try again.");
    } finally {
      setLoginLoading(false);
    }
  };

  const handleLogout = async () => {
    try {
      await fetch(`${API}/auth/logout`, { method: "POST", credentials: "include" });
    } catch {}
    setUser(null);
    setIsSynced(false);
    sessionStorage.removeItem("user");
  };

  // Restore session from sessionStorage on page reload
  useEffect(() => {
    const stored = sessionStorage.getItem("user");
    if (stored) setUser(JSON.parse(stored));
  }, []);

  return (
    <div
      dir={isRTL ? "rtl" : "ltr"}
      className={`min-h-screen bg-gray-50 ${isRTL ? "font-arabic" : "font-sans"}`}
    >
      <header className="bg-blue-700 text-white px-6 py-4 flex items-center justify-between">
        <h1 className="text-xl font-bold">
          {i18n.language === "ar" ? "مساعد البريد الوارد" : "Inbox Assistant"}
        </h1>
        <div className="flex gap-3 items-center">
          <button
            onClick={toggleLanguage}
            className="px-3 py-1 border border-white rounded text-sm hover:bg-blue-600"
          >
            {i18n.language === "ar" ? "English" : "عربي"}
          </button>
          {user && (
            <>
              <span className="text-sm opacity-80">{user.displayName}</span>
              <button
                onClick={handleLogout}
                className="px-3 py-1 border border-white rounded text-sm hover:bg-blue-600"
              >
                {i18n.language === "ar" ? "خروج" : "Sign out"}
              </button>
            </>
          )}
        </div>
      </header>

      <main className="max-w-4xl mx-auto p-4">
        {!user ? (
          <div className="flex flex-col items-center justify-center min-h-[400px]">
            <div className="w-full max-w-sm bg-white rounded-xl shadow-md p-8">
              <h2 className="text-lg font-semibold text-gray-800 mb-6 text-center">
                {i18n.language === "ar" ? "تسجيل الدخول" : "Sign in to your inbox"}
              </h2>
              <form onSubmit={handleLogin} className="flex flex-col gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    {i18n.language === "ar" ? "اسم المستخدم" : "Username"}
                  </label>
                  <input
                    type="text"
                    required
                    autoComplete="username"
                    value={loginForm.username}
                    onChange={(e) => setLoginForm((f) => ({ ...f, username: e.target.value }))}
                    className="w-full border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400"
                    placeholder={i18n.language === "ar" ? "مثال: hamza.ali" : "e.g. john.doe"}
                    dir="ltr"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">
                    {i18n.language === "ar" ? "كلمة المرور" : "Password"}
                  </label>
                  <input
                    type="password"
                    required
                    autoComplete="current-password"
                    value={loginForm.password}
                    onChange={(e) => setLoginForm((f) => ({ ...f, password: e.target.value }))}
                    className="w-full border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-400"
                  />
                </div>
                {loginError && (
                  <p className="text-red-600 text-sm text-center">{loginError}</p>
                )}
                <button
                  type="submit"
                  disabled={loginLoading}
                  className="w-full py-2 bg-blue-700 text-white rounded-lg text-sm font-medium hover:bg-blue-800 disabled:opacity-50"
                >
                  {loginLoading
                    ? (i18n.language === "ar" ? "جارِ تسجيل الدخول..." : "Signing in...")
                    : (i18n.language === "ar" ? "دخول" : "Sign in")}
                </button>
              </form>
            </div>
          </div>
        ) : (
          <>
            <TimeFilterBar
              daysFilter={daysFilter}
              setDaysFilter={setDaysFilter}
              user={user}
              isSynced={isSynced}
              setIsSynced={setIsSynced}
              isRTL={isRTL}
            />
            <ChatWindow
              user={user}
              daysFilter={daysFilter}
              isRTL={isRTL}
              isSynced={isSynced}
            />
          </>
        )}
      </main>
    </div>
  );
}
