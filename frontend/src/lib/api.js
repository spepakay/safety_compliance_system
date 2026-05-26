import axios from "axios";

const API = axios.create({ baseURL: "http://localhost:8000" });

API.interceptors.request.use((config) => {
  const token = localStorage.getItem("tp_token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// Redirect to login on any 401 except the login endpoint itself
// (wrong password on login should show an error in the form, not redirect)
API.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401 && !error.config.url.includes("/auth/login")) {
      localStorage.removeItem("tp_token");
      localStorage.removeItem("tp_user");
      window.location.href = "/login";
    }
    return Promise.reject(error);
  }
);

export default API;
