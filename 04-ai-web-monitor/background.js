const BOT_TOKEN = "YOUR_TELEGRAM_BOT_TOKEN";
const CHAT_ID = "YOUR_TELEGRAM_CHAT_ID";
const GEMINI_API_KEY = "YOUR_GEMINI_API_KEY";

const GEMINI_MODELS = ["gemini-2.5-flash"];

// true = send only MATCH and REVIEW items to Telegram; false = send all
const ONLY_SEND_RELEVANT = true;

const SYSTEM_PROMPT = `
You are an automated web-listing analyst. Evaluate each new catalog entry and classify its relevance based on target business criteria.

CLASSIFICATION RULES:
- "MATCH": directly matches target categories (data extraction, Excel/CSV automation, Python scripting, B2B research) with a valid budget and clear requirements.
- "REVIEW": potentially relevant, but requires manual verification of scope or details.
- "SKIP": unrelated domain, unsupported languages, spam, or below minimum budget threshold.

Return STRICT JSON with no markdown wrapper:
{
  "verdict": "MATCH" | "REVIEW" | "SKIP",
  "reason": "Short 2-3 point explanation of the classification",
  "summary": "Concise 2-sentence action summary or empty string for SKIP"
}
`;

const esc = (str) =>
  String(str || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");

async function sendTelegram(htmlText) {
  try {
    const res = await fetch(
      `https://api.telegram.org/bot${BOT_TOKEN}/sendMessage`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          chat_id: CHAT_ID,
          text: htmlText,
          parse_mode: "HTML",
          disable_web_page_preview: true,
        }),
      }
    );
    const data = await res.json();
    if (!data.ok) {
      return data.description || "Telegram API error";
    }
    return null;
  } catch (err) {
    return err.message || "Telegram network error";
  }
}

async function analyzeWithGemini(item) {
  const itemSummary = [
    `Title: ${item.title}`,
    `Price/Budget: ${item.price}`,
    `Published: ${item.posted}`,
    `Metadata: ${item.meta || "N/A"}`,
    `Details:\n${item.fullText}`,
  ].join("\n");

  let lastError = "Unknown API error";

  for (const model of GEMINI_MODELS) {
    try {
      const res = await fetch(
        `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${encodeURIComponent(
          GEMINI_API_KEY
        )}`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            systemInstruction: {
              parts: [{ text: SYSTEM_PROMPT }],
            },
            contents: [
              {
                role: "user",
                parts: [{ text: itemSummary }],
              },
            ],
            generationConfig: {
              temperature: 0.2,
              responseMimeType: "application/json",
            },
          }),
        }
      );

      if (!res.ok) {
        let errDetail = `HTTP ${res.status}`;
        try {
          const errJson = await res.json();
          if (errJson?.error?.message) {
            errDetail += `: ${errJson.error.message}`;
          }
        } catch (_) {}
        lastError = errDetail;
        if (res.status === 404) continue;
        break;
      }

      const data = await res.json();
      const rawReply =
        data?.candidates?.[0]?.content?.parts?.[0]?.text || "";

      const jsonMatch = rawReply.match(/\{[\s\S]*\}/);
      const parsed = JSON.parse(jsonMatch ? jsonMatch[0] : "{}");

      return {
        verdict: parsed.verdict || "REVIEW",
        reason: parsed.reason || "No explanation provided.",
        summary: parsed.summary || "",
      };
    } catch (err) {
      lastError = err.message || "Failed to parse Gemini response";
    }
  }

  return {
    verdict: "REVIEW",
    reason: `AI filter error (${lastError}) — manual check required.`,
    summary: "",
  };
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message?.type === "SEND_TELEGRAM") {
    sendTelegram(message.htmlText).then((error) => {
      sendResponse({ ok: !error, error });
    });
    return true;
  }

  if (message?.type === "ANALYZE_AND_NOTIFY") {
    (async () => {
      const item = message.item;
      const ai = await analyzeWithGemini(item);

      if (ai.verdict === "SKIP" && ONLY_SEND_RELEVANT) {
        sendResponse({ ok: true, skipped: true, verdict: "SKIP" });
        return;
      }

      const badgeMap = {
        MATCH: "🟢 <b>VERDICT: MATCH</b>",
        REVIEW: "🟡 <b>VERDICT: REVIEW</b>",
        SKIP: "🔴 <b>VERDICT: SKIP</b>",
      };
      const headerBadge = badgeMap[ai.verdict] || badgeMap.REVIEW;

      const msgParts = [
        headerBadge,
        "",
        `📌 <b>${esc(item.title)}</b>`,
        `⏱ ${esc(item.posted)} · 💰 ${esc(item.price)}`,
        item.meta ? `ℹ️ ${esc(item.meta)}` : "",
        "",
        `🧠 <b>Analysis:</b>\n${esc(ai.reason)}`,
      ];

      if (ai.summary) {
        msgParts.push("", `📝 <b>Summary:</b>`, `<pre>${esc(ai.summary)}</pre>`);
      }

      msgParts.push("", `👉 <a href="${esc(item.url)}">Open Listing</a>`);

      const tgError = await sendTelegram(msgParts.filter(Boolean).join("\n"));
      sendResponse({
        ok: !tgError,
        skipped: false,
        verdict: ai.verdict,
        error: tgError,
      });
    })();
    return true;
  }
});