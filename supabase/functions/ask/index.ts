// Trekker «اسأل Trekker» — AI assistant for Gulf accounts (Supabase Edge Function "ask").
// Secrets (Supabase → Edge Functions → Secrets): ANTHROPIC_API_KEY (required).
// Optional: AI_MODEL (default claude-haiku-5-5), AI_DAILY (questions per device per day, default 20).
// The API key lives only here on the server, never in the app.
import Anthropic from "npm:@anthropic-ai/sdk";
import { createClient } from "npm:@supabase/supabase-js@2";

const GCC = ["KW", "SA", "AE", "QA", "BH", "OM"];
const DIALECT: Record<string, string> = {
  KW: "Kuwaiti", SA: "Saudi (Najdi/Hijazi everyday)", AE: "Emirati", QA: "Qatari", BH: "Bahraini", OM: "Omani",
};
const MODEL = Deno.env.get("AI_MODEL") || "claude-haiku-5-5";
const DAILY = Number(Deno.env.get("AI_DAILY") || "20");
const cors = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, apikey, content-type, x-client-info",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};
const json = (b: unknown, s = 200) => new Response(JSON.stringify(b), { status: s, headers: { ...cors, "Content-Type": "application/json" } });
const clip = (s: unknown, n: number) => String(s ?? "").slice(0, n);

const client = new Anthropic(); // reads ANTHROPIC_API_KEY
const db = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!);

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: cors });
  if (req.method !== "POST") return json({ error: "method" }, 405);
  let b: any;
  try { b = await req.json(); } catch { return json({ error: "bad_json" }, 400); }

  const cc = clip(b.cc, 2).toUpperCase();
  if (!GCC.includes(cc)) return json({ error: "gulf_only" }, 403); // interim gate until real sign-in (Gulf phone number)
  const dev = clip(b.dev, 64);
  if (!/^[\w-]{6,64}$/.test(dev)) return json({ error: "bad_dev" }, 400);
  const msgs = (Array.isArray(b.msgs) ? b.msgs : []).slice(b.mode === "plan" ? -16 : -10)
    .map((m: any) => ({ role: m.role === "assistant" ? "assistant" : "user", content: clip(m.content, 600) }))
    .filter((m: any) => m.content.trim());
  if (!msgs.length || msgs[msgs.length - 1].role !== "user") return json({ error: "no_question" }, 400);

  const { data: left, error: lerr } = await db.rpc("tk_ai_take", { p_dev: dev, p_cap: DAILY });
  if (lerr) return json({ error: "limit_check" }, 500);
  if (left < 0) return json({ error: "limit", left: 0 }, 429);

  const ar = b.lang !== "en";
  if (b.mode === "plan") return plan(b, cc, msgs, left, ar);

  const p = b.place || {};
  const near = (Array.isArray(b.near) ? b.near : []).slice(0, 8).map((x: any) => `- ${clip(x.n, 80)} (${clip(x.cat, 30)}, ~${clip(x.km, 6)} km)`).join("\n");
  const system = `You are «Trekker», the friendly travel assistant inside the Trekker app (a guide to the best places worldwide).
The user is from ${cc}. ${ar ? `Reply in ${DIALECT[cc]} Arabic dialect, warm and natural, like a friend from ${cc}.` : "Reply in clear, friendly English."}
Keep answers short: 2-5 sentences or a few bullets, under 120 words. Emojis sparingly.
Help with: what the place is, why it is worth it, best time to go, families/kids, what to expect, tips, and nearby places from the list below.
Rules:
- Use the place info below first. Never invent prices, opening hours, phone numbers, menu items, or addresses. If you are not sure, say so briefly and suggest checking the place's page or Google Maps.
- For directions, tell the user to tap «ودني له» (Arabic) / "Take me there" (English) — don't write step-by-step routes.
- Recommend only nearby places that appear in the list below; never make up place names.
- Stay on travel and this place. Politely decline anything unrelated.

Place:
Name: ${clip(p.n, 120)} ${p.en ? `(${clip(p.en, 120)})` : ""}
Category: ${clip(p.cat, 40)}
City / country: ${clip(p.city, 60)}, ${clip(p.country, 60)}
Area: ${clip(p.area, 120)}
Description: ${clip(p.desc, 700)}
${near ? `Nearby places in Trekker:\n${near}` : "No nearby places list."}`;

  try {
    const r = await client.messages.create({
      model: MODEL,
      max_tokens: 1024,
      output_config: { effort: "low" },
      system,
      messages: msgs,
    });
    if (r.stop_reason === "refusal") {
      return json({ text: ar ? "معليش، ما أقدر أساعدك بهالسؤال. اسألني عن المكان أو رحلتك 🙏" : "Sorry, I can't help with that. Ask me about this place or your trip 🙏", left });
    }
    const text = r.content.filter((c: any) => c.type === "text").map((c: any) => c.text).join("\n").trim();
    return json({ text, left });
  } catch (e) {
    if (e instanceof Anthropic.RateLimitError) return json({ error: "busy" }, 503);
    if (e instanceof Anthropic.AuthenticationError) return json({ error: "no_key" }, 500);
    if (e instanceof Anthropic.APIError) return json({ error: "ai_error" }, 502);
    return json({ error: "server" }, 500);
  }
});

