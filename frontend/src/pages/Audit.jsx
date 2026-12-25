import React, { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, day } from "../api.js";
import { Busy, FormError, Sheet, Stat } from "../ui.jsx";
import { Loading } from "../v2.jsx";
import "./audit.css";

/* Engine Audit (v2.3): Have it or Missing for each line, nothing to type. A gap shows which result it hurts (stop the leak, bring
   more in, less firefighting; the server says which) and what fixes it. No hours. Audits saved before may hold ₹ figures; those
   show only when there are some. 0 tokens. */

const fmt = (n) => "₹" + new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(Math.round(n || 0));
const gapsWord = (n) => (n ? `${n} gap${n === 1 ? "" : "s"}` : "No gaps");
const CHOICES = [["have", "Have it"], ["missing", "Missing"]];
// an audit or draft saved when there was a "Not sure" answer: read as Missing
const statusOf = (s) => (s === "unsure" ? "missing" : s);
const NOTE = "Estimated from your own numbers.";

/** The results in this audit's order, with the gaps found so far (the server's engine_audit.result_rows, live). */
function resultsSoFar(items, answers) {
  const order = ["leak", "more", "fires", "numbers"];
  const out = {};
  items.forEach((it) => {
    const r = out[it.result.key] = out[it.result.key] || { ...it.result, gaps: 0 };
    if (answers[it.key]?.status === "missing") r.gaps += 1;
  });
  return order.filter((k) => out[k]).map((k) => out[k]);
}

/** Where the fix is: open now, opening on a day of the event, or in the plan. */
function Fix({ fix, small = true }) {
  if (!fix) return null;
  const cls = small ? "btn sm" : "btn";
  if (fix.state === "open") return <Link className={cls} to={fix.path}>Open {fix.label}</Link>;
  if (fix.state === "day") return <span className="pill on">{fix.label} · opens on Day {fix.opens_day}</span>;
  return <Link className={`${cls} money`} to="/plans">Unlock {fix.label}</Link>;
}

function Totals({ results, inPlace, total }) {
  return (
    <div className="au-totals" aria-live="polite">
      <div className="au-tot-grid">
        <div><span className="label">In place</span><b>{inPlace} of {total}</b></div>
        {results.map((r) => <div key={r.key}><span className="label">{r.label}</span><b>{gapsWord(r.gaps)}</b></div>)}
      </div>
    </div>
  );
}

function Item({ it, n, a, onChange }) {
  const gap = a.status === "missing";
  return (
    <div className={`au-item ${a.status ? `is-${a.status}` : ""}`}>
      <p className="au-st" id={`au-${it.key}`}><span className="au-num">{n}.</span> {it.statement}</p>
      <div className="au-choice" role="group" aria-labelledby={`au-${it.key}`}>
        {CHOICES.map(([v, w]) => (
          <button key={v} type="button" aria-pressed={a.status === v} onClick={() => onChange({ status: v })}>{w}</button>
        ))}
      </div>
      {gap && (
        <div className="au-gap">
          <p className="small"><span className="muted">Hurts:</span> <b>{it.result.label}</b></p>
          <div className="au-fix"><span className="small muted">Fixed by</span><Fix fix={it.fix} /></div>
        </div>
      )}
    </div>
  );
}

function cleanAnswers(answers) {
  const out = {};
  Object.entries(answers).forEach(([k, a]) => {
    if (!a || !a.status) return;
    out[k] = { status: statusOf(a.status) };
  });
  return out;
}

