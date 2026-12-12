// Page refresh interval in seconds
const MIN_DELAY_SEC = 65;
const MAX_DELAY_SEC = 95;

function sendToBackground(payload) {
  return new Promise((resolve) => {
    try {
      chrome.runtime.sendMessage(payload, (response) => {
        if (chrome.runtime.lastError) {
          resolve({
            ok: false,
            error: chrome.runtime.lastError.message,
          });
        } else {
          resolve(response || { ok: false, error: "Empty background response" });
        }
      });
    } catch (err) {
      resolve({ ok: false, error: err.message });
    }
  });
}

function showStatusBadge(text, isError = false) {
  const old = document.getElementById("ai-monitor-badge");
  if (old) old.remove();

  const badge = document.createElement("div");
  badge.id = "ai-monitor-badge";
  badge.style.cssText = `position:fixed;bottom:14px;left:14px;z-index:999999;background:${
    isError ? "#c92a2a" : "#108a00"
  };color:#fff;padding:8px 14px;border-radius:8px;font-family:sans-serif;font-size:13px;box-shadow:0 4px 12px rgba(0,0,0,0.25);`;
  badge.textContent = text;
  document.body.appendChild(badge);
}

function parseListings() {
  const cards = Array.from(
    document.querySelectorAll("article, .listing-card, [data-listing-card]")
  );
  const items = [];
  const pageSeen = new Set();

  for (const card of cards) {
    const linkEl = card.querySelector("a[href*=\"/listings/\"]");
    if (!linkEl) continue;

    const cleanUrl = linkEl.href.split("?")[0];
    const idMatch = cleanUrl.match(/\/([0-9a-zA-Z_-]+)$/);
    const itemId = idMatch ? idMatch[1] : cleanUrl;

    if (pageSeen.has(itemId)) continue;
    pageSeen.add(itemId);

    const title = linkEl.innerText.trim();
    const rawText = card.innerText || "";
    const lines = rawText
      .split("\n")
      .map((l) => l.trim())
      .filter(Boolean);

    const postedMatch = rawText.match(/Posted\s+[^\n·]+/i);
    const posted = postedMatch ? postedMatch[0].trim() : "Just now";

    const price =
      lines.find((l) => /^(\$|EUR|Fixed|Hourly)/i.test(l)) || "Not specified";

    if (/yesterday|days ago|weeks ago/i.test(posted)) continue;

    items.push({
      id: itemId,
      title,
      url: cleanUrl,
      posted,
      price,
      meta: "",
      fullText: lines.join(" | ").slice(0, 1600),
    });
  }

  return items;
}

async function runMonitor() {
  if (!/\/listings/.test(window.location.pathname)) {
    return;
  }

  showStatusBadge("🟡 Scanning feed...");

  let items = [];
  for (let i = 0; i < 15; i++) {
    items = parseListings();
    if (items.length > 0) break;
    await new Promise((r) => setTimeout(r, 1000));
  }

  const storageKey = "ai_monitor_seen_ids";
  const rawSaved = localStorage.getItem(storageKey);
  let lastError = null;

  if (items.length > 0) {
    if (!rawSaved) {
      const initialIds = items.map((i) => i.id);
      localStorage.setItem(storageKey, JSON.stringify(initialIds));
      const res = await sendToBackground({
        type: "SEND_TELEGRAM",
        htmlText: `🤖 <b>AI Web Monitor started!</b>\nIndexed ${items.length} baseline listings. New entries will be evaluated by Gemini AI and pushed here.`,
      });
      if (!res.ok) lastError = res.error;
    } else {
      const seenIds = new Set(JSON.parse(rawSaved));
      const freshItems = items.slice(0, 5).filter((i) => !seenIds.has(i.id));

      for (const item of freshItems.reverse()) {
        seenIds.add(item.id);
        showStatusBadge(`🧠 Analyzing: ${item.title.slice(0, 28)}...`);

        const res = await sendToBackground({
          type: "ANALYZE_AND_NOTIFY",
          item,
        });

        if (!res.ok && res.error) {
          lastError = res.error;
        }
      }

      const updatedList = Array.from(seenIds).slice(-200);
      localStorage.setItem(storageKey, JSON.stringify(updatedList));
    }
  }

  const delaySec =
    Math.floor(Math.random() * (MAX_DELAY_SEC - MIN_DELAY_SEC + 1)) +
    MIN_DELAY_SEC;

  if (lastError) {
    showStatusBadge(`🔴 Error: ${lastError}`, true);
  } else if (items.length === 0) {
    showStatusBadge(`🟡 No items found · retry in ${delaySec}s`);
  } else {
    showStatusBadge(`🟢 AI Monitor active · next scan in ${delaySec}s`);
  }

  setTimeout(() => {
    window.location.reload();
  }, delaySec * 1000);
}

runMonitor();