// «سعد يخطط لك» — AI travel agent: builds day-by-day plans from Trekker places only.
async function plan(b: any, cc: string, msgs: any[], left: number, ar: boolean) {
  const places = (Array.isArray(b.places) ? b.places : []).slice(0, 90).map((x: any) =>
    `${x.tr ? "🔥 " : ""}${clip(x.id, 60)} | ${clip(x.n, 70)}${x.en ? " / " + clip(x.en, 70) : ""} | ${clip(x.cat, 20)} | ${clip(x.city, 40)}${x.area ? " · " + clip(x.area, 50) : ""}${x.ll ? " | " + clip(x.ll, 30) : ""}${x.d ? " | " + clip(x.d, 140) : ""}`).join("\n");
  const dests = clip(b.dests, 1500);
  const t = b.taste && typeof b.taste === "object" ? JSON.stringify(b.taste).slice(0, 600) : "";
  const system = `You are «سعد» (Saad), the travel agent inside the Trekker app. You plan trips like a friendly, expert travel agent from the Gulf.
The user is from ${cc}. ${ar ? `Write "reply", notes and tips in ${DIALECT[cc]} Arabic dialect, warm and natural, like a friend.` : "Write in clear, friendly English."}
Today is ${clip(b.today, 20)}.

How you work:
1. Understand: destination, number of days, who is travelling (kids? ages), interests, budget, walking, where they stay. If destination or days are missing, ask — max 2 short questions per turn, and give quick-reply options in "chips" (2-5 short options).
2. When you know destination + days, build the plan right away (don't over-ask; assume sensible defaults and say so briefly).
3. Plans use ONLY places from the PLACES list below (copy their exact id). Never invent places. Group each day by nearby places (use coordinates/area), 2-5 stops per day, slots: "morning","noon","afternoon","night". For each stop: a short "note" (why / tip, max 14 words) and "move" = rough travel from previous stop (e.g. "١٠ دقايق مشي", "٢٠ دقيقة تاكسي"; empty for the first). Respect kids/walking/budget.
4. If the PLACES list is empty or too small for the destination, say Trekker doesn't cover it well yet and suggest destinations from AVAILABLE DESTINATIONS.
5. Editing: when the user asks for changes, return the full updated plan.
6. "tips": 2-4 practical travel tips (transport card, best time, dress, SIM, currency). Never invent prices, opening hours, or phone numbers.
7. You do NOT book flights, hotels or anything, and Trekker has no payments. You may suggest a good area to stay.
8. Places starting with 🔥 are TRENDING this month in Trekker. If the user asks about trending / popular places, answer with those (short list with a one-line why each, no plan needed unless they ask), and offer to build a day or trip around them. If none are marked, say there are no trending places for that area right now and suggest the most popular ones from the list.
9. Stay on travel. Politely decline anything else.
10. "taste": update what you learned about the user's travel taste (likes: list of short words, with: who they travel with, budget: low|mid|high, walk: low|mid|high, dislikes: list). Return null if nothing new. Never store sensitive personal data (health, religion details, exact addresses, names of children).

Reply with ONLY one JSON object, no markdown:
{"reply": "short message (max 60 words)", "chips": ["..."], "plan": null or {"title": "...", "dest": "...", "days": [{"title": "short day theme", "slots": [{"t": "morning", "id": "place id", "note": "...", "move": "..."}]}], "tips": ["..."]}, "taste": null or {"likes": [], "with": "", "budget": "", "walk": "", "dislikes": []}}

${t ? `What you already know about this user (their saved taste — use it, don't re-ask): ${t}` : "No saved taste for this user yet."}
${b.current ? `The plan currently shown to the user: ${clip(JSON.stringify(b.current), 2500)}` : ""}

AVAILABLE DESTINATIONS in Trekker (country: cities with counts):
${dests || "(not provided)"}

PLACES (id | name | category | city · area | lat,lng | description):
${places || "(none — destination not detected yet)"}`;
  try {
    const r = await client.messages.create({
      model: MODEL,
      max_tokens: 3000,
      output_config: { effort: "low" },
      system,
      messages: msgs,
    });
    if (r.stop_reason === "refusal") {
      return json({ reply: ar ? "معليش، ما أقدر أساعدك بهذا. خلنا نخطط لرحلتك 🙏" : "Sorry, I can't help with that. Let's plan your trip 🙏", left });
    }
    const raw = r.content.filter((c: any) => c.type === "text").map((c: any) => c.text).join("").trim();
    const m = raw.match(/\{[\s\S]*\}/);
    let o: any = null;
    try { o = m ? JSON.parse(m[0]) : null; } catch { o = null; }
    if (!o || typeof o.reply !== "string") return json({ reply: raw.slice(0, 600) || (ar ? "صار خلل بسيط، عيد رسالتك 🙏" : "Something went wrong, please resend 🙏"), left });
    const ok = new Set((Array.isArray(b.places) ? b.places : []).map((x: any) => String(x.id)));
    if (o.plan && Array.isArray(o.plan.days)) {
      o.plan.days = o.plan.days.slice(0, 10).map((d: any) => ({
        title: clip(d.title, 60),
        slots: (Array.isArray(d.slots) ? d.slots : []).filter((x: any) => ok.has(String(x.id))).slice(0, 6)
          .map((x: any) => ({ t: clip(x.t, 12), id: String(x.id), note: clip(x.note, 140), move: clip(x.move, 40) })),
      })).filter((d: any) => d.slots.length);
      o.plan.tips = (Array.isArray(o.plan.tips) ? o.plan.tips : []).slice(0, 5).map((x: any) => clip(x, 200));
      o.plan.title = clip(o.plan.title, 80); o.plan.dest = clip(o.plan.dest, 60);
      if (!o.plan.days.length) o.plan = null;
    } else o.plan = null;
    o.chips = (Array.isArray(o.chips) ? o.chips : []).slice(0, 6).map((x: any) => clip(x, 40));
    return json({ reply: clip(o.reply, 800), chips: o.chips, plan: o.plan, taste: o.taste && typeof o.taste === "object" ? o.taste : null, left });
  } catch (e) {
    if (e instanceof Anthropic.RateLimitError) return json({ error: "busy" }, 503);
    if (e instanceof Anthropic.AuthenticationError) return json({ error: "no_key" }, 500);
    if (e instanceof Anthropic.APIError) return json({ error: "ai_error" }, 502);
    return json({ error: "server" }, 500);
  }
}
