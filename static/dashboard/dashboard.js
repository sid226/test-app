(() => {
  const skillFormPanel = document.getElementById("skill-upload");
  if (skillFormPanel && window.location.hash === "#skill-upload") {
    const skillDetails = skillFormPanel.closest("details");
    if (skillDetails) {
      skillDetails.open = true;
      skillFormPanel.scrollIntoView({ block: "start" });
    }
  }

  const userElement = document.getElementById("auth-user-data");
  let user = null;
  if (userElement) {
    try {
      user = JSON.parse(userElement.textContent);
    } catch (error) {
      console.error("Could not read the authenticated user details.", error);
    }
  }

  const storageNotice = document.getElementById("toast");
  function readStoredEvents() {
    try {
      const saved = JSON.parse(localStorage.getItem("skillgovern.authEvents") || "[]");
      return Array.isArray(saved) ? saved : [];
    } catch (error) {
      console.error("Could not read Skill Govern sign-in activity from localStorage.", error);
      return [];
    }
  }

  function showStorageError(error) {
    console.error("Could not save Skill Govern sign-in activity to localStorage.", error);
    if (storageNotice) {
      storageNotice.textContent = "Browser storage is unavailable; sign-in activity could not be saved.";
      storageNotice.classList.add("show");
    }
  }

  function saveAuthEvent(action, authUser) {
    const timestamp = new Date().toISOString();
    const events = readStoredEvents();
    events.push({
      action,
      username: authUser.username,
      displayName: authUser.display_name,
      role: authUser.role,
      timestamp,
    });

    try {
      localStorage.setItem("skillgovern.authEvents", JSON.stringify(events.slice(-50)));
      return timestamp;
    } catch (error) {
      showStorageError(error);
      return null;
    }
  }

  if (user) {
    const currentSession = {
      username: user.username,
      displayName: user.display_name,
      role: user.role,
      loginAt: user.login_at,
    };

    try {
      const previousSession = JSON.parse(localStorage.getItem("skillgovern.currentSession") || "null");
      if (
        !previousSession ||
        previousSession.username !== currentSession.username ||
        previousSession.loginAt !== currentSession.loginAt
      ) {
        saveAuthEvent("login", currentSession);
      }
      localStorage.setItem("skillgovern.currentSession", JSON.stringify(currentSession));
    } catch (error) {
      showStorageError(error);
    }

    const profileName = document.getElementById("profile-name");
    const profileRole = document.getElementById("profile-role");
    const profileInitials = document.getElementById("profile-initials");
    if (profileName) profileName.textContent = user.display_name;
    if (profileRole) profileRole.textContent = user.role === "admin" ? "Administrator" : "User";
    if (profileInitials) {
      profileInitials.textContent = user.display_name
        .split(/\s+/)
        .map((part) => part[0])
        .join("")
        .slice(0, 2)
        .toUpperCase();
    }

    const logoutForms = document.querySelectorAll('form[action*="logout"]');
    logoutForms.forEach((logoutForm) => {
      logoutForm.addEventListener("submit", () => {
        saveAuthEvent("logout", currentSession);
        try {
          localStorage.removeItem("skillgovern.currentSession");
        } catch (error) {
          showStorageError(error);
        }
      });
    });
  }

  const search = document.getElementById("approval-search");
  const rows = Array.from(document.querySelectorAll("#approval-rows tr[data-search]"));
  const noResults = document.getElementById("no-results");

  if (search && noResults) {
    search.addEventListener("input", () => {
      const query = search.value.trim().toLowerCase();
      let visibleCount = 0;
      rows.forEach((row) => {
        const matches = row.dataset.search.includes(query);
        row.classList.toggle("hidden", !matches);
        if (matches) visibleCount += 1;
      });
      noResults.classList.toggle("hidden", visibleCount > 0);
    });
  }

  const toast = document.getElementById("toast");
  let toastTimer;
  document.querySelectorAll("[data-toast]").forEach((button) => {
    button.addEventListener("click", () => {
      if (!toast) return;
      toast.textContent = button.dataset.toast;
      toast.classList.add("show");
      window.clearTimeout(toastTimer);
      toastTimer = window.setTimeout(() => toast.classList.remove("show"), 2600);
    });
  });
})();
