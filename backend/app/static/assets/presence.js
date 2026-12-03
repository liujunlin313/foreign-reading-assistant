(() => {
  // Guests choosing a book and signed-in readers both keep this deployment awake.
  function heartbeat() {
    if (!navigator.onLine) return;
    fetch("/api/v1/system/presence", {
      method: "POST", credentials: "omit", keepalive: true,
      headers: {"X-Reader-Page": "1"}
    }).catch(() => {});
  }
  heartbeat();
  setInterval(heartbeat, 20000);
  for (const event of ["pageshow", "pagehide", "online"]) {
    window.addEventListener(event, heartbeat);
  }
  document.addEventListener("visibilitychange", heartbeat);
})();
