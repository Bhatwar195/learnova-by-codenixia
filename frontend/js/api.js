/* Shared API, Course Assets & Auth Client for Learnova — BY CODENIXIA */

const LearnovaAPI = (() => {
  const BASE_URL = window.LEARNOVA_API_BASE || "";
  const TOKEN_KEY = "learnova_access_token";
  const USER_KEY = "learnova_user";

  const COURSE_IMAGES = {
    "LRN-AIML-101": "/assets/course-aiml.jpg",
    "LRN-DATA-102": "/assets/course-data.jpg",
    "LRN-PYFS-103": "/assets/course-fullstack.jpg",
    "LRN-GENAI-104": "/assets/course-genai.jpg",
  };

  function getCourseImage(courseCode) {
    return COURSE_IMAGES[String(courseCode || "").toUpperCase()] || "/assets/course-aiml.jpg";
  }

  function getToken() {
    return localStorage.getItem(TOKEN_KEY);
  }

  function getUser() {
    try {
      const raw = localStorage.getItem(USER_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  function saveAuth(token, user) {
    localStorage.setItem(TOKEN_KEY, token);
    localStorage.setItem(USER_KEY, JSON.stringify(user));
  }

  function clearAuth() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  }

  async function request(path, options = {}) {
    const headers = Object.assign(
      { "Content-Type": "application/json" },
      options.headers || {}
    );
    const token = getToken();
    if (token && !headers.Authorization) {
      headers.Authorization = `Bearer ${token}`;
    }

    const response = await fetch(`${BASE_URL}${path}`, {
      ...options,
      headers,
    });

    let data = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }

    if (!response.ok) {
      const msg =
        (data && (data.detail || data.message)) ||
        `Request failed (${response.status})`;
      const err = new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
      err.status = response.status;
      err.data = data;
      throw err;
    }

    return data;
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function updateNavbarAuth() {
    const user = getUser();
    const guestWrap = document.getElementById("ln-nav-guest");
    const authedWrap = document.getElementById("ln-nav-authed");
    const navAuthLink = document.getElementById("ln-nav-auth");

    if (guestWrap && authedWrap && navAuthLink) {
      if (user) {
        guestWrap.classList.add("d-none");
        authedWrap.classList.remove("d-none");
        navAuthLink.textContent = user.role === "admin" ? "Admin Dashboard" : "My Dashboard";
        navAuthLink.href = user.role === "admin" ? "/admin-dashboard.html" : "/student-dashboard.html";
      } else {
        guestWrap.classList.remove("d-none");
        authedWrap.classList.add("d-none");
      }
      return;
    }

    if (navAuthLink) {
      if (user) {
        navAuthLink.textContent = user.role === "admin" ? "Admin Dashboard" : "My Dashboard";
        navAuthLink.href = user.role === "admin" ? "/admin-dashboard.html" : "/student-dashboard.html";
      } else {
        navAuthLink.textContent = "Sign In";
        navAuthLink.href = "/login.html";
      }
    }
  }

  document.addEventListener("DOMContentLoaded", updateNavbarAuth);

  return {
    request,
    getToken,
    getUser,
    saveAuth,
    clearAuth,
    escapeHtml,
    getCourseImage,
    updateNavbarAuth,
  };
})();
