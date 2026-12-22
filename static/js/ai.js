// EuropeTravel: the AI assistant, as a conversation.
//
// The traveller chats. The assistant updates the search (filters, month, starting
// city, distance, countries), asks one helpful question at a time, explains
// things when the traveller is unsure, and can write a day-by-day route for a
// region. The chat is kept in this browser (localStorage) so it survives a reload.
//
// Everything goes through Flask (/api/ai/chat, /api/ai/plan, /api/ai/explain),
// which asks the FastAPI AI service. The page never sees the API key.
(function () {
  "use strict";

  const ET = window.ET;
  if (!ET) return;
  const { state, on, h, api } = ET;

  const thread = document.getElementById("ai-thread");
  const suggestionsBox = document.getElementById("ai-suggestions");
  const form = document.getElementById("ai-form");
  const input = document.getElementById("ai-input");
  const submit = document.getElementById("ai-submit");
  const status = document.getElementById("ai-status");
  const examples = document.getElementById("ai-examples");
  const reset = document.getElementById("ai-reset");
  const daysSelect = document.getElementById("ai-days");
  if (!thread || !form || !input || !submit || !status) return;

  const STORE_KEY = "et-ai-chat-v1";
  const MAX_KEPT = 30;
  const GREETING =
    "Hi! Tell me about the trip you have in mind. Not sure yet? Just say so and I'll ask a few simple questions and explain as we go.";

  // One chat message: { role: "user" | "assistant", content, extra? }
  // extra (assistant only): understood, notice, warning, source, suggestions, candidates, ready, plan
  let chat = { messages: [], asked: [] };
  let busy = false;

  // ---------- Remembering the chat ----------

  function load() {
    try {
      const saved = JSON.parse(localStorage.getItem(STORE_KEY) || "null");
      if (saved && Array.isArray(saved.messages) && Array.isArray(saved.asked)) {
        chat = {
          messages: saved.messages.filter((m) => m && (m.role === "user" || m.role === "assistant") && typeof m.content === "string"),
          asked: saved.asked.filter((topic) => typeof topic === "string"),
        };
        if (Number.isInteger(saved.days) && daysSelect) daysSelect.value = String(saved.days);
      }
    } catch (error) {
      chat = { messages: [], asked: [] };
    }
  }

  function save() {
    try {
      localStorage.setItem(
        STORE_KEY,
        JSON.stringify({ messages: chat.messages.slice(-MAX_KEPT), asked: chat.asked, days: days() })
      );
    } catch (error) {
      /* private window or blocked storage: the chat simply isn't kept */
    }
  }

  // ---------- Small helpers ----------

  function days() {
    const value = daysSelect ? Number(daysSelect.value) : 0;
    return Number.isInteger(value) && value >= 1 && value <= 7 ? value : null;
  }

  // The reply and the route follow the language the traveller writes in.
  function language() {
    const written = chat.messages.filter((m) => m.role === "user").slice(-3).map((m) => m.content).join(" ");
    return /[çğıöşüÇĞİÖŞÜ]/.test(written) || /\b(bir yer|tatil|sıcak|sakin|deniz|mayıs|yaz|kış|merhaba|rota)\b/i.test(written) ? "tr" : "en";
  }

  function postJson(path, body) {
    return api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  }

  // What the page shows right now, so the chat always starts from it (the traveller may have moved a filter by hand).
  function currentChoices() {
    return {
      filters: Object.assign({}, state.filters),
      month: state.month,
      origin: state.origin,
      max_km: state.origin ? state.maxKm : null,
      countries: state.countries.slice(),
    };
  }

  function sourceNote(extra) {
    const parts = [];
    if (extra.source === "rules") parts.push("Simple question flow (no AI)");
    if (extra.warning) parts.push(extra.warning);
    return parts.map((part) => part.replace(/\.$/, "")).join(". ");
  }

  // ---------- Drawing the chat ----------

  function planText(plan) {
    const lines = [plan.title, "", plan.intro, plan.best_time, ""];
    plan.days.forEach((day, index) => {
      lines.push(dayLabel(day.title, index));
      day.stops.forEach((stop) => lines.push("  - " + stop.name + (stop.note ? ": " + stop.note : "")));
      if (day.tip) lines.push("  Tip: " + day.tip);
    });
    if (plan.tips.length) lines.push("", "Tips:", ...plan.tips.map((tip) => "  - " + tip));
    return lines.filter((line, i) => line !== "" || lines[i - 1] !== "").join("\n").trim();
  }

  // "Day 2: Seville". Titles that already start with a day number are left as they are.
  function dayLabel(title, index) {
    if (/^(day\s*\d|\d+\.\s*gün)/i.test(title || "")) return title;
    const tr = language() === "tr";
    return (tr ? index + 1 + ". gün" : "Day " + (index + 1)) + (title ? ": " + title : "");
  }

  function renderPlan(plan, info) {
    const copy = h("button", { type: "button", class: "ai-copy" }, "Copy route");
    copy.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(planText(plan));
        copy.textContent = "Copied";
      } catch (error) {
        copy.textContent = "Couldn't copy";
      }
    });
    const note =
      info.source === "ai"
        ? "Written by AI from this app's data. Check opening times and prices before you travel."
        : "A basic route built from this app's data (no AI)." + (info.warning ? " " + info.warning : "");
    return h(
      "div",
      { class: "ai-plan" },
      plan.title ? h("h4", {}, plan.title) : "",
      plan.intro ? h("p", { class: "ai-plan__intro" }, plan.intro) : "",
      plan.best_time ? h("p", { class: "ai-plan__time" }, plan.best_time) : "",
      h(
        "ol",
        { class: "ai-plan__days" },
        plan.days.map((day, index) =>
          h(
            "li",
            {},
            h("strong", {}, dayLabel(day.title, index)),
            h("ul", {}, day.stops.map((stop) => h("li", {}, h("b", {}, stop.name), stop.note ? " — " + stop.note : ""))),
            day.tip ? h("p", { class: "ai-plan__tip" }, "Tip: " + day.tip) : ""
          )
        )
      ),
      plan.tips.length ? h("ul", { class: "ai-plan__tips" }, plan.tips.map((tip) => h("li", {}, tip))) : "",
      h("div", { class: "ai-plan__actions" }, copy),
      h("p", { class: "fineprint" }, note)
    );
  }

  function renderMessage(message, isLatest) {
    const extra = message.extra || {};
    const children = [h("p", { class: "ai-msg__text" }, message.content)];
    if (message.role === "assistant") {
      if (extra.notice) children.push(h("p", { class: "ai-notice" }, extra.notice));
      if (isLatest && extra.understood && extra.understood.length) {
        children.push(
          h("p", { class: "ai-label" }, "Your search so far:"),
          h("ul", { class: "ai-chips" }, extra.understood.map((phrase) => h("li", { class: "ai-chip" }, phrase)))
        );
      }
      if (extra.plan) children.push(renderPlan(extra.plan, extra));
      else if (isLatest && sourceNote(extra)) children.push(h("p", { class: "fineprint" }, sourceNote(extra)));
    }
    return h("div", { class: "ai-msg ai-msg--" + message.role }, children);
  }

  function renderSuggestions() {
    const last = chat.messages[chat.messages.length - 1];
    const extra = last && last.role === "assistant" ? last.extra || {} : {};
    const buttons = [];
    (extra.suggestions || []).forEach((text) => {
      buttons.push(h("button", { type: "button", class: "ai-suggestion", onclick: () => send(text) }, text));
    });
    if (extra.ready || extra.plan) {
      (extra.candidates || []).forEach((candidate) => {
        buttons.push(
          h(
            "button",
            { type: "button", class: "ai-suggestion ai-suggestion--plan", onclick: () => planRoute(candidate.id, candidate.name) },
            "Plan a route: " + candidate.name + " (" + candidate.score + "%)"
          )
        );
      });
    }
    suggestionsBox.replaceChildren(...buttons);
  }

  function render() {
    const last = chat.messages.length - 1;
    thread.replaceChildren(
      h("div", { class: "ai-msg ai-msg--assistant" }, h("p", { class: "ai-msg__text" }, GREETING)),
      ...chat.messages.map((message, index) => renderMessage(message, index === last))
    );
    thread.scrollTop = thread.scrollHeight;
    renderSuggestions();
    if (reset) reset.hidden = chat.messages.length === 0;
    if (examples) examples.hidden = chat.messages.length > 0;
  }

  function showTyping(text) {
    thread.append(h("div", { class: "ai-msg ai-msg--assistant ai-msg--typing" }, h("p", { class: "ai-msg__text" }, text)));
    thread.scrollTop = thread.scrollHeight;
    suggestionsBox.replaceChildren();
  }

  function setBusy(value) {
    busy = value;
    submit.disabled = value;
    input.disabled = value;
  }

  // ---------- Talking to the assistant ----------

  async function send(text) {
    text = (text || "").trim();
    if (!text || busy) return;
    status.textContent = "";
    chat.messages.push({ role: "user", content: text });
    input.value = "";
    render();
    showTyping("Thinking…");
    setBusy(true);
    try {
      const result = await postJson("/api/ai/chat", {
        messages: chat.messages.map((m) => ({ role: m.role, content: m.content })),
        choices: currentChoices(),
        asked: chat.asked,
        days: days(),
      });
      if (result.topic) chat.asked.push(result.topic);
      if (result.days && daysSelect) daysSelect.value = String(result.days);
      if (result.understood.length > 0) {
        const c = result.choices;
        await ET.applyState({
          filters: c.filters,
          presetId: null,
          month: c.month,
          origin: c.origin,
          maxKm: c.maxKm,
          countries: c.countries,
        });
      }
      chat.messages.push({
        role: "assistant",
        content: result.reply,
        extra: {
          source: result.source,
          warning: result.warning,
          notice: result.notice,
          understood: result.understood,
          suggestions: result.suggestions,
          candidates: result.candidates,
          ready: result.ready,
        },
      });
      save();
      render();
      if (result.wants_plan && result.region_id) await planRoute(result.region_id, null);
    } catch (error) {
      chat.messages.pop(); // the question was not answered: let the traveller send it again
      input.value = text;
      status.textContent = "Something went wrong. " + error.message;
      render();
    } finally {
      setBusy(false);
      input.focus();
    }
  }

  async function planRoute(regionId, name) {
    if (busy) return;
    const label = name || (state.names[regionId] ? state.names[regionId].name : "this region");
    chat.messages.push({ role: "user", content: "Plan a route: " + label });
    render();
    showTyping("Planning your route…");
    setBusy(true);
    try {
      const result = await postJson("/api/ai/plan", {
        region_id: regionId,
        choices: currentChoices(),
        days: days() || 3,
        lang: language(),
      });
      const last = [...chat.messages].reverse().find((m) => m.role === "assistant");
      chat.messages.push({
        role: "assistant",
        content: "Here is a " + result.days + "-day route for " + result.region.name + ", " + result.region.country + ".",
        extra: {
          source: result.source,
          warning: result.warning,
          plan: result.plan,
          // Keep the buttons, so another region can be planned right after.
          candidates: last && last.extra ? last.extra.candidates : [],
        },
      });
      save();
      render();
    } catch (error) {
      chat.messages.pop();
      status.textContent = "Couldn't plan the route. " + error.message;
      render();
    } finally {
      setBusy(false);
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!input.value.trim()) {
      status.textContent = "Write something first, or tap one of the examples.";
      return;
    }
    send(input.value);
  });

  // Enter sends, Shift+Enter makes a new line.
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      form.requestSubmit();
    }
  });

  if (examples) {
    examples.querySelectorAll("button[data-example]").forEach((button) => {
      button.addEventListener("click", () => send(button.dataset.example));
    });
  }

  if (daysSelect) daysSelect.addEventListener("change", save);

  if (reset) {
    reset.addEventListener("click", () => {
      chat = { messages: [], asked: [] };
      status.textContent = "";
      save();
      render();
    });
  }

  // ---------- Buttons on the region card ----------

  function regionSection(region) {
    const output = h("div", { class: "ai-explain__output", "aria-live": "polite" });
    const explain = h("button", { type: "button", class: "action-button ai-explain__button" }, "Why this region?");
    const plan = h("button", { type: "button", class: "action-button ai-explain__button" }, "Plan a route");

    async function run(button, work) {
      explain.disabled = plan.disabled = true;
      output.replaceChildren(h("p", { class: "fineprint" }, "Thinking…"));
      try {
        output.replaceChildren(await work());
      } catch (error) {
        output.replaceChildren(h("p", { class: "fineprint" }, "That didn't work. " + error.message));
      } finally {
        explain.disabled = plan.disabled = false;
      }
    }

    explain.addEventListener("click", () =>
      run(explain, async () => {
        const result = await postJson("/api/ai/explain", {
          region_id: region.id,
          filters: state.filters,
          month: state.month,
          threshold: state.threshold,
          origin: state.origin,
          max_km: state.origin ? state.maxKm : null,
          lang: language(),
        });
        const note = result.source === "ai" ? "Written by AI from this app's data." : "Plain summary from this app's data (no AI).";
        return h("div", {}, h("p", { class: "ai-answer" }, result.text), h("p", { class: "fineprint" }, note + (result.warning ? " " + result.warning : "")));
      })
    );

    plan.addEventListener("click", () =>
      run(plan, async () => {
        const result = await postJson("/api/ai/plan", {
          region_id: region.id,
          choices: currentChoices(),
          days: days() || 3,
          lang: language(),
        });
        return renderPlan(result.plan, result);
      })
    );

    return h(
      "section",
      { "data-section": "ai-explain", class: "ai-explain" },
      h("h3", {}, "Ask the assistant"),
      h("p", { class: "fineprint" }, "How well does this region fit what you chose? Or get a route for it (trip length is set in the chat box)."),
      h("div", { class: "ai-explain__buttons" }, explain, plan),
      output
    );
  }

  on("region:render", ({ region, body }) => {
    const summary = body.findIndex((node) => node.dataset && node.dataset.section === "summary");
    body.splice(summary + 1, 0, regionSection(region));
  });

  load();
  render();
})();
