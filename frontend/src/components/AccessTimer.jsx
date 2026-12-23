import React, { useEffect, useMemo, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useHub } from "../ui.jsx";

const two = (n) => String(n).padStart(2, "0");

/** The access code's free access, counting down to its real end at the top of every page. At zero the hub is read again, and
    the server decides what's open. It runs on the server's clock, so a phone set to the wrong time shows the right one. */
export default function AccessTimer({ me }) {
  const { refresh } = useHub();
  const loc = useLocation();
  const a = me.viewing ? null : me.code_access;
  const ends = useMemo(() => (a ? Date.now() + (new Date(a.until) - new Date(a.now)) : 0), [a?.until, a?.now]);  // eslint-disable-line react-hooks/exhaustive-deps
  const [left, setLeft] = useState(() => ends - Date.now());
  useEffect(() => {
    if (!ends) return undefined;
    let asked = 0;
    const tick = () => {
      const ms = ends - Date.now();
      setLeft(ms);
      if (ms <= 0 && Date.now() - asked > 5000) { asked = Date.now(); refresh(); }
    };
    tick();
    const t = setInterval(tick, 1000);
    return () => clearInterval(t);
  }, [ends, refresh]);
  if (!a) return null;
  const s = Math.max(0, Math.ceil(left / 1000));
  const d = Math.floor(s / 86400);
  const clock = `${d ? `${d}d ` : ""}${two(Math.floor((s % 86400) / 3600))}:${two(Math.floor((s % 3600) / 60))}:${two(s % 60)}`;
  const at = new Date(a.until).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit", timeZone: "Asia/Kolkata" });
  return (
    <div className={`access-timer ${s < 3600 ? "soon" : ""}`}>
      <span>Free access ends in <b role="timer" title={at}>{clock}</b></span>
      {me.workspace.role === "owner" && loc.pathname !== "/plans" && <Link className="btn sm primary" to="/plans">Subscribe</Link>}
    </div>
  );
}