function Take({ data, initial, onDone, onCancel }) {
  const [answers, setAnswers] = useState(initial.answers || {});
  const [err, setErr] = useState("");
  const items = data.items;
  const label = useMemo(() => Object.fromEntries((data.engines || []).map((e) => [e.key, e.label])), [data.engines]);
  const results = useMemo(() => resultsSoFar(items, answers), [items, answers]);
  const n = items.filter((it) => answers[it.key]?.status).length;

  // Save the answers so far a moment after the last change (one small write), so a refresh or another phone picks up here.
  const first = useRef(true);
  useEffect(() => {
    if (first.current) { first.current = false; return undefined; }
    const t = setTimeout(() => {
      api("/audit/draft", { method: "PUT", body: { answers: cleanAnswers(answers) } }).catch(() => {});
    }, 1500);
    return () => clearTimeout(t);
  }, [answers]);

  const submit = async () => {
    onDone(await api("/audit", { method: "POST", body: { answers: cleanAnswers(answers) } }));
  };

  return (
    <div className="au-take">
      <div className="panel">
        <span className="label">How it works</span>
        <p>Tap <b>Have it</b> or <b>Missing</b> for each of the {items.length} lines. Each gap shows which result it hurts
          and what fixes it. It takes about 3 minutes and uses 0 tokens.</p>
      </div>

      <section className="panel au-engine">
        {items.map((it, i) => (
          <React.Fragment key={it.key}>
            {(i === 0 || items[i - 1].engine !== it.engine) && (
              <span className="label au-group">{(label[it.engine] || it.engine)} audit</span>
            )}
            <Item it={it} n={i + 1} a={answers[it.key] || {}} onChange={(a) => setAnswers({ ...answers, [it.key]: a })} />
          </React.Fragment>
        ))}
      </section>

      <Totals results={results} inPlace={items.filter((it) => answers[it.key]?.status === "have").length} total={items.length} />
      <FormError msg={err} />
      <div className="row">
        <Busy className="btn primary" disabled={n < items.length} run={submit} onError={setErr}>See my result</Busy>
        {onCancel && <button className="btn ghost" onClick={onCancel}>Cancel</button>}
        <span className="small muted">{n} of {items.length} answered</span>
      </div>
    </div>
  );
}
async function shareCard(id) {
  const url = `/api/audit/${id}/card.png`;
  try {
    const blob = await (await fetch(url, { credentials: "same-origin" })).blob();
    const file = new File([blob], "engine-audit.png", { type: "image/png" });
    if (navigator.canShare && navigator.canShare({ files: [file] })) {
      await navigator.share({ files: [file], title: "My Engine Audit" });
      return;
    }
  } catch (e) {
    if (e && e.name === "AbortError") return;
  }
  window.open(url, "_blank", "noopener");
}

