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
  const msgs = (Array.isArray(b.msgs) ? b.msgs : []).slice(-10)
    .map((m: any) => ({ role: m.role === "assistant" ? "assistant" : "user", content: clip(m.content, 600) }))
    .filter((m: any) => m.content.trim());
  if (!msgs.length || msgs[msgs.length - 1].role !== "user") return json({ error: "no_question" }, 400);

  const { data: left, error: lerr } = await db.rpc("tk_ai_take", { p_dev: dev, p_cap: DAILY });
  if (lerr) return json({ error: "limit_check" }, 500);
  if (left < 0) return json({ error: "limit", left: 0 }, 429);

  const p = b.place || {};
  const near = (Array.isArray(b.near) ? b.near : []).slice(0, 8).map((x: any) => `- ${clip(x.n, 80)} (${clip(x.cat, 30)}, ~${clip(x.km, 6)} km)`).join("\n");
  const ar = b.lang !== "en";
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
