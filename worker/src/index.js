// PS Plus Catalogue Sorter API (Cloudflare Worker + D1).
//
// What it stores, per account: a random-looking id, a hash of a login token, and one
// encrypted blob. The browser derives the id, the token and the encryption key from the
// username and password, so the username, the password and the person's marks never
// reach this server in readable form. There are no emails, names or IP addresses here.
//
// Routes
//   GET  /api/health
//   POST /api/account/create  {uid, auth}
//   POST /api/data/get        {uid, auth}            -> {ver, ct, iv}
//   POST /api/data/put        {uid, auth, ct, iv, base} -> {ver}   (409 + current copy if base is stale)
//   POST /api/account/delete  {uid, auth}
//   GET  /api/store?url=https://store.playstation.com/...  -> basic listing
//   POST /api/votes/put       {uid, auth, votes:{gameId:{m,r}}}  replace your community votes (opt-in)
//   POST /api/votes/delete    {uid, auth}            withdraw them
//   GET  /api/community       -> totals per game, only for games with enough votes
//   GET  /api/price?id=gameId -> that game's US PlayStation Store price, from PlatPrices
//   POST /api/tally           {e: "visit"|"rate1"|"rate3"|"signup"|"account"}  add one to today's anonymous count
//   GET  /api/stats           -> site totals for the owner's private stats page (Authorization: Bearer STATS_TOKEN)
//                                (the page is /stats/ on the site)
//
// Community votes are separate from the encrypted blob and only exist for people who tick
// "add my ratings to the community scores". They hold a mark and a star rating per game, under
// a code derived from the account id (not the id itself), and are only ever published as totals.

import { parseStoreUrl, parseStorePage } from "./store.js";
import PRICE_ID_LIST from "../../data/price-ids.json";

const HEX64 = /^[0-9a-f]{64}$/;
const B64 = /^[A-Za-z0-9+/]+={0,2}$/;
const MAX_BODY = 1_000_000;      // bytes per request
const MAX_CT = 800_000;          // characters of encrypted data per account
const LOCK_AFTER = 5;            // failed sign-ins before a cool-down starts
const GAME_ID = /^[a-z0-9][a-z0-9-]{0,79}$/;
const MARKS = new Set(["g", "w", "p", "b", "x"]);
const MAX_VOTES = 3000;          // games per voter
const MIN_SHOWN = 3;             // a game's totals are published only once this many people have voted on it

export default {
  async fetch(request, env, ctx) {
    const origin = request.headers.get("Origin") || "";
    const cors = corsHeaders(origin, env);
    if (request.method === "OPTIONS") return new Response(null, { status: cors ? 204 : 403, headers: cors || {} });
    if (origin && !cors) return json({ error: "origin_not_allowed" }, 403);

    const url = new URL(request.url);
    try {
      let res;
      if (url.pathname === "/api/health" && request.method === "GET") res = json({ ok: true });
      else if (url.pathname === "/api/store" && request.method === "GET") res = await storeLookup(url, ctx);
      else if (url.pathname === "/api/community" && request.method === "GET") res = await community(env, ctx);
      else if (url.pathname === "/api/price" && request.method === "GET") res = await price(url, env, ctx);
      else if (url.pathname === "/api/stats" && request.method === "GET") res = await stats(request, env);
      else if (url.pathname === "/api/tally" && request.method === "POST") res = await tally(request, env);
      else if (request.method === "POST" && url.pathname.startsWith("/api/")) {
        const body = await readJson(request);
        if (!body) res = json({ error: "bad_request" }, 400);
        else if (url.pathname === "/api/account/create") res = await createAccount(body, env);
        else if (url.pathname === "/api/data/get") res = await getData(body, env);
        else if (url.pathname === "/api/data/put") res = await putData(body, env);
        else if (url.pathname === "/api/account/delete") res = await deleteAccount(body, env);
        else if (url.pathname === "/api/votes/put") res = await putVotes(body, env);
        else if (url.pathname === "/api/votes/delete") res = await deleteVotes(body, env);
        else res = json({ error: "not_found" }, 404);
      } else res = json({ error: "not_found" }, 404);
      return withHeaders(res, cors);
    } catch (e) {
      return withHeaders(json({ error: "server_error" }, 500), cors);
    }
  },
};

/* ---------------- helpers ---------------- */