function Result({ data, audit, onRetake }) {
  const [year, setYear] = useState(false);
  const t = audit.totals;
  const fixes = Object.fromEntries(data.items.map((i) => [i.key, i.fix]));
  const statements = Object.fromEntries(audit.answers.map((r) => [r.item_key, r]));
  const gaps = audit.answers.filter((r) => statusOf(r.status) === "missing");
  const c = audit.change;
  const m = year ? 12 : 1;
  const per = year ? "year" : "month";
  const money = t.cost_month > 0;   // audits from before the page stopped asking may hold ₹ figures
  return (
    <div className="stack au-result">
      <div className="statgrid">
        {money && <Stat label={`Cost of gaps / ${per}`} value={fmt(t.cost_month * m)} money />}
        {money && <Stat label={`Growth unlocked / ${per}`} value={fmt(t.growth_month * m)} money />}
        {audit.results.map((r) => <Stat key={r.key} label={r.label} value={gapsWord(r.gaps)} />)}
      </div>
      {!money && <span className="small muted">Which result your gaps hurt. From your own answers.</span>}
      {money && <div className="row between au-note">
        <span className="small muted">
          {NOTE} Not a promise or a guarantee.{t.capped ? ` Growth is capped at a conservative level: ${t.cap_pct}% of a month's sales (${fmt(t.cap_amount)}).` : ""}
        </span>
        <div className="au-toggle" role="group" aria-label="Show totals for">
          <button type="button" aria-pressed={!year} onClick={() => setYear(false)}>Month</button>
          <button type="button" aria-pressed={year} onClick={() => setYear(true)}>Year</button>
        </div>
      </div>}
      {c && (
        <p className="small">
          Since your last audit ({day(c.since)}): {c.in_place > 0 ? `${c.in_place} more in place` : c.in_place < 0 ? `${-c.in_place} fewer in place` : "the same number in place"}
          {c.cost_month !== 0 && money ? `, gaps cost ${fmt(Math.abs(c.cost_month))} a month ${c.cost_month < 0 ? "less" : "more"}` : ""}.
        </p>
      )}

      <div className="panel">
        <span className="label">Your engines</span>
        <div className="au-score">
          {audit.engines.map((e) => (
            <div key={e.key} className="au-srow">
              <div className="row between"><b>{e.label}</b><span className="small muted">{e.in_place} of {e.total} in place</span></div>
              <div className="meter"><i style={{ width: `${e.total ? (e.in_place / e.total) * 100 : 0}%` }} /></div>
              {e.cost_month > 0 && <span className="small muted">Gaps: <span className="money">{fmt(e.cost_month)}</span> a month</span>}
            </div>
          ))}
        </div>
      </div>

      {audit.top_gaps.length > 0 && (
        <div className="panel active">
          <span className="label">Your top {audit.top_gaps.length} gap{audit.top_gaps.length > 1 ? "s" : ""}</span>
          {audit.top_gaps.map((k, i) => {
            const r = statements[k];
            if (!r) return null;
            return (
              <div key={k} className="au-top">
                <span className="au-n">{i + 1}</span>
                <div className="stack" style={{ gap: 6 }}>
                  <b>{r.statement}</b>
                  <span className="small muted">
                    {r.monthly_cost > 0 && <><span className="money">{fmt(r.monthly_cost)}</span> a month · </>}Hurts: {r.result.label}
                  </span>
                  <div><Fix fix={fixes[k]} /></div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {gaps.length > audit.top_gaps.length && (
        <details className="panel">
          <summary>All {gaps.length} gaps and what fixes them</summary>
          {gaps.map((r) => (
            <div key={r.item_key} className="au-gaprow">
              <span>{r.statement}<span className="small muted"> · Hurts: {r.result.label}</span></span>
              <Fix fix={fixes[r.item_key]} />
            </div>
          ))}
        </details>
      )}

      {(() => {
        const done = new Set(audit.answers.map((r) => r.item_key));
        const fresh = (data.items || []).filter((it) => !done.has(it.key));
        if (!fresh.length || (data.latest && audit.id !== data.latest.id)) return null;
        const names = [...new Set(fresh.map((it) => it.engine))].map((k) => (data.engines || []).find((e) => e.key === k)?.label || k);
        return (
          <div className="panel au-new">
            <span className="label">New · {names.join(" and ")} audit</span>
            <p><b>{fresh.length} new {fresh.length === 1 ? "question" : "questions"}</b> for the {names.join(" and ")} {names.length === 1 ? "engine" : "engines"}.
              Your answers from {day(audit.completed_at)} are kept — only the new ones are left to answer.</p>
            <button className="btn primary" onClick={onRetake}>Answer the {fresh.length} new {fresh.length === 1 ? "question" : "questions"}</button>
          </div>
        );
      })()}

      <div className="row">
        <a className="btn primary" href={`/api/audit/${audit.id}/pdf`}>Download the PDF</a>
        <button className="btn" onClick={() => shareCard(audit.id)}>Share the image</button>
        <button className="btn ghost" onClick={onRetake}>Take the audit again</button>
      </div>

      {data.history.length > 1 && (
        <div className="panel">
          <span className="label">Your audits</span>
          {data.history.map((h, i) => (
            <div key={h.id} className="au-hist">
              <span>{i === 0 ? "Latest · " : ""}{day(h.completed_at)}</span>
              <span className="small muted">{h.in_place} of {h.total} in place{h.cost_month > 0 && <> · <span className="money">{fmt(h.cost_month)}</span>/mo</>}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default function Audit() {
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");
  const [taking, setTaking] = useState(false);
  const [shown, setShown] = useState(null);
  const load = () => api("/audit").then((d) => { setData(d); return d; }).catch((e) => setErr(e.message));
  useEffect(() => { load(); }, []);

  const head = { kicker: "Start · Engine Audit", id: "EA-01", pillar: "Start" };
  if (err) return <Sheet {...head} title={<>Your <em>Engine Audit</em>.</>}><FormError msg={err} /></Sheet>;
  if (!data) return <Sheet {...head} title={<>Your <em>Engine Audit</em>.</>}><Loading /></Sheet>;
  const audit = shown || data.latest;
  if (audit && !taking) {
    return (
      <Sheet {...head} title={<><em>{audit.totals.in_place} of {audit.totals.total}</em> in place across your engines.</>}
        sub={`Your Engine Audit from ${day(audit.completed_at)}. Fix the top gaps first — each one opens the part of the hub that does it.`}>
        <Result data={data} audit={audit} onRetake={() => { setShown(null); setTaking(true); }} />
      </Sheet>
    );
  }
  const initial = data.draft && Object.keys(data.draft.answers || {}).length
    ? { answers: Object.fromEntries(Object.entries(data.draft.answers).map(([k, a]) => [k, { status: statusOf(a?.status) }])) }
    : data.latest ? { answers: Object.fromEntries(data.latest.answers.map((r) => [r.item_key, { status: statusOf(r.status) }])) }
      : { answers: {} };
  return (
    <Sheet {...head} title={<>Have it, or <em>missing?</em></>}
      sub="See what is in place in your business, which result each gap hurts, and what fixes it.">
      <Take data={data} initial={initial} onCancel={data.latest ? () => setTaking(false) : null}
        onDone={async (res) => { await load(); setShown(res); setTaking(false); window.scrollTo(0, 0); }} />
    </Sheet>
  );
}
