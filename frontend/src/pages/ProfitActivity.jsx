import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ago, api, rs } from "../api.js";
import { Busy, Field, FormError, LoadError, Sheet, Stat, useHub, useLoad } from "../ui.jsx";
import { Loading, Num } from "../v2.jsx";

const BLANK = { headache: "", times: "", cost: "", part: "" };
/* A first guess at the part that fixes it, from the owner's own words; they can always pick another. The first match wins. */
const GUESS = [
  ["payments", /\bpay(s|ing|ment|ments)?\b|udhaa?r|overdue|collect|recover|credit|dues|paisa|outstanding/i],
  ["compliance", /\bgst|\btax|\btds|return filing|penalt|late fee|complian|licen[cs]e/i],
  ["quotations", /quot|estimate|proposal|invoice|\bbill/i],
  ["knowhow", /\bleaves?\b|\bleft\b|resign|quit|only (he|she|they|one)|depend/i],
  ["inquiries", /repl(y|ies)|follow|enquir|inquir|\bleads?\b|missed call|respon/i],
  ["sops", /mistake|error|wrong|rework|staff|team|train|repeat|again|delay|late|wast|return|damage/i],
  ["prospects", /new customer|no customer|\bsales\b|orders?\b|clients?\b/i],
  ["website", /website|online|google|nobody knows|found/i],
  ["brand", /brand|post|social|instagram|design|marketing/i],
];
const guess = (t) => (GUESS.find(([, rx]) => rx.test(t)) || [""])[0];
const num = (x) => Number(x) || 0;

/** What's wrong with the boxes, in words, or "". The same limits as the server. */
function problem(f) {
  if (num(f.times) < 0 || num(f.cost) < 0) return "Numbers can't be below 0.";
  if (num(f.times) > 10000) return "Times a month can be at most 10,000.";
  if (num(f.cost) > 1e9) return "Cost each time can be at most ₹100 crore.";
  return "";
}

/** The event's live profit activity: one headache × times a month × cost each time × half = profit back every month. */
export default function ProfitActivity() {
  const { toast } = useHub();
  const [d, , loadErr] = useLoad("/profit-activity");
  const [f, setF] = useState(BLANK);
  const [saved, setSaved] = useState(null);
  const [picked, setPicked] = useState(false);      // the owner chose the part: stop guessing
  const [err, setErr] = useState("");
  useEffect(() => {
    if (!d?.entry) return;
    setSaved(d.entry); setPicked(true);
    setF({ headache: d.entry.headache, times: d.entry.times, cost: d.entry.cost, part: d.entry.part });
  }, [d]);
  const head = { kicker: "Sales · Live profit activity", id: "SA-09", pillar: "Sales", money: true,
    title: <>What is your biggest headache <em>costing</em> you?</>,
    sub: "One headache, in your own numbers. See the profit you get back every month when half of it stops." };
  if (!d) return <Sheet {...head}>{loadErr ? <LoadError err={loadErr} /> : <Loading />}</Sheet>;
  const bad = problem(f);
  const ready = !bad && num(f.times) > 0 && num(f.cost) > 0;
  const loss = num(f.times) * num(f.cost);
  const back = Math.round(loss * d.share);
  const part = d.parts.find((p) => p.key === f.part);
  const same = saved && saved.headache === f.headache.trim() && saved.times === num(f.times) && saved.cost === num(f.cost) && saved.part === f.part;
  return (
    <Sheet {...head}>
      <div className="panel active">
        <Field label="1. Your biggest headache, in one line">
          <input className="input" maxLength={200} value={f.headache} placeholder="Customers pay late and I keep calling them"
            onChange={(e) => setF({ ...f, headache: e.target.value, part: picked ? f.part : guess(e.target.value) })} />
        </Field>
        <div className="grid2">
          <Field label="2. How many times a month?"><Num min="0" step="any" value={f.times} onChange={(v) => setF({ ...f, times: v })} /></Field>
          <Field label="3. What does it cost each time? (₹)"><Num min="0" step="any" value={f.cost} onChange={(v) => setF({ ...f, cost: v })} /></Field>
        </div>
        <div className="grid2">
          <Field label="4. How much of it a fix can stop" hint="Kept at half for everyone, so the number stays careful.">
            <input className="input" readOnly value="Half (50%)" />
          </Field>
          <Field label="5. The part of OwnerDesk that fixes it" hint={!picked && f.part ? "Our guess from your words. Change it if another fits better." : undefined}>
            <select className="select" value={f.part} onChange={(e) => { setPicked(true); setF({ ...f, part: e.target.value }); }}>
              <option value="">Choose…</option>
              {d.parts.map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}
            </select>
          </Field>
        </div>
      </div>
      <div aria-live="polite">
        <Stat label="Profit back every month" value={ready ? rs(back) : "—"} money
          note={ready ? `${num(f.times).toLocaleString("en-IN")} times × ${rs(num(f.cost))} = ${rs(loss)} lost a month. Half of that comes back.` : "Fill in boxes 2 and 3"} />
      </div>
      {ready && <p className="small muted">That's {rs(back * 12)} a year. Estimated from your own numbers.</p>}
      <FormError msg={bad || err} />
      <div className="row">
        <Busy className="btn primary" onError={setErr} disabled={!ready || f.headache.trim().length < 3 || !f.part || same} run={async () => {
          setErr("");
          const r = await api("/profit-activity", { method: "PUT", body: { headache: f.headache.trim(), times: num(f.times), cost: num(f.cost), part: f.part } });
          setSaved(r.entry); setPicked(true); setF({ ...f, headache: r.entry.headache });
          toast("Saved. Your coach can see it");
        }}>{same ? "Saved" : "Save"}</Busy>
        {part && <Link className="btn" to={part.path}>Open {part.label}</Link>}
        {saved && <span className="small muted">Last saved {ago(saved.updated_at)}: {rs(saved.monthly)} a month</span>}
      </div>
    </Sheet>
  );
}
