import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { Busy, FormError } from "../ui.jsx";
import "./eventcards.css";

/** Where an event attendee is: what's done, the next step, and what's left. Every tick comes from their own records on the
    server, so someone who joined late or lost their place sees what to open now. Shown on the Dashboard; nothing for anyone else. */
export function CatchUp({ onShown }) {
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api("/event/catchup").then((r) => { setD(r); onShown?.(!!r.show); }).catch(() => {}); }, []);  // eslint-disable-line react-hooks/exhaustive-deps
  if (!d?.show) return null;
  const next = d.steps.find((s) => s.key === d.next);
  return (
    <section className="panel active ec" aria-label="Your event steps">
      <div className="row between">
        <span className="label">{d.event || "Your event"} · {d.done} of {d.total} done</span>
        <Busy className="btn sm ghost" onError={setErr} run={async () => { await api("/event/catchup/hide", { method: "POST" }); setD(null); onShown?.(false); }}>Hide this</Busy>
      </div>
      <div className="meter" aria-hidden="true"><i style={{ width: `${(d.done / d.total) * 100}%` }} /></div>
      <div className="ec-next">
        <div>
          <span className="label">Next for you</span>
          <h2>{next.label}</h2>
          <p className="small muted">{next.what}</p>
        </div>
        <Link className="btn primary" to={next.path}>Continue</Link>
      </div>
      <FormError msg={err} />
      <details>
        <summary className="small">Joined late? See every step</summary>
        <ol className="ec-steps">
          {d.steps.map((s) => (
            <li key={s.key} className={s.done ? "done" : ""}>
              <span><span className="ec-tick" aria-hidden="true">{s.done ? "✓" : ""}</span>{s.label}<span className="sr-only">{s.done ? " (done)" : " (not done yet)"}</span></span>
              <Link className="btn sm ghost" to={s.path} aria-label={`Open: ${s.label}`}>Open</Link>
            </li>
          ))}
        </ol>
      </details>
    </section>
  );
}

/** A small, read-only look at what the hub has for the owner's kind of business. The full templates stay with their coach. */
export function IndustryCard() {
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const load = (key) => api(`/industry-preview${key ? `?industry=${encodeURIComponent(key)}` : ""}`).then((r) => { setD(r); setErr(""); });
  useEffect(() => { load().catch(() => {}); }, []);
  if (!d || !d.industries.length) return null;
  return (
    <section className="panel ec" aria-label="For your industry">
      <div className="row between">
        <span className="label">For your industry{d.label && <> · <b className="paper">{d.label}</b></>}</span>
        <select className="select ec-pick" aria-label="Look at another industry" value={d.industry || ""} onChange={(e) => load(e.target.value).catch((x) => setErr(x.message))}>
          {!d.industry && <option value="" disabled>Pick your industry…</option>}
          {d.industries.map((i) => <option key={i.key} value={i.key}>{i.label}</option>)}
        </select>
      </div>
      {d.industry ? <>
        <div className="ec-parts">
          {d.parts.map((p) => (
            <div key={p.key}>
              {p.path ? <Link to={p.path}>{p.title}</Link> : <b>{p.title}</b>}
              <ul>{p.items.map((x) => <li key={x}>{x}</li>)}</ul>
            </div>
          ))}
        </div>
        <p className="small muted">Examples from the ready-made set for this industry. Your coach or the OwnerDesk team can put the full set into your hub.</p>
      </> : <p className="small muted">Pick yours to see example SOPs, questions to ask new inquiries and ways to get more leads.</p>}
      <FormError msg={err} />
    </section>
  );
}