function corsHeaders(origin, env) {
  if (!origin) return null;
  const allowed = String(env.ALLOWED_ORIGINS || "").split(",").map((s) => s.trim().replace(/\/+$/, "")).filter(Boolean);
  const local = env.ALLOW_LOCALHOST === "1" && /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(origin);
  if (!local && !allowed.includes(origin)) return null;
  return {
    "Access-Control-Allow-Origin": origin,
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Authorization",
    "Access-Control-Max-Age": "86400",
    Vary: "Origin",
  };
}
function withHeaders(res, cors) {
  const h = new Headers(res.headers);
  if (cors) for (const [k, v] of Object.entries(cors)) h.set(k, v);
  h.set("Cache-Control", h.get("Cache-Control") || "no-store");
  h.set("X-Content-Type-Options", "nosniff");
  return new Response(res.body, { status: res.status, headers: h });
}
function json(obj, status = 200, extra = {}) {
  return new Response(JSON.stringify(obj), { status, headers: { "Content-Type": "application/json; charset=utf-8", ...extra } });
}
async function readJson(request) {
  const len = Number(request.headers.get("Content-Length") || 0);
  if (len > MAX_BODY) return null;
  const text = await request.text();
  if (text.length > MAX_BODY) return null;
  try { const v = JSON.parse(text); return v && typeof v === "object" && !Array.isArray(v) ? v : null; } catch { return null; }
}
async function sha256hex(s) {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
function sameHex(a, b) { // constant-time compare of two equal-length hex strings
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
}
const now = () => Math.floor(Date.now() / 1000);
const validIds = (b) => HEX64.test(String(b.uid || "")) && HEX64.test(String(b.auth || ""));

/** Check a login. Returns the row on success, or a Response to send back. */
async function authorise(body, env) {
  if (!validIds(body)) return json({ error: "bad_request" }, 400);
  const row = await env.DB.prepare("SELECT uid, auth_hash, ct, iv, ver, fails, lock_until FROM users WHERE uid = ?").bind(body.uid).first();
  const t = now();
  if (!row) return json({ error: "unauthorised" }, 401); // same answer as a wrong password
  if (row.lock_until > t) return json({ error: "locked", retryAfter: row.lock_until - t }, 429, { "Retry-After": String(row.lock_until - t) });
  if (!sameHex(await sha256hex(body.auth), row.auth_hash)) {
    const fails = row.fails + 1;
    const lock = fails >= LOCK_AFTER ? t + Math.min(3600, 30 * 2 ** (fails - LOCK_AFTER)) : 0;
    await env.DB.prepare("UPDATE users SET fails = ?, lock_until = ? WHERE uid = ?").bind(fails, lock, body.uid).run();
    return json({ error: "unauthorised" }, 401);
  }
  if (row.fails) await env.DB.prepare("UPDATE users SET fails = 0, lock_until = 0 WHERE uid = ?").bind(body.uid).run();
  return row;
}

/* ---------------- accounts ---------------- */

async function createAccount(body, env) {
  if (!validIds(body)) return json({ error: "bad_request" }, 400);
  const cap = Number(env.MAX_NEW_ACCOUNTS_PER_DAY || 500);
  const day = new Date().toISOString().slice(0, 10);
  const c = await env.DB.prepare("SELECT n FROM signups WHERE day = ?").bind(day).first();
  if (c && c.n >= cap) return json({ error: "busy" }, 503);
  const r = await env.DB.prepare("INSERT OR IGNORE INTO users (uid, auth_hash, ver, created) VALUES (?, ?, 0, ?)")
    .bind(body.uid, await sha256hex(body.auth), now()).run();
  if (!r.meta || r.meta.changes === 0) return json({ error: "taken" }, 409);
  await env.DB.prepare("INSERT INTO signups (day, n) VALUES (?, 1) ON CONFLICT(day) DO UPDATE SET n = n + 1").bind(day).run();
  await env.DB.prepare("DELETE FROM signups WHERE day < ?").bind(new Date(Date.now() - 7 * 864e5).toISOString().slice(0, 10)).run();
  return json({ ver: 0 }, 201);
}

async function getData(body, env) {
  const row = await authorise(body, env);
  if (row instanceof Response) return row;
  return json({ ver: row.ver, ct: row.ct, iv: row.iv });
}

async function putData(body, env) {
  const row = await authorise(body, env);
  if (row instanceof Response) return row;
  const { ct, iv } = body;
  const base = Number(body.base);
  if (typeof ct !== "string" || typeof iv !== "string" || !B64.test(ct) || !B64.test(iv) || iv.length > 32 || !Number.isInteger(base))
    return json({ error: "bad_request" }, 400);
  if (ct.length > MAX_CT) return json({ error: "too_large" }, 413);
  const r = await env.DB.prepare("UPDATE users SET ct = ?, iv = ?, ver = ver + 1, updated = ? WHERE uid = ? AND ver = ?")
    .bind(ct, iv, now(), body.uid, base).run();
  if (!r.meta || r.meta.changes === 0) {
    const cur = await env.DB.prepare("SELECT ver, ct, iv FROM users WHERE uid = ?").bind(body.uid).first();
    return json({ error: "conflict", ver: cur.ver, ct: cur.ct, iv: cur.iv }, 409);
  }
  return json({ ver: base + 1 });
}

async function deleteAccount(body, env) {
  const row = await authorise(body, env);
  if (row instanceof Response) return row;
  await env.DB.prepare("DELETE FROM users WHERE uid = ?").bind(body.uid).run();
  await env.DB.prepare("DELETE FROM votes WHERE vid = ?").bind(await voterId(body.uid)).run();
  return json({ ok: true });
}

/* ---------------- community scores (opt-in) ---------------- */

/** The code votes are stored under: derived from the account id, so the votes table never holds account ids. */
const voterId = (uid) => sha256hex("community-vote:" + uid);

async function putVotes(body, env) {
  const row = await authorise(body, env);
  if (row instanceof Response) return row;
  const v = body.votes;
  if (!v || typeof v !== "object" || Array.isArray(v)) return json({ error: "bad_request" }, 400);
  const rows = [];
  for (const [game, x] of Object.entries(v)) {
    if (rows.length >= MAX_VOTES) break;
    if (!GAME_ID.test(game) || !x || typeof x !== "object") continue;
    const m = MARKS.has(x.m) ? x.m : null;
    const r = Number.isInteger(x.r) && x.r >= 1 && x.r <= 5 ? x.r : null;
    if (m || r) rows.push([game, m, r]);
  }
  const vid = await voterId(body.uid), t = now();
  const stmts = [env.DB.prepare("DELETE FROM votes WHERE vid = ?").bind(vid)];
  for (const [game, m, r] of rows)
    stmts.push(env.DB.prepare("INSERT INTO votes (vid, game, mark, stars, updated) VALUES (?, ?, ?, ?, ?)").bind(vid, game, m, r, t));
  for (let i = 0; i < stmts.length; i += 100) await env.DB.batch(stmts.slice(i, i + 100));
  return json({ ok: true, count: rows.length });
}

async function deleteVotes(body, env) {
  const row = await authorise(body, env);
  if (row instanceof Response) return row;
  await env.DB.prepare("DELETE FROM votes WHERE vid = ?").bind(await voterId(body.uid)).run();
  return json({ ok: true });
}

/** Totals per game: [voters, ratings, average stars, played, bounced, want, playing]. Cached for 30 minutes. */
async function community(env, ctx) {
  const cache = caches.default, key = new Request("https://psplus-sorter.cache/community/v1");
  const hit = await cache.match(key);
  if (hit) return new Response(hit.body, hit);
  const { results } = await env.DB.prepare(
    `SELECT game, COUNT(*) AS n, COUNT(stars) AS nr, AVG(stars) AS avg,
            SUM(mark = 'p') AS p, SUM(mark = 'b') AS b, SUM(mark = 'w') AS w, SUM(mark = 'g') AS g
       FROM votes GROUP BY game HAVING COUNT(*) >= ?`).bind(MIN_SHOWN).all();
  const voters = await env.DB.prepare("SELECT COUNT(DISTINCT vid) AS n FROM votes").first();
  const games = {};
  for (const r of results || [])
    games[r.game] = [r.n, r.nr, r.nr >= MIN_SHOWN ? Math.round(r.avg * 10) / 10 : null, r.p, r.b, r.w, r.g];
  const res = json({ asOf: new Date().toISOString(), voters: voters ? voters.n : 0, min: MIN_SHOWN, games }, 200,
    { "Cache-Control": "public, max-age=1800" });
  ctx.waitUntil(cache.put(key, res.clone()));
  return res;
}

/* ---------------- Anonymous tallies ----------------
   How many visitors reach each step on a given day: visit, rated a first game, reached 3 ratings (Priority for me
   switches on), opened the sign-up form, created an account. The browser sends each step at most once a day (it
   remembers which in its own storage). Stored as one number per step per day and nothing else: no id, cookie,
   IP address, marks or game. Read only on the private stats page. */

const TALLY = new Set(["visit", "rate1", "rate3", "signup", "account"]);
async function tally(request, env) {
  const body = await readJson(request);
  const e = body && String(body.e || "");
  if (!TALLY.has(e)) return json({ error: "bad_request" }, 400);
  const day = new Date().toISOString().slice(0, 10);
  await env.DB.prepare("INSERT INTO tallies (day, ev, n) VALUES (?, ?, 1) ON CONFLICT(day, ev) DO UPDATE SET n = n + 1").bind(day, e).run();
  return new Response(null, { status: 204 });
}

/* Visits from Cloudflare Web Analytics (the beacon on every page), through Cloudflare's GraphQL API, read with
   the CF_ANALYTICS_TOKEN secret (Account Analytics: Read only) for account CF_ACCOUNT_ID. Totals only. */
// The beacon's token on the pages isn't the "site tag" the analytics API filters on, so filter by hostname.
const RUM_HOSTS = ["wallofpsplus.com", "www.wallofpsplus.com"];
async function rum(env) {
  if (!env.CF_ANALYTICS_TOKEN || !env.CF_ACCOUNT_ID) return { error: "not_set_up" };
  const from = new Date(Date.now() - 59 * 864e5).toISOString().slice(0, 10), from30 = new Date(Date.now() - 29 * 864e5).toISOString().slice(0, 10);
  // first just this site's hostnames; if that comes back empty or the API won't take the filter, the whole account
  // (which only has this site's beacon on it anyway)
  const ask = async (byHost) => {
    const h = byHost ? "requestHost_in: $h, " : "";
    const q = `query($a: String!, ${byHost ? "$h: [String!], " : ""}$f: Date!, $f30: Date!) { viewer { accounts(filter: {accountTag: $a}) {
      daily: rumPageloadEventsAdaptiveGroups(limit: 100, filter: {${h}date_geq: $f}, orderBy: [date_ASC]) { count sum { visits } dimensions { date } }
      pages: rumPageloadEventsAdaptiveGroups(limit: 12, filter: {${h}date_geq: $f30}, orderBy: [count_DESC]) { count sum { visits } dimensions { requestPath } }
      refs: rumPageloadEventsAdaptiveGroups(limit: 12, filter: {${h}date_geq: $f30}, orderBy: [sum_visits_DESC]) { sum { visits } dimensions { refererHost } }
      countries: rumPageloadEventsAdaptiveGroups(limit: 10, filter: {${h}date_geq: $f30}, orderBy: [sum_visits_DESC]) { sum { visits } dimensions { countryName } }
    } } }`;
    const r = await fetch("https://api.cloudflare.com/client/v4/graphql", {
      method: "POST",
      headers: { "Authorization": "Bearer " + env.CF_ANALYTICS_TOKEN, "Content-Type": "application/json" },
      body: JSON.stringify({ query: q, variables: { a: env.CF_ACCOUNT_ID, ...(byHost ? { h: RUM_HOSTS } : {}), f: from, f30: from30 } }),
    });
    const j = await r.json();
    const acc = j && j.data && j.data.viewer && j.data.viewer.accounts && j.data.viewer.accounts[0];
    if (!acc) return { error: "analytics_" + r.status, detail: ((j && j.errors) || []).map((e) => e.message).slice(0, 2) };
    return {
      scope: byHost ? "site" : "account",
      daily: acc.daily.map((x) => ({ day: x.dimensions.date, views: x.count, visits: x.sum.visits })),
      pages: acc.pages.map((x) => ({ path: x.dimensions.requestPath, views: x.count, visits: x.sum.visits })),
      refs: acc.refs.map((x) => ({ host: x.dimensions.refererHost || "", visits: x.sum.visits })),
      countries: acc.countries.map((x) => ({ name: x.dimensions.countryName || "", visits: x.sum.visits })),
    };
  };
  try {
    const site = await ask(true);
    if (site.daily && site.daily.length) return site;
    const all = await ask(false);
    return all.daily ? all : site;
  } catch { return { error: "analytics_unreachable" }; }
}

/* ---------------- Owner's stats ----------------
   Totals only, for the private page at /stats/. Nothing about any one account: no ids, no usernames, no marks per
   person (the marks themselves are encrypted anyway). Locked with the STATS_TOKEN secret; without it the route
   doesn't exist. A wrong token costs a couple of seconds, to make guessing slow. */

async function stats(request, env) {
  const want = env.STATS_TOKEN || "";
  if (want.length < 12) return json({ error: "not_found" }, 404);
  const got = (request.headers.get("Authorization") || "").replace(/^Bearer\s+/i, "");
  if (!sameHex(await sha256hex(got), await sha256hex(want))) { await new Promise((r) => setTimeout(r, 2000)); return json({ error: "wrong_password" }, 401); }

  const day = 86400, now = Math.floor(Date.now() / 1000);
  const one = (sql, ...args) => env.DB.prepare(sql).bind(...args).first();
  const all = async (sql, ...args) => (await env.DB.prepare(sql).bind(...args).all()).results;
  const [acc, active, votes, byMark, starsDist, pricesNow] = await Promise.all([
    one(`SELECT COUNT(*) total,
           SUM(created > ?) d1, SUM(created > ?) d7, SUM(created > ?) d30,
           SUM(length(ct) >= 200) withMarks, SUM(length(ct) >= 5000) bigLists
         FROM users`, now - day, now - 7 * day, now - 30 * day),
    one(`SELECT SUM(updated > ?) d1, SUM(updated > ?) d7, SUM(updated > ?) d30 FROM users WHERE updated > created + 60`,
        now - day, now - 7 * day, now - 30 * day),
    one(`SELECT COUNT(*) marks, COUNT(DISTINCT vid) voters, SUM(stars > 0) rated, ROUND(AVG(NULLIF(stars, 0)), 2) avgStars,
           SUM(updated > ?) d7 FROM votes`, now - 7 * day),
    all(`SELECT mark, COUNT(*) n FROM votes GROUP BY mark`),
    all(`SELECT stars, COUNT(*) n FROM votes WHERE stars > 0 GROUP BY stars ORDER BY stars`),
    one(`SELECT (SELECT COUNT(*) FROM prices) cached, (SELECT COUNT(*) FROM price_log) sales,
           (SELECT n FROM price_calls WHERE day = date('now')) today`),
  ]);
  const [signups, newAccounts, saves, marksByDay, priceDays, topMarked, topRated, tallies, visits] = await Promise.all([
    all(`SELECT day, n FROM signups WHERE day >= date('now', '-59 days') ORDER BY day`),
    all(`SELECT date(created, 'unixepoch') day, COUNT(*) n FROM users WHERE created > ? GROUP BY day ORDER BY day`, now - 60 * day),
    all(`SELECT date(updated, 'unixepoch') day, COUNT(*) n FROM users WHERE updated > ? AND updated > created + 60 GROUP BY day ORDER BY day`, now - 60 * day),
    all(`SELECT date(updated, 'unixepoch') day, COUNT(*) n FROM votes WHERE updated > ? GROUP BY day ORDER BY day`, now - 60 * day),
    all(`SELECT day, n FROM price_calls ORDER BY day`),
    all(`SELECT game, COUNT(*) n FROM votes GROUP BY game ORDER BY n DESC, game LIMIT 10`),
    all(`SELECT game, ROUND(AVG(stars), 2) avg, COUNT(*) n FROM votes WHERE stars > 0 GROUP BY game HAVING n >= 3
         ORDER BY avg DESC, n DESC LIMIT 10`),
    all(`SELECT day, ev, n FROM tallies WHERE day >= date('now', '-59 days') ORDER BY day`).catch(() => []),
    rum(env),
  ]);
  return json({
    at: now, accounts: acc, active, votes, byMark, starsDist,
    prices: { ...pricesNow, perDay: PRICE_CALLS_PER_DAY },
    daily: { signups, newAccounts, saves, marks: marksByDay, priceLookups: priceDays },
    topMarked, topRated, tallies, visits,
  }, 200, { "Cache-Control": "no-store" });
}

/* ---------------- Prices from PlatPrices ----------------
   One game at a time, when someone opens its pop-up, which is how PlatPrices' free plan is meant to be used
   (1,000 requests a month, 250 a day). The key is the PLATPRICES_KEY secret.
   - Only games listed in data/price-ids.json (wall id to PlatPrices id, built into the Worker when it's deployed)
     can be looked up, so nobody can use this route to read anything else from PlatPrices.
   - Each price is kept in D1 (the prices table), shared by every visitor, and counts as fresh for 3 days, or until
     the sale it shows has ended.
   - At most PRICE_CALLS_PER_DAY fresh lookups a day (28, so at most about 870 a month). Past that, visitors get the
     last price we have, with the date it was checked, and nothing new is asked for until tomorrow (UTC).
   - The same answer carries links to trophy guides, the platinum's difficulty and its hours (guidesOf), kept with the price.
   - Any sale seen is noted in price_log for the predictor.
   Their condition: every price shown carries a "Price via PlatPrices" link. */

const PRICE_CALLS_PER_DAY = 28;
const PRICE_FRESH = 3 * 86400;
// Links to written trophy guides, which double as walkthroughs, from the same lookup. PlatPrices gives some as whole addresses and some
// as the end of one, and uses a row of zeros for "no video". Only these sites are let through.
const GUIDES = [
  ["GuidePSNP", "PSNProfiles", "psnprofiles.com", (v) => "https://psnprofiles.com/guide/" + v],
  ["GuidePyx", "PowerPyx", "powerpyx.com"], ["GuideKnoef", "Knoef", "knoef.info"],
  ["GuidePS3T", "PlayStationTrophies", "playstationtrophies.org", (v) => "https://www.playstationtrophies.org/game/" + v + "/guide/"],
  ["GuidePlatGet", "PlatGet", "platget.com"], ["GuideCust", "PlatGet", "platget.com"], ["GuideDex", "Dex.exe", "dexdotexe.com"],
  ["GuideYoutube", "Video guide", "youtube.com", (v) => /^[\w-]{11}$/.test(v) && !/^0+$/.test(v) ? "https://www.youtube.com/watch?v=" + v : ""],
];
function guidesOf(g) {
  const gd = [], seen = new Set(), whole = (n) => Number.isInteger(n) && n > 0 && n < 5000 ? n : 0;
  for (const [key, name, host, make] of GUIDES) {
    let v = typeof g[key] === "string" ? g[key].trim() : "";
    if (v && !v.startsWith("https://")) v = make && /^[\w-]{1,160}$/.test(v) ? make(v) : "";
    let u; try { u = new URL(v); } catch { continue; }
    if (u.hostname.replace(/^www\./, "") !== host || seen.has(name) || gd.length > 2) continue;
    seen.add(name); gd.push([name, u.href]);
  }
  const h = [whole(g.HoursLow), whole(g.HoursHigh)].filter(Boolean).sort((a, b) => a - b);
  return { gd, df: whole(g.Difficulty) <= 10 ? whole(g.Difficulty) : 0, hr: g.Platinum > 0 ? h : [], pl: g.Platinum > 0 ? 1 : 0 };
}
const SANE = (n) => Number.isInteger(n) && n >= 0 && n < 1_000_000;   // they use -1 and 8388607 for "no price"

async function price(url, env, ctx) {
  const id = url.searchParams.get("id") || "";
  if (!GAME_ID.test(id)) return json({ error: "bad_id" }, 400);
  if (!env.DB) return json({ error: "not_set_up" }, 503);
  const now = Math.floor(Date.now() / 1000), today = new Date().toISOString().slice(0, 10);
  const send = (obj, maxAge = 3600) => json(obj, 200, { "Cache-Control": "public, max-age=" + maxAge });

  const row = await env.DB.prepare("SELECT data, fetched FROM prices WHERE game = ?").bind(id).first();
  const kept = row ? JSON.parse(row.data) : null;
  const saleOver = kept && kept.u && kept.u < today;
  if (kept && kept.gd && now - row.fetched < PRICE_FRESH && !saleOver) return send({ ...kept, at: row.fetched });
  const stale = () => kept ? send({ ...kept, at: row.fetched }) : send({ none: "later" }, 600);
  const ppid = PRICE_ID_LIST[id];
  if (!Number.isInteger(ppid) || ppid <= 0) return send({ none: "unlisted" }, 3600);
  if (!env.PLATPRICES_KEY) return kept ? stale() : send({ none: "no_key" }, 60);

  // today's allowance: claim one lookup, or give the last price we have
  const day = await env.DB.prepare("INSERT INTO price_calls (day, n) VALUES (?, 1) ON CONFLICT(day) DO UPDATE SET n = n + 1 RETURNING n")
    .bind(today).first();
  if (!day || day.n > PRICE_CALLS_PER_DAY) return kept ? stale() : send({ none: "daily_limit" }, 600);

  let r, body;
  try {
    r = await fetch("https://platprices.com/api/v2/games/" + ppid + "?region=us", {
      headers: { "X-API-Key": env.PLATPRICES_KEY, "Accept": "application/json", "User-Agent": "wallofpsplus.com" },
    });
    body = await r.json();
  } catch { return kept ? stale() : send({ none: "unreachable" }, 60); }
  const g = r.ok && body && body.data;
  let out;
  if (r.status === 404 || (g && !SANE(g.BasePrice))) out = { none: "no_price", ...(g ? { ...guidesOf(g), pp: String(g.PPID || "") } : { gd: [] }) };
  else if (!g) return kept ? stale() : send({ none: "platprices_" + r.status }, 60);   // e.g. out of requests: keep what we have
  else {
    const m = /\/game\/([^/?#]+)/.exec(g.PlatPricesURL || "");
    const disc = g.DiscPerc > 0;
    out = {
      b: g.BasePrice, s: SANE(g.SalePrice) ? g.SalePrice : null, p: SANE(g.PlusPrice) ? g.PlusPrice : null, d: g.DiscPerc || 0,
      lo: SANE(g.LowestEverPrice) ? g.LowestEverPrice : null, lp: SANE(g.LowestEverPlusPrice) ? g.LowestEverPlusPrice : null,
      u: disc && g.DiscountedUntil ? String(g.DiscountedUntil).slice(0, 10) : null,
      pp: m ? m[1] : String(g.PPID || ""), cur: g.PriceCurrency || "USD", ...guidesOf(g),
    };
    if (disc) {
      const seen = String(g.LastDiscounted || "").slice(0, 10) || today;
      ctx.waitUntil(env.DB.prepare("INSERT OR IGNORE INTO price_log (game, seen, disc, sale, plus, until) VALUES (?, ?, ?, ?, ?, ?)")
        .bind(id, seen, out.d, out.s, out.p, out.u).run().catch(() => {}));
    }
  }
  ctx.waitUntil(env.DB.batch([
    env.DB.prepare("INSERT INTO prices (game, data, fetched) VALUES (?, ?, ?) ON CONFLICT(game) DO UPDATE SET data = excluded.data, fetched = excluded.fetched")
      .bind(id, JSON.stringify(out), now),
    env.DB.prepare("DELETE FROM price_calls WHERE day < ?").bind(new Date(Date.now() - 7 * 864e5).toISOString().slice(0, 10)),
  ]).catch(() => {}));
  return send({ ...out, at: now });
}

/* ---------------- PlayStation Store lookup ---------------- */

async function storeLookup(url, ctx) {
  const link = parseStoreUrl(url.searchParams.get("url") || "");
  if (!link) return json({ error: "not_a_store_link" }, 400);
  const cache = caches.default;
  const key = new Request("https://psplus-sorter.cache/store/" + link.locale + "/" + link.kind + "/" + link.id);
  const hit = await cache.match(key);
  if (hit) return new Response(hit.body, hit);

  let page;
  try {
    page = await fetch(link.url, {
      headers: {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": link.locale.replace(/-(\w+)$/, (m, c) => "-" + c.toUpperCase()) + ",en;q=0.8",
      },
      redirect: "follow",
      cf: { cacheTtl: 3600 },
    });
  } catch { return json({ error: "store_unreachable" }, 502); }
  if (page.status === 404) return json({ error: "not_found" }, 404);
  if (!page.ok) return json({ error: "store_unreachable", status: page.status }, 502);
  const finalHost = new URL(page.url || link.url).hostname;
  if (finalHost !== "store.playstation.com") return json({ error: "store_unreachable" }, 502);
  const html = (await page.text()).slice(0, 4_000_000);
  const listing = parseStorePage(html, link);
  if (!listing.title) return json({ error: "no_listing", url: link.url }, 422);
  const res = json(listing, 200, { "Cache-Control": "public, max-age=86400" });
  ctx.waitUntil(cache.put(key, res.clone()));
  return res;
}
