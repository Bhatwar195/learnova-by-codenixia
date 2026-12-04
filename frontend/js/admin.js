/* Learnova Admin Dashboard Controller */

document.addEventListener("DOMContentLoaded", () => {
  const user = LearnovaAPI.getUser();
  const token = LearnovaAPI.getToken();

  if (!token || !user || user.role !== "admin") {
    window.location.href = "/login.html?next=admin";
    return;
  }

  document.getElementById("admin-user-label").textContent = user.email;
  document.getElementById("admin-logout-btn").addEventListener("click", () => {
    LearnovaAPI.clearAuth();
    window.location.href = "/login.html";
  });

  let categoryChart = null;
  let courseChart = null;
  let activeLeads = [];

  const editModalEl = document.getElementById("leadEditModal");
  const editModal = new bootstrap.Modal(editModalEl);

  async function loadOverview() {
    const data = await LearnovaAPI.request("/api/admin/overview");
    document.getElementById("kpi-total").textContent = data.total_enquiries;
    document.getElementById("kpi-new").textContent = data.new_enquiries;
    document.getElementById("kpi-hot").textContent = data.categories.hot || 0;
    document.getElementById("kpi-warm").textContent = data.categories.warm || 0;
    document.getElementById("kpi-cold").textContent = data.categories.cold || 0;
    document.getElementById("kpi-emails").textContent = data.automation.sent || 0;

    renderCharts(data);
  }

  function renderCharts(data) {
    const catCtx = document.getElementById("leadCategoryChart").getContext("2d");
    const courseCtx = document.getElementById("courseInterestChart").getContext("2d");

    if (categoryChart) categoryChart.destroy();
    categoryChart = new Chart(catCtx, {
      type: "doughnut",
      data: {
        labels: ["Hot", "Warm", "Cold", "Pending"],
        datasets: [
          {
            data: [
              data.categories.hot || 0,
              data.categories.warm || 0,
              data.categories.cold || 0,
              data.categories.pending || 0,
            ],
            backgroundColor: ["#dc2626", "#d97706", "#0284c7", "#94a3b8"],
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: "bottom" } },
      },
    });

    const courses = data.course_interest_summary || [];
    if (courseChart) courseChart.destroy();
    courseChart = new Chart(courseCtx, {
      type: "bar",
      data: {
        labels: courses.map((c) => c.course),
        datasets: [
          {
            label: "Enquiries",
            data: courses.map((c) => c.count),
            backgroundColor: "#1d4ed8",
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          y: { beginAtZero: true, ticks: { precision: 0 } },
        },
      },
    });
  }

  async function loadLeads() {
    const q = document.getElementById("filter-search").value.trim();
    const category = document.getElementById("filter-category").value;
    const status = document.getElementById("filter-status").value;

    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (category !== "all") params.set("category", category);
    if (status !== "all") params.set("lead_status", status);

    const data = await LearnovaAPI.request(`/api/admin/leads?${params.toString()}`);
    activeLeads = data.leads || [];
    const tbody = document.getElementById("leads-tbody");

    if (activeLeads.length === 0) {
      tbody.innerHTML =
        '<tr><td colspan="7" class="text-center text-muted py-4">No enquiries match your current filter.</td></tr>';
      return;
    }

    tbody.innerHTML = activeLeads
      .map((lead) => {
        const cat = (lead.lead_category || "pending").toLowerCase();
        const safeCat = ["hot", "warm", "cold", "pending"].includes(cat) ? cat : "pending";
        const created = lead.created_at ? new Date(lead.created_at).toLocaleString() : "";
        return `
          <tr>
            <td class="fw-semibold text-nowrap">${LearnovaAPI.escapeHtml(lead.lead_reference)}</td>
            <td>
              <div class="fw-semibold">${LearnovaAPI.escapeHtml(lead.name)}</div>
              <div class="small text-muted">${LearnovaAPI.escapeHtml(lead.email)}</div>
            </td>
            <td>${LearnovaAPI.escapeHtml(lead.course_interest)}</td>
            <td><span class="ln-cat-badge ln-cat-${safeCat}">${LearnovaAPI.escapeHtml(safeCat)}</span></td>
            <td>
              <span class="badge bg-light text-dark border">${LearnovaAPI.escapeHtml(lead.lead_status)}</span>
              <div class="small text-muted mt-1">Reg: ${LearnovaAPI.escapeHtml(lead.registration_status || "Pending")}</div>
            </td>
            <td class="small text-muted">${LearnovaAPI.escapeHtml(created)}</td>
            <td class="text-end">
              <button type="button" class="btn btn-sm btn-ln-outline manage-lead-btn" data-ref="${LearnovaAPI.escapeHtml(lead.lead_reference)}">
                Review
              </button>
            </td>
          </tr>
        `;
      })
      .join("");

    tbody.querySelectorAll(".manage-lead-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const lead = activeLeads.find((l) => l.lead_reference === btn.dataset.ref);
        if (lead) openEditModal(lead);
      });
    });
  }

  function openEditModal(lead) {
    document.getElementById("modal-lead-ref").textContent = lead.lead_reference;
    document.getElementById("modal-student-info").textContent =
      `${lead.name} | ${lead.email} | ${lead.phone} | ${lead.education} (${lead.academic_year})`;
    document.getElementById("modal-objective").textContent =
      `Course: ${lead.course_interest} — Goal: ${lead.career_objective}`;
    document.getElementById("modal-message").textContent = lead.message || "No extra message provided.";
    document.getElementById("modal-ai-reason").textContent = lead.ai_reason || "N/A";
    document.getElementById("modal-next-action").textContent = lead.suggested_next_action || "N/A";

    document.getElementById("edit-lead-status").value = lead.lead_status || "new";
    document.getElementById("edit-lead-category").value = lead.lead_category || "pending";
    document.getElementById("edit-reg-status").value = lead.registration_status || "Pending";
    document.getElementById("edit-enr-status").value = lead.enrollment_status || "Not Enrolled";
    document.getElementById("edit-pay-status").value = lead.payment_status || "Not Applicable";
    document.getElementById("edit-admin-notes").value = lead.admin_notes || "";
    document.getElementById("edit-send-confirm-email").checked = false;
    document.getElementById("modal-save-alert").hidden = true;

    editModal.show();
  }

  document.getElementById("lead-edit-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const ref = document.getElementById("modal-lead-ref").textContent.trim();
    const alertEl = document.getElementById("modal-save-alert");
    alertEl.hidden = true;

    try {
      await LearnovaAPI.request(`/api/admin/leads/${encodeURIComponent(ref)}`, {
        method: "PATCH",
        body: JSON.stringify({
          lead_status: document.getElementById("edit-lead-status").value,
          lead_category: document.getElementById("edit-lead-category").value,
          registration_status: document.getElementById("edit-reg-status").value,
          enrollment_status: document.getElementById("edit-enr-status").value,
          payment_status: document.getElementById("edit-pay-status").value,
          admin_notes: document.getElementById("edit-admin-notes").value.trim(),
          send_confirmation_email: document.getElementById("edit-send-confirm-email").checked,
        }),
      });
      editModal.hide();
      await Promise.all([loadOverview(), loadLeads(), loadLogs()]);
    } catch (err) {
      alertEl.className = "alert alert-danger mt-2";
      alertEl.textContent = err.message || "Update failed.";
      alertEl.hidden = false;
    }
  });

  async function loadLogs() {
    const data = await LearnovaAPI.request("/api/admin/logs");
    const tbody = document.getElementById("logs-tbody");
    const logs = data.logs || [];

    if (logs.length === 0) {
      tbody.innerHTML =
        '<tr><td colspan="6" class="text-center text-muted py-4">No automation events logged yet.</td></tr>';
      return;
    }

    tbody.innerHTML = logs
      .map((log) => {
        const badgeCls =
          log.status === "sent"
            ? "bg-success"
            : log.status === "failed"
              ? "bg-danger"
              : "bg-secondary";
        const created = log.created_at ? new Date(log.created_at).toLocaleString() : "";
        return `
          <tr>
            <td class="small fw-semibold">${LearnovaAPI.escapeHtml(log.lead_reference)}</td>
            <td class="small">${LearnovaAPI.escapeHtml(log.event_type)}</td>
            <td class="small">${LearnovaAPI.escapeHtml(log.recipient)}</td>
            <td><span class="badge ${badgeCls}">${LearnovaAPI.escapeHtml(log.status)}</span></td>
            <td class="small text-muted">${LearnovaAPI.escapeHtml(log.error_message || "OK")}</td>
            <td class="small text-muted">${LearnovaAPI.escapeHtml(created)}</td>
          </tr>
        `;
      })
      .join("");
  }

  document.getElementById("filter-apply-btn").addEventListener("click", loadLeads);
  document.getElementById("refresh-dashboard-btn").addEventListener("click", () => {
    Promise.all([loadOverview(), loadLeads(), loadLogs()]);
  });

  Promise.all([loadOverview(), loadLeads(), loadLogs()]).catch((err) => {
    if (err.status === 401 || err.status === 403) {
      LearnovaAPI.clearAuth();
      window.location.href = "/login.html?next=admin";
    }
  });
});
