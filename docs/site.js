(() => {
  "use strict";

  const lenses = {
    insight: {
      state: "INSIGHT",
      domain: "BOTTOM LINE",
      title: "What changed my understanding?",
      copy: "State the useful claim in plain language, then explain why it matters to the reader’s research intent.",
      evidence: "Bound to exact Source identity—not memory or a loose URL."
    },
    action: {
      state: "ACTION",
      domain: "DISPOSITION",
      title: "What should happen next?",
      copy: "Turn a useful observation into a deliberate choice: act, test, inspect separately, connect later, or decline to promote.",
      evidence: "A recommendation stays distinct from what the source directly supports."
    },
    evidence: {
      state: "EVIDENCE",
      domain: "TRACE",
      title: "Where did this come from?",
      copy: "Expose the source ID, digest, quotation, timestamp, transcript, or frame needed to inspect the interpretation.",
      evidence: "A mentioned URL remains uninspected until another operation admits it."
    },
    uncertainty: {
      state: "UNCERTAINTY",
      domain: "BOUNDARY",
      title: "What could make this wrong?",
      copy: "Name transcript gaps, visual dependence, missing context, speculation, contradiction, and the limits of the producing model.",
      evidence: "Valid structure supports review. It never certifies semantic truth."
    }
  };

  const tabs = Array.from(document.querySelectorAll("[data-lens]"));
  const panel = document.querySelector("#lens-panel");
  const state = document.querySelector("#lens-state");
  const domain = document.querySelector("#lens-domain");
  const title = document.querySelector("#lens-title");
  const copy = document.querySelector("#lens-copy");
  const evidence = document.querySelector("#lens-evidence");

  function selectLens(name, focus = false) {
    const lens = lenses[name];
    if (!lens || !state || !domain || !title || !copy || !evidence) return;
    tabs.forEach((tab) => {
      const active = tab.dataset.lens === name;
      tab.setAttribute("aria-selected", String(active));
      tab.tabIndex = active ? 0 : -1;
    });
    state.textContent = lens.state;
    domain.textContent = lens.domain;
    title.textContent = lens.title;
    copy.textContent = lens.copy;
    evidence.textContent = lens.evidence;
    const selected = tabs.find((tab) => tab.dataset.lens === name);
    if (panel && selected) panel.setAttribute("aria-labelledby", selected.id);
    if (focus && selected) selected.focus();
  }

  tabs.forEach((tab, index) => {
    tab.addEventListener("click", () => selectLens(tab.dataset.lens));
    tab.addEventListener("keydown", (event) => {
      if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
      event.preventDefault();
      let next = index;
      if (event.key === "ArrowRight") next = (index + 1) % tabs.length;
      if (event.key === "ArrowLeft") next = (index - 1 + tabs.length) % tabs.length;
      if (event.key === "Home") next = 0;
      if (event.key === "End") next = tabs.length - 1;
      selectLens(tabs[next].dataset.lens, true);
    });
  });

  const copyButton = document.querySelector("#copy-command");
  const copyStatus = document.querySelector("#copy-status");
  if (copyButton && copyStatus) {
    copyButton.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(copyButton.dataset.copy || "");
        copyStatus.textContent = "Command copied.";
      } catch (_error) {
        copyStatus.textContent = "Copy unavailable. Select the commands below.";
      }
    });
  }
})();
