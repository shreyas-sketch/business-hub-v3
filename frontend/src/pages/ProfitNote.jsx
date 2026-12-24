import React, { useEffect, useState } from "react";
import { api, rs, waLink } from "../api.js";
import { Busy, Copy, Field, FormError, Gate, LoadError, Sheet, Switch, useHub, useLoad } from "../ui.jsx";
import { Loading } from "../v2.jsx";
import "./profitnote.css";

/* Monday profit note: what was kept last week, what's overdue, and one job for today — as a voice note and in writing.
   Every number comes from the owner's own answers and records; nothing is guessed. */

const d = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
const r0 = (n) => rs(Math.round(n));
const num = (v) => Number(String(v).replace(/[₹,\s]/g, ""));
const bad = (v, max) => String(v).trim() === "" || !Number.isFinite(num(v)) || num(v) < 0 || num(v) > max;

function Setup({ data, onSaved, onCancel }) {
  const s = data.setup;
  const [spend, setSpend] = useState(s ? String(s.spend_per_100) : "");
  const [monthly, setMonthly] = useState(s ? String(s.monthly_costs) : data.suggested_costs ? String(data.suggested_costs) : "");
  const [lang, setLang] = useState(s?.lang || "en");
  const [err, setErr] = useState("");
  const save = async () => {
    if (bad(spend, 99)) throw new Error("Out of ₹100 of sales, type how much you spend: a number from 0 to 99.");
    if (bad(monthly, 1e9)) throw new Error("Type your monthly costs in rupees, like 60000.");
    onSaved(await api("/profit-note/setup", { method: "PUT", body: { spend_per_100: num(spend), monthly_costs: num(monthly), lang } }));
  };
  return (
    <div className="panel active">
      <span className="label">{s ? "Your costs" : "Two questions, once"}</span>
      <Field label="When you sell for ₹100, how much of it goes on material, labour and delivery?" hint="Your best estimate is fine. If a ₹1,000 order costs you ₹700 to make and deliver, type 70.">
        <input className="input" inputMode="decimal" value={spend} onChange={(e) => setSpend(e.target.value)} placeholder="70" />
      </Field>
      <Field label="What do you pay every month, even if you sell nothing? (₹)"
        hint={`Rent, office salaries, your own salary, loan EMIs, electricity, internet. Leave out anything you counted above.${!s && data.suggested_costs ? " Filled in from your Business Brain." : ""}`}>
        <input className="input" inputMode="decimal" value={monthly} onChange={(e) => setMonthly(e.target.value)} placeholder="60000" />
      </Field>
      <Field label="Your note's language">
        <select className="select" value={lang} onChange={(e) => setLang(e.target.value)}><option value="en">English</option><option value="hi">हिंदी</option></select>
      </Field>
      <FormError msg={err} />
      <div className="row">
        <Busy className="btn primary" run={save} onError={setErr}>{s ? "Save" : "Make my first note"}</Busy>
        {onCancel && <button type="button" className="btn ghost" onClick={onCancel}>Cancel</button>}
      </div>
    </div>
  );
}

/** The whole file is fetched first: iPhones won't stream audio from a page like ours, and one tap then plays at once. */
function Voice({ script }) {
  const [src, setSrc] = useState(null);
  const [err, setErr] = useState("");
  const [again, setAgain] = useState(0);
  useEffect(() => {
    let live = true, url = null;
    setSrc(null); setErr("");
    fetch("/api/profit-note/audio", { credentials: "same-origin" }).then(async (res) => {
      if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error(typeof b.detail === "string" ? b.detail : ""); }
      const blob = await res.blob();
      if (live) { url = URL.createObjectURL(blob); setSrc(url); }
    }).catch((e) => live && setErr((e instanceof TypeError ? "" : e.message) || "The voice didn't load. Try again in a minute."));
    return () => { live = false; if (url) URL.revokeObjectURL(url); };
  }, [script, again]);
  return (
    <div className="pn-voice" aria-live="polite">
      {src ? <audio controls src={src} aria-label="Your voice note" />
        : err ? <div className="row"><span className="small muted">{err}</span><button type="button" className="btn sm" onClick={() => setAgain((x) => x + 1)}>Try again</button></div>
        : <p className="small muted">Getting your voice note ready…</p>}
    </div>
  );
}

function Sales({ note, onSaved }) {
  const s = note.sales;
  const [open, setOpen] = useState(s.amount === null);
  const [v, setV] = useState(s.amount === null ? "" : String(s.amount));
  const [err, setErr] = useState("");
  const put = async (sales) => {
    const out = await api("/profit-note/sales", { method: "PUT", body: { week: note.from, sales } });
    onSaved(out); setOpen(out.note.sales.amount === null); setV(out.note.sales.amount === null ? "" : String(out.note.sales.amount));
  };
  if (!open) {
    return (
      <div className="row between">
        <span className="small muted">{s.source === "typed" ? "Sales you typed." : "Sales from your invoices and sales sheets in OwnerDesk. Sold more than this? Change it."}
          {s.gst_unknown ? " Some sales have no GST shown, so GST may be counted in them." : ""}</span>
        <button type="button" className="btn sm" onClick={() => setOpen(true)}>Change sales</button>
      </div>
    );
  }
  return (
    <div>
      <div className="pn-sales">
        <Field label={`Total sales, ${d(note.from)} – ${d(note.to)} (₹, without GST)`}>
          <input className="input" inputMode="decimal" value={v} onChange={(e) => setV(e.target.value)} placeholder="210000" />
        </Field>
        <Busy className="btn primary" onError={setErr} run={async () => { if (bad(v, 1e10)) throw new Error("Type last week's sales in rupees, like 210000."); await put(num(v)); }}>Show what I kept</Busy>
      </div>
      {s.source === "typed" && s.records !== null && <Busy className="btn sm ghost" onError={setErr} run={() => put(null)}>Use {r0(s.records)} from my records</Busy>}
      <FormError msg={err} />
    </div>
  );
}

