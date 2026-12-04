/* Student Enquiry Form Controller */

document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("ln-enquiry-form");
  if (!form) return;

  const courseSelect = document.getElementById("lead-course");
  const alertBox = document.getElementById("ln-enquiry-alert");
  const submitBtn = document.getElementById("ln-enquiry-submit");

  // Pre-fill course interest from URL query (?course=...)
  const params = new URLSearchParams(window.location.search);
  const preselectedCourse = params.get("course");

  LearnovaAPI.request("/api/courses")
    .then((data) => {
      if (!courseSelect || !data || !Array.isArray(data.courses)) return;
      data.courses.forEach((c) => {
        const opt = document.createElement("option");
        opt.value = c.title;
        opt.textContent = `${c.title} (${c.course_code})`;
        courseSelect.appendChild(opt);
      });
      if (preselectedCourse) {
        const match = Array.from(courseSelect.options).find(
          (o) =>
            o.value.toLowerCase() === preselectedCourse.toLowerCase() ||
            o.textContent.toLowerCase().includes(preselectedCourse.toLowerCase())
        );
        if (match) courseSelect.value = match.value;
      }
    })
    .catch(() => {
      // Fallback options already present in HTML
    });

  function showAlert(type, htmlContent) {
    alertBox.className = `alert alert-${type} mt-3`;
    alertBox.innerHTML = htmlContent;
    alertBox.hidden = false;
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    alertBox.hidden = true;

    const payload = {
      name: document.getElementById("lead-name").value.trim(),
      email: document.getElementById("lead-email").value.trim(),
      phone: document.getElementById("lead-phone").value.trim(),
      education: document.getElementById("lead-education").value.trim(),
      academic_year: document.getElementById("lead-year").value.trim(),
      course_interest: document.getElementById("lead-course").value.trim(),
      career_objective: document.getElementById("lead-objective").value.trim(),
      message: document.getElementById("lead-message").value.trim(),
    };

    if (!payload.name || !payload.email || !payload.phone || !payload.course_interest) {
      showAlert("danger", "Please complete all required enquiry fields.");
      return;
    }

    submitBtn.disabled = true;
    submitBtn.textContent = "Submitting Enquiry...";

    try {
      const result = await LearnovaAPI.request("/api/leads", {
        method: "POST",
        body: JSON.stringify(payload),
      });

      const ref = LearnovaAPI.escapeHtml(result.lead_reference);
      const msg = LearnovaAPI.escapeHtml(result.message);
      const ackStatus = result.email_automation && result.email_automation.student_acknowledgement;
      const emailNote =
        ackStatus === "sent"
          ? "An acknowledgement email has been sent to your inbox."
          : "Your enquiry is saved for administrator review.";

      showAlert(
        result.duplicate ? "info" : "success",
        `<strong>Reference ID: ${ref}</strong><br>${msg}<br><small class="text-muted">${emailNote}</small>`
      );

      if (!result.duplicate) {
        form.reset();
      }
    } catch (err) {
      showAlert("danger", LearnovaAPI.escapeHtml(err.message || "Unable to submit enquiry."));
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "Submit Enquiry";
    }
  });
});
