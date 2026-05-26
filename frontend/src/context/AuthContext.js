"use client";
import { createContext, useContext, useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import API from "@/lib/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const router = useRouter();

  useEffect(() => {
    const token  = localStorage.getItem("tp_token");
    const stored = localStorage.getItem("tp_user");
    if (token && stored) {
      try {
        const payload = JSON.parse(atob(token.split(".")[1]));
        if (payload.exp * 1000 > Date.now()) {
          setUser(JSON.parse(stored));
        } else {
          // Token expired — clear before any API call is attempted
          localStorage.removeItem("tp_token");
          localStorage.removeItem("tp_user");
        }
      } catch (_) {
        localStorage.removeItem("tp_token");
        localStorage.removeItem("tp_user");
      }
    }
    setLoading(false);
  }, []);

  async function login(username, password) {
    const res = await API.post("/api/auth/login", { username, password });
    localStorage.setItem("tp_token", res.data.access_token);
    const payload = JSON.parse(atob(res.data.access_token.split(".")[1]));
    const userData = { username: payload.sub, role: payload.role };
    localStorage.setItem("tp_user", JSON.stringify(userData));
    setUser(userData);
    return userData;
  }

  function logout() {
    localStorage.removeItem("tp_token");
    localStorage.removeItem("tp_user");
    setUser(null);
    router.push("/login");
  }

  return (
    <AuthContext.Provider value={{ user, loading, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