function Job({ note, onSaved }) {
  const j = note.job;
  const title = j.kind === "due" ? <>Call {j.name}, who owes you {r0(j.amount)}</>
    : j.kind === "quote" ? <>Call {j.name} about your {r0(j.amount)} quotation</> : <>Ask one happy customer to share your number</>;
  const done = (v) => api("/profit-note/done", { method: "POST", body: { done: v } }).then(onSaved);
  return (
    <div className="panel active pn-job">
      <span className="label">{note.done_at ? "Done ✓" : "Your one job today"}</span>
      <h2>{title}</h2>
      {!note.done_at && <p className="pn-msg">{j.message}</p>}
      <div className="row">
        {note.done_at ? <Busy className="btn sm ghost" run={() => done(false)}>Not done yet</Busy> : <>
          <a className="btn primary" href={waLink(j.message, j.phone)} target="_blank" rel="noreferrer">Open in WhatsApp</a>
          {j.phone && <a className="btn" href={`tel:${j.phone}`}>Call</a>}
          <Copy text={j.message} label="Copy message" />
          <Busy className="btn" run={() => done(true)}>I've done this</Busy>
        </>}
      </div>
    </div>
  );
}

function Inner() {
  const { toast } = useHub();
  const [loaded, , error] = useLoad("/profit-note");
  const [fresh, setFresh] = useState(null);
  const [edit, setEdit] = useState(false);
  const data = fresh || loaded;
  const sheet = (body) => (
    <Sheet title={<>What you <em>kept</em> last week.</>} sub="A short voice note every Monday: what you kept last week, what's overdue, and one job for today.">{body}</Sheet>
  );
  if (error && !data) return sheet(<LoadError err={error} />);
  if (!data) return sheet(<Loading />);
  if (!data.setup || edit) {
    return sheet(<div className="pn"><Setup data={data} onCancel={edit ? () => setEdit(false) : null} onSaved={(x) => { setFresh(x); setEdit(false); }} /></div>);
  }
  const n = data.note, p = n.profit;
  return sheet(
    <div className="pn">
      <div className="panel">
        <span className="label">Last week · {d(n.from)} – {d(n.to)}</span>
        {p && <><span className={`pn-kept ${p.kept < 0 ? "short" : ""}`}>{r0(Math.abs(p.kept))}</span>
          <span className="muted">{p.kept < 0 ? "short, after your costs (estimate)" : "is about what you kept, after your costs (estimate)"}</span></>}
        {data.voice && <Voice script={n.script} />}
        <div className="pn-lines" lang={data.setup.lang}>{n.lines.map((l) => <p key={l}>{l}</p>)}</div>
        <div><Busy className="btn" run={async () => { await api("/profit-note/send", { method: "POST" }); toast("Sent to your WhatsApp"); }}>Send to my WhatsApp now</Busy></div>
      </div>
      <Job note={n} onSaved={setFresh} />
      <div className="panel">
        <span className="label">How it's worked out</span>
        {p && <div className="pn-sum">
          <div><span>Sales</span><span>{r0(p.sales)}</span></div>
          <div><span>Material, labour and delivery ({data.setup.spend_per_100}%)</span><span>− {r0(p.direct)}</span></div>
          <div><span>One week of your {r0(data.setup.monthly_costs)} monthly costs</span><span>− {r0(p.fixed)}</span></div>
          <div><span>{p.kept < 0 ? "Short by" : "You kept"}</span><span>{r0(Math.abs(p.kept))}</span></div>
        </div>}
        <Sales key={`${n.from}-${n.sales.source}`} note={n} onSaved={setFresh} />
        <p className="small muted">An estimate from your own numbers, before income tax. Your team can't see this page.</p>
      </div>
      <div className="row between">
        <Switch checked={data.on} label={data.on ? "WhatsApp me every Monday at 9:30am" : "Monday message is off"}
          onChange={(on) => api("/profit-note/switch", { method: "PATCH", body: { on } }).then(setFresh).catch((e) => !e.handled && toast(e.message, "err"))} />
        <button type="button" className="btn sm" onClick={() => setEdit(true)}>Change my costs or language</button>
      </div>
    </div>
  );
}

export default function ProfitNote() {
  return (
    <Gate feature="profit_note" role="owner" what="A short voice note every Monday: what you kept last week, what's overdue, and one job for today."><Inner /></Gate>
  );
}
