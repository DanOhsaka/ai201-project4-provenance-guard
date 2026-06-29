const ATTRIBUTION_LABELS = {
  likely_ai: "Likely AI",
  likely_human: "Likely Human",
  uncertain: "Uncertain",
};

const SAMPLE_TEXTS = {
  likely_ai:
    "Artificial intelligence represents a transformative paradigm shift in modern society. " +
    "It is important to note that while the benefits of AI are numerous, it is equally " +
    "essential to consider the ethical implications. Furthermore, stakeholders across " +
    "various sectors must collaborate to ensure responsible deployment.",
  likely_human:
    "ok so i finally tried that new ramen place downtown and honestly? " +
    "underwhelming. the broth was fine but they put WAY too much sodium in it and " +
    "i was thirsty for like three hours after. my friend got the spicy version and " +
    "said it was better. probably won't go back unless someone drags me there",
  formal_human:
    "The relationship between monetary policy and asset price inflation has been " +
    "extensively studied in the literature. Central banks face a fundamental tension " +
    "between their mandate for price stability and the unintended consequences of " +
    "prolonged low interest rates on equity and real estate valuations.",
  edited_ai:
    "I've been thinking a lot about remote work lately. There are genuine tradeoffs — " +
    "flexibility and no commute on one side, isolation and blurred work-life boundaries " +
    "on the other. Studies show productivity varies widely by individual and role type.",
};

function formatTime(iso) {
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

function setBar(el, value) {
  el.style.width = `${Math.round(value * 100)}%`;
}

function showResult(data) {
  const resultsRow = document.getElementById("results-row");
  const card = document.getElementById("result-card");
  const appealCard = document.getElementById("appeal-card");
  const badge = document.getElementById("attribution-badge");
  const labelBox = document.getElementById("label-box");

  resultsRow.classList.remove("hidden");
  document.getElementById("appeal-success").classList.add("hidden");

  badge.textContent = ATTRIBUTION_LABELS[data.attribution] || data.attribution;
  badge.className = `attribution-badge ${data.attribution}`;

  labelBox.className = `label-box ${data.attribution}`;
  document.getElementById("label-text").textContent = data.label;
  document.getElementById("confidence-value").textContent = data.confidence.toFixed(2);
  setBar(document.getElementById("confidence-meter"), data.confidence);

  document.getElementById("llm-score").textContent = data.llm_score.toFixed(2);
  document.getElementById("stylo-score").textContent = data.stylometry_score.toFixed(2);
  setBar(document.getElementById("llm-bar"), data.llm_score);
  setBar(document.getElementById("stylo-bar"), data.stylometry_score);

  document.getElementById("content-id").textContent = data.content_id;
  card.dataset.contentId = data.content_id;
}

async function loadLog() {
  const container = document.getElementById("log-entries");
  container.innerHTML = '<p class="loading">Loading entries…</p>';

  try {
    const res = await fetch("/log");
    const data = await res.json();
    const entries = data.entries || [];

    if (!entries.length) {
      container.innerHTML = '<p class="empty">No audit entries yet. Submit some text above.</p>';
      return;
    }

    container.innerHTML = entries
      .slice()
      .reverse()
      .map((entry) => {
        const isAppeal = entry.event_type === "appeal";
        const attr = isAppeal ? entry.original_attribution : entry.attribution;
        const conf = isAppeal ? entry.original_confidence : entry.confidence;

        return `
          <article class="log-entry ${isAppeal ? "appeal" : "classification"}">
            <div class="log-entry-top">
              <span class="log-type">${isAppeal ? "Appeal" : "Classification"}</span>
              ${attr ? `<span class="log-attribution ${attr}">${ATTRIBUTION_LABELS[attr] || attr}</span>` : ""}
            </div>
            <div class="log-detail">
              ${isAppeal
                ? `<strong>Reasoning:</strong> ${entry.appeal_reasoning}`
                : `<strong>Creator:</strong> ${entry.creator_id} · <strong>Confidence:</strong> ${conf}`}
              <br />
              <strong>ID:</strong> ${entry.content_id.slice(0, 8)}…
              ${!isAppeal ? `<br />LLM ${entry.llm_score} · Stylometry ${entry.stylometry_score}` : ""}
            </div>
            <div class="log-time">${formatTime(entry.timestamp)}</div>
          </article>
        `;
      })
      .join("");
  } catch {
    container.innerHTML = '<p class="error-msg">Could not load audit log.</p>';
  }
}

document.getElementById("submit-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = document.getElementById("submit-btn");
  btn.disabled = true;
  btn.textContent = "Analyzing…";

  try {
    const res = await fetch("/submit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text: document.getElementById("content-text").value.trim(),
        creator_id: document.getElementById("creator-id").value.trim(),
      }),
    });

    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Submit failed");

    showResult(data);
    loadLog();
  } catch (err) {
    alert(err.message || "Something went wrong. Is the server running?");
  } finally {
    btn.disabled = false;
    btn.textContent = "Analyze Attribution";
  }
});

document.getElementById("appeal-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const contentId = document.getElementById("result-card").dataset.contentId;
  if (!contentId) return;

  try {
    const res = await fetch("/appeal", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        content_id: contentId,
        creator_reasoning: document.getElementById("appeal-reasoning").value.trim(),
      }),
    });

    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Appeal failed");

    const msg = document.getElementById("appeal-success");
    msg.textContent = data.message;
    msg.classList.remove("hidden");
    document.getElementById("appeal-form").reset();
    loadLog();
  } catch (err) {
    alert(err.message || "Appeal failed.");
  }
});

document.getElementById("refresh-log").addEventListener("click", loadLog);

document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    const key = chip.dataset.sample;
    const text = SAMPLE_TEXTS[key];
    if (!text) return;

    document.getElementById("content-text").value = text;
    document.querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
    chip.classList.add("active");

    const creatorInput = document.getElementById("creator-id");
    if (!creatorInput.value.trim()) {
      creatorInput.value = "demo-user";
    }

    document.getElementById("content-text").focus();
  });
});

loadLog();
