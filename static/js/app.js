/* CollabMatch front end: swipe deck, AI pitch sheet, match screen, chat. */
(() => {
  const $ = (sel, root = document) => root.querySelector(sel);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));

  async function api(url, body) {
    const opts = body === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    };
    const res = await fetch(url, opts);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
    return data;
  }

  function toast(text) {
    const t = $("#toast");
    if (!t) return;
    t.textContent = text;
    t.classList.add("show");
    clearTimeout(t._timer);
    t._timer = setTimeout(() => t.classList.remove("show"), 2200);
  }

  /* ---------------- swipe deck ---------------- */
  function Deck({ el, cards, render, onDecide, empty }) {
    let queue = cards.slice();
    let busy = false;
    const history = [];

    function setStamps(node, like, nope) {
      node.style.setProperty("--like", like);
      node.style.setProperty("--nope", nope);
    }

    function fly(node, dir, dy = 0) {
      const x = dir === "right" ? 1 : -1;
      setStamps(node, dir === "right" ? 1 : 0, dir === "left" ? 1 : 0);
      node.style.transition = "transform .45s ease-in, opacity .45s ease-in";
      node.style.transform = `translate(${x * 640}px, ${dy + 40}px) rotate(${x * 28}deg)`;
      node.style.opacity = "0";
    }

    function attachDrag(node) {
      let sx = 0, sy = 0, dx = 0, dy = 0, active = false;
      node.addEventListener("pointerdown", (e) => {
        if (busy || (e.pointerType === "mouse" && e.button !== 0)) return;
        active = true; sx = e.clientX; sy = e.clientY; dx = dy = 0;
        node.setPointerCapture(e.pointerId);
        node.classList.add("dragging");
      });
      node.addEventListener("pointermove", (e) => {
        if (!active) return;
        dx = e.clientX - sx; dy = e.clientY - sy;
        node.style.transform = `translate(${dx}px, ${dy}px) rotate(${dx / 16}deg)`;
        setStamps(node, Math.max(0, Math.min(1, dx / 100)), Math.max(0, Math.min(1, -dx / 100)));
      });
      const end = () => {
        if (!active) return;
        active = false;
        node.classList.remove("dragging");
        if (dx > 100) decide("right", dy);
        else if (dx < -100) decide("left", dy);
        else { node.style.transform = ""; setStamps(node, 0, 0); }
      };
      node.addEventListener("pointerup", end);
      node.addEventListener("pointercancel", end);
    }

    function draw(enter = false) {
      el.innerHTML = "";
      if (!queue.length) { el.innerHTML = empty(); return; }
      queue.slice(0, 3).reverse().forEach((card, i, arr) => {
        const depth = arr.length - 1 - i;
        const node = document.createElement("article");
        node.className = "card" + (depth ? ` behind-${depth}` : "");
        node.innerHTML = `<div class="stamp like">INTERESTED</div><div class="stamp nope">PASS</div>${render(card)}`;
        el.appendChild(node);
        if (!depth) {
          node.dataset.top = "1";
          attachDrag(node);
          if (enter) {
            node.style.transition = "none";
            node.style.transform = "translateY(30px) scale(.9)";
            node.style.opacity = "0";
            requestAnimationFrame(() => requestAnimationFrame(() => {
              node.style.transition = ""; node.style.transform = ""; node.style.opacity = "";
            }));
          }
        }
      });
    }

    async function decide(dir, dy = 0) {
      if (busy || !queue.length) return;
      busy = true;
      const node = el.querySelector('[data-top="1"]');
      const card = queue[0];
      fly(node, dir, dy);
      await wait(260);
      queue.shift();
      draw();
      let result = "done";
      try { result = await onDecide(card, dir); } catch (err) { toast(err.message); result = "return"; }
      if (result === "return") { queue.unshift(card); draw(true); }
      else if (dir === "left") history.push(card);
      busy = false;
    }

    function undo() {
      if (busy || !history.length) return toast("Nothing to undo");
      queue.unshift(history.pop());
      draw(true);
    }

    document.addEventListener("keydown", (e) => {
      if (document.querySelector(".backdrop.open, .match.open")) return;
      if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) return;
      if (e.key === "ArrowRight") decide("right");
      if (e.key === "ArrowLeft") decide("left");
    });

    draw(true);
    return { decide, undo };
  }

  /* ---------------- match overlay ---------------- */
  function showMatch({ a, b, text, chatUrl }) {
    const m = $("#match");
    $("#matchA").textContent = a;
    $("#matchB").textContent = b;
    $("#matchText").textContent = text;
    $("#matchChat").href = chatUrl;
    const conf = $("#confetti");
    conf.innerHTML = "";
    const colors = ["#7C5CFF", "#FF4F9A", "#A28BFF", "#FFFFFF", "#FFC2DD"];
    for (let i = 0; i < 46; i++) {
      const p = document.createElement("i");
      p.style.left = Math.random() * 100 + "%";
      p.style.background = colors[i % colors.length];
      p.style.animationDelay = Math.random() * 0.6 + "s";
      p.style.animationDuration = 1.8 + Math.random() * 1.4 + "s";
      conf.appendChild(p);
    }
    m.classList.add("open");
    $("#matchClose").onclick = () => m.classList.remove("open");
  }

  const gradient = (id) => `g${id % 6}`;
  const initials = (text, n = 2) => text.split(/\s+/)
    .filter((w) => !["of", "the", "and", "for", "&"].includes(w.toLowerCase()))
    .slice(0, n).map((w) => w[0]).join("").toUpperCase();

  /* ---------------- student: swipe on businesses ---------------- */
  async function studentDeck(cfg) {
    const sel = $("#eventSelect");
    sel.addEventListener("change", () => { location.href = `${cfg.discoverUrl}?event=${sel.value}`; });

    const deckEl = $("#deck");
    deckEl.innerHTML = `<div class="empty"><div class="big-emoji">✨</div><h3>Finding your best matches…</h3></div>`;
    const cards = await api(`/api/deck?event_id=${cfg.eventId}`);
    const top = cards.length ? cards[0].score : 1;
    // Show the rule-based score as a match % relative to the best fit in this deck
    const pct = (score) => Math.round(55 + 44 * score / top);

    const render = (b) => {
      const fits = b.reasons.find((r) => r.startsWith("Offers "));
      const fitChips = fits ? fits.slice(7).split(", ").map((o) => `<span class="chip pink">${esc(o)}</span>`).join("") : "";
      return `
        <div class="hero ${gradient(b.id)}">
          <span class="emoji">${esc(b.emoji)}</span>
          <span class="tl badge">${pct(b.score)}% match</span>
          ${b.past_sponsor ? '<span class="tr badge">★ Past sponsor</span>' : ""}
        </div>
        <div class="body">
          <div><h2>${esc(b.name)}</h2><div class="meta">${esc(b.category)} · ${b.miles} mi away · ${esc(b.contact)}</div></div>
          <p class="about">${esc(b.about)}</p>
          <div class="why">Why it fits</div>
          <div class="chips">${fitChips}${b.targets_students ? '<span class="chip">Markets to students</span>' : ""}</div>
        </div>`;
    };

    const empty = () => `<div class="empty"><div class="big-emoji">🎉</div><h3>You’ve seen everyone</h3>
      <p>Every business that fits this event is in your deck history. Check your matches, or post another event.</p>
      <a class="btn ghost" href="/matches">See matches</a></div>`;

    const sheet = $("#sheet");
    const body = $("#sheetBody");
    let resolveSheet = null;

    function closeSheet(result) {
      sheet.classList.remove("open");
      if (resolveSheet) { resolveSheet(result); resolveSheet = null; }
    }
    sheet.addEventListener("click", (e) => { if (e.target === sheet) closeSheet("return"); });

    async function loadDraft(b) {
      body.innerHTML = `<div class="shimmer"><span class="label">✨ Writing a pitch for ${esc(b.name)}…</span>${"<i></i>".repeat(9)}</div>`;
      let d;
      try { d = await api("/api/draft", { event_id: cfg.eventId, business_id: b.id }); }
      catch (err) { d = { draft: "", source: "template", reason: err.message }; }
      const badge = d.source === "gemini"
        ? `<div class="ai-badge">✨ Written by Gemini (${esc(d.model)}). Edit anything before sending.</div>`
        : `<div class="ai-badge warn">⚠️ AI unavailable, so this is a template. ${esc(d.reason || "")}</div>`;
      body.innerHTML = `${badge}
        <textarea id="pitchText" aria-label="Your pitch">${esc(d.draft)}</textarea>
        <p class="note">Check every detail. AI can get facts wrong, and you’re the one sending it.</p>
        <div class="row">
          <button class="btn ghost" id="btnRegen">↻ Regenerate</button>
          <button class="btn primary" id="btnSend">Send pitch</button>
        </div>
        <button class="btn block" id="btnCancel" style="background:none;color:var(--ink-soft);height:44px;margin-top:6px">Cancel</button>`;
      $("#btnRegen").onclick = () => loadDraft(b);
      $("#btnCancel").onclick = () => closeSheet("return");
      $("#btnSend").onclick = async () => {
        const message = $("#pitchText").value.trim();
        if (!message) return toast("Write a message first");
        $("#btnSend").disabled = true;
        try {
          const r = await api("/api/pitch", { event_id: cfg.eventId, business_id: b.id, message, source: d.source });
          const sent = $("#statSent");
          sent.textContent = Number(sent.textContent) + 1;
          closeSheet("done");
          if (r.match) {
            showMatch({ a: initials(cfg.club), b: b.emoji, chatUrl: r.chat_url,
                        text: `${b.name} already liked your event. Say hi and work out the details.` });
          } else toast(`Pitch sent to ${b.name} 💌`);
        } catch (err) { toast(err.message); $("#btnSend").disabled = false; }
      };
    }

    function openSheet(b) {
      $("#sheetEmoji").textContent = b.emoji;
      $("#sheetTitle").textContent = `Pitch to ${b.name}`;
      $("#sheetContact").textContent = `To ${b.contact}`;
      sheet.classList.add("open");
      loadDraft(b);
      return new Promise((resolve) => { resolveSheet = resolve; });
    }

    const deck = Deck({
      el: deckEl, cards, render, empty,
      onDecide: async (b, dir) => {
        if (dir === "left") {
          await api("/api/swipe", { event_id: cfg.eventId, business_id: b.id, liked: false });
          return "done";
        }
        return openSheet(b);
      },
    });
    $("#btnLike").onclick = () => deck.decide("right");
    $("#btnPass").onclick = () => deck.decide("left");
    $("#btnUndo").onclick = () => deck.undo();
  }

  /* ---------------- business: swipe on events ---------------- */
  async function businessDeck(cfg) {
    const deckEl = $("#deck");
    const cards = await api("/api/business/deck");
    const render = (e) => {
      const needs = e.needs.map((n) => `<span class="chip ${e.fits.includes(n) ? "pink" : ""}">${esc(n)}</span>`).join("");
      return `
        <div class="hero ${gradient(e.id)}" style="height:${e.pitch ? 130 : 170}px">
          <span class="emoji" style="font-family:var(--font-head);font-weight:800;color:#fff;font-size:72px">${esc(initials(e.club, 3))}</span>
          <span class="tl badge">${esc(e.date)}</span>
          ${e.pitch ? '<span class="tr badge">💌 Sent you a pitch</span>' : ""}
        </div>
        <div class="body">
          <div><h2>${esc(e.name)}</h2><div class="meta">${esc(e.club)} · ~${e.attendance} students</div></div>
          ${e.pitch ? `<div class="why">Their pitch</div><div class="pitch-box">${esc(e.pitch)}</div>`
                    : `<p class="about">${esc(e.description)}</p>`}
          <div class="why">They need · you offer the pink ones</div>
          <div class="chips">${needs}</div>
          <div class="meta">Sponsors get: ${esc(e.perks)}</div>
        </div>`;
    };
    const empty = () => `<div class="empty"><div class="big-emoji">📭</div><h3>You’re all caught up</h3>
      <p>New events and pitches from student clubs will show up here.</p><a class="btn ghost" href="/matches">See matches</a></div>`;
    const deck = Deck({
      el: deckEl, cards, render, empty,
      onDecide: async (e, dir) => {
        const r = await api("/api/business/swipe", { event_id: e.id, liked: dir === "right" });
        if (r.match) {
          showMatch({ a: initials(e.club), b: cfg.emoji, chatUrl: r.chat_url,
                      text: `${e.club} wants ${cfg.name} at ${e.name}. Start the conversation.` });
        } else if (dir === "right") toast(`Interest sent to ${e.club}`);
        return "done";
      },
    });
    $("#btnLike").onclick = () => deck.decide("right");
    $("#btnPass").onclick = () => deck.decide("left");
  }

  /* ---------------- chat ---------------- */
  function chat(cfg) {
    const thread = $("#thread");
    const scroll = () => { thread.scrollTop = thread.scrollHeight; };
    let count = thread.querySelectorAll(".bubble.me, .bubble.them").length;
    scroll();

    $("#composer").addEventListener("submit", async (e) => {
      e.preventDefault();
      const input = $("#msg");
      const text = input.value.trim();
      if (!text) return;
      input.value = "";
      try {
        await api(cfg.url, { body: text });
        thread.insertAdjacentHTML("beforeend", `<div class="bubble me">${esc(text)}</div>`);
        count += 1;
        scroll();
      } catch (err) { toast(err.message); input.value = text; }
    });

    const btn = $("#btnConfirm");
    if (btn) btn.onclick = async () => {
      await api(cfg.confirmUrl, {});
      $("#confirmBar").innerHTML = `<span>✅ <b>Confirmed:</b> ${esc(cfg.biz)} is sponsoring ${esc(cfg.event)}.</span>`;
      thread.insertAdjacentHTML("beforeend", `<div class="sysmsg">Sponsorship confirmed 🎉</div>`);
      scroll();
    };

    // Pick up replies from the other side every few seconds
    setInterval(async () => {
      try {
        const data = await api(cfg.url);
        if (data.messages.length > count) {
          data.messages.slice(count).forEach((m) => {
            thread.insertAdjacentHTML("beforeend",
              `<div class="bubble ${m.sender === data.role ? "me" : "them"}">${esc(m.body)}</div>`);
          });
          count = data.messages.length;
          scroll();
        }
      } catch (_) { /* offline for a moment; try again next tick */ }
    }, 4000);
  }

  /* ---------------- business picker search ---------------- */
  function bizSearch() {
    const input = $("#bizSearch");
    input.addEventListener("input", () => {
      const q = input.value.trim().toLowerCase();
      document.querySelectorAll("#bizList .item").forEach((it) => {
        it.style.display = it.dataset.name.includes(q) ? "" : "none";
      });
    });
  }

  window.CM = { studentDeck, businessDeck, chat, bizSearch };
})();
