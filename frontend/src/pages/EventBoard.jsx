import React, { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { localPhone, rs } from "../api.js";
import { LoadError, useLoad } from "../ui.jsx";
import { Empty, Loading, Pill } from "../v2.jsx";

const EVERY = 30000;     // the coaches run the day from this screen, so it reads itself again every half minute

/** The event day, live: a tick for each step an owner has done, a count for each step, and the SIX list. */
export function EventBoard({ cohort = "", admin }) {
  const [d, reload, err] = useLoad(`/coach/board${cohort ? `?cohort=${encodeURIComponent(cohort)}` : ""}`);
  const [show, setShow] = useState("");
  const [at, setAt] = useState(null);
  useEffect(() => { if (d) setAt(new Date()); }, [d]);
  useEffect(() => {
    const again = () => { if (!document.hidden) reload(); };
    const t = setInterval(again, EVERY);
    document.addEventListener("visibilitychange", again);     // back on this tab: read it at once
    return () => { clearInterval(t); document.removeEventListener("visibilitychange", again); };
  }, [reload]);
  const rows = useMemo(() => (d?.owners || []).filter((o) => (show === "six" ? o.six : show === "not" ? !o.started : true)), [d, show]);
  if (!d) return <div className="panel">{err ? <LoadError err={err} /> : <Loading />}</div>;
  if (!d.total) return null;
  return (
    <div className="panel">
      <div className="row between">
        <span className="label">Event day, live{d.cohort ? ` · ${d.cohort}` : ""}</span>
        <span className="small muted" role="status">{err ? "Couldn't refresh. Trying again." : at ? `Updated ${at.toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit", second: "2-digit" })}` : ""}</span>
      </div>
      <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
        <button className={`btn sm ${show ? "ghost" : ""}`} aria-pressed={!show} onClick={() => setShow("")}>All {d.total}</button>
        <button className={`btn sm ${show === "six" ? "" : "ghost"}`} aria-pressed={show === "six"} onClick={() => setShow("six")}>SIX list {d.six}</button>
        <button className={`btn sm ${show === "not" ? "" : "ghost"}`} aria-pressed={show === "not"} onClick={() => setShow("not")}>Not started {d.not_started}</button>
        {d.six > 0 && <a className="btn sm" href={`/api/coach/six.csv${d.cohort ? `?cohort=${encodeURIComponent(d.cohort)}` : ""}`} download>Download the SIX list</a>}
      </div>
      <p className="small muted">Six builds: {d.builds.map((b) => `${b.label} ${b.count}`).join(" · ")}</p>
      {!rows.length ? <Empty>{show === "six" ? "Nobody has finished all six yet." : "Everyone has started."}</Empty> : (
        <div style={{ overflowX: "auto" }}>
          <table className="t">
            <thead><tr>
              <th>Owner</th><th>Six</th>
              {d.steps.map((s) => <th key={s.key} className="small">{s.label}<div className="muted">{s.count} of {d.total}</div></th>)}
            </tr></thead>
            <tbody>{rows.map((o) => (
              <tr key={o.id}>
                <td style={{ minWidth: 190 }}>
                  <Link to={`/coach/clients/${o.id}`}><b>{o.name || localPhone(o.phone)}</b></Link>
                  <div className="small muted">{o.business || "No business name yet"}</div>
                  {(o.sales || o.team) && <div className="small muted">{[o.sales, o.team && `${o.team} people`].filter(Boolean).join(" · ").replace("Just me people", "Works alone")}</div>}
                  {admin && <div className="small muted">{o.coach ? `Coach: ${o.coach}` : "No coach yet"}</div>}
                  <div className="row small" style={{ gap: 10 }}>
                    <a href={`tel:${o.phone}`}>Call</a>
                    {o.page && <a href={o.page} target="_blank" rel="noopener noreferrer">Open their page</a>}
                  </div>
                </td>
                <td>{o.six ? <Pill kind="on">All six</Pill> : <Pill kind={o.done ? "warn" : "off"}>{o.done} of 6</Pill>}</td>
                {d.steps.map((s) => <td key={s.key} style={{ textAlign: "center" }}>{o.steps[s.key]
                  ? <b className="ok-text" role="img" aria-label={`${s.label}: done`}>✓</b> : <span className="muted" role="img" aria-label={`${s.label}: not yet`}>–</span>}
                  {s.key === "profit" && o.profit && <div className="small" style={{ minWidth: 150 }}><b className="money">{rs(o.profit.monthly)}</b> a month<div className="muted">{o.profit.headache}</div></div>}</td>)}
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
    </div>
  );
}
