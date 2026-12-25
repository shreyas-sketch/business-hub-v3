import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { Busy, FormError, Logo, useHub } from "../ui.jsx";
import "./signup.css";

/**
 * v2.5: the 15-question sign-up form, right after a new owner signs up (filled on the welcome call before the event).
 * Opening screen → one question at a time (Next / Back, Submit on the last) → closing screen.
 * The answers go to their coach, who downloads them as a PDF.
 * "Skip for now" keeps the answers so far and goes on; the hub's event steps and the coach page lead back here.
 * `onDone`: the live event link shows it right after the account is made, and carries on to the pack form instead of the hub.
 */
export default function SignupForm({ onDone, doneButton }) {
  const { me, refresh } = useHub();
  const [d, setD] = useState(null);
  const [answers, setAnswers] = useState({});
  const [i, setI] = useState(-1);          // -1 opening screen, 0..14 the questions, 15 closing screen
  const [err, setErr] = useState("");
  useEffect(() => {
    api("/signup-form").then((x) => { setD(x); setAnswers(x.answers || {}); }).catch((e) => setErr(e.message));
  }, []);
  if (!d) return <div className="public"><div className="title-sheet">{err ? <FormError msg={err} /> : <p className="muted">Loading…</p>}</div></div>;

  const questions = d.sections.flatMap((s) => s.questions.map((q) => ({ ...q, section: s })));
  const q = questions[i];
  // the business info comes before the questions; after them, the brand message (first time) or the hub
  const leave = async () => {
    await refresh();
    if (onDone) { onDone(); return; }
    window.location.href = !me.progress?.profile ? "/start" : !me.progress?.brand ? "/brand?auto=1" : (me.landing || "/home");
  };

  const check = (qq) => {
    const a = answers[qq.id];
    if (qq.kind === "text") return (a || "").trim().length >= 3 ? "" : d.messages.text;
    if (qq.kind === "two") return Array.isArray(a) && a.length === 2 ? "" : d.messages.two;
    return a ? "" : d.messages.skipped;
  };
  const next = () => { const m = check(q); setErr(m); if (!m) setI(i + 1); };
  const pick = (opt) => {
    setErr("");
    if (q.kind === "two") {
      const cur = Array.isArray(answers[q.id]) ? answers[q.id] : [];
      const nextPicks = cur.includes(opt) ? cur.filter((x) => x !== opt) : cur.length < 2 ? [...cur, opt] : [cur[1], opt];
      setAnswers({ ...answers, [q.id]: nextPicks });
    } else {
      setAnswers({ ...answers, [q.id]: opt });
    }
  };
  const skip = async () => {
    await api("/signup-form/skip", { method: "POST", body: { answers } });
    await leave();
  };
  const submit = async () => {
    const m = check(q);
    if (m) { setErr(m); return; }
    try {
      await api("/signup-form", { method: "POST", body: { answers } });
      setI(questions.length);
    } catch (e) {
      // every answer is checked on its own screen first, so this is rare: go back to the first unanswered one
      const bad = questions.findIndex((x) => check(x));
      if (bad >= 0) setI(bad);
      setErr(e.message);
    }
  };

  return (
    <div className="public signup-form">
      <div className="title-sheet">
        <Logo />
        {i < 0 && (
          <>
            <h1>{d.intro.title}</h1>
            <p className="sub">{d.intro.intro}</p>
            <p className="muted">{d.intro.second}</p>
            <div className="row" style={{ gap: 8 }}>
              <button className="btn primary" onClick={() => setI(0)}>{d.done ? "Look at my answers" : Object.keys(answers).length ? "Carry on" : d.intro.button}</button>
              {!d.done && <Busy className="btn ghost" onError={setErr} run={skip}>Skip for now</Busy>}
            </div>
            {!d.done && <p className="small muted">Short of time? Skip and finish them later today. Your coach makes your X-Ray report from them.</p>}
            <FormError msg={err} />
          </>
        )}
        {q && (
          <>
            <div className="sf-progress" aria-label={`Question ${i + 1} of ${questions.length}`}>
              <span className="small muted">{q.section.title} · {i + 1} of {questions.length}</span>
              <div className="meter"><i style={{ width: `${Math.round(((i + 1) / questions.length) * 100)}%` }} /></div>
            </div>
            {q.section.line && q.section.questions[0].id === q.id && <p className="small muted">{q.section.line}</p>}
            <h2 className="sf-q">{i + 1}. {q.text}</h2>
            {q.kind === "text" ? (
              <textarea className="textarea" maxLength={300} rows={3} autoFocus value={answers[q.id] || ""} placeholder={q.example}
                aria-label={q.text} onChange={(e) => { setErr(""); setAnswers({ ...answers, [q.id]: e.target.value }); }} />
            ) : (
              <div className="sf-options" role={q.kind === "two" ? "group" : "radiogroup"} aria-label={q.text}>
                {q.options.map((o) => {
                  const on = q.kind === "two" ? (answers[q.id] || []).includes(o) : answers[q.id] === o;
                  return (
                    <button key={o} type="button" className={`sf-opt${on ? " on" : ""}`} role={q.kind === "two" ? "checkbox" : "radio"} aria-checked={on}
                      onClick={() => pick(o)}>{o}</button>
                  );
                })}
              </div>
            )}
            <FormError msg={err} />
            <div className="row" style={{ gap: 8 }}>
              <button className="btn ghost" type="button" onClick={() => { setErr(""); setI(i - 1); }}>Back</button>
              {i < questions.length - 1 ? <button className="btn primary" type="button" onClick={next}>Next</button>
                : <Busy className="btn primary" run={submit}>Submit</Busy>}
              {!d.done && <Busy className="btn ghost sf-skip" onError={setErr} run={skip}>Skip for now</Busy>}
            </div>
          </>
        )}
        {i >= questions.length && (
          <>
            <h1>{d.closing.title}</h1>
            <p className="sub">{d.closing.line}</p>
            <button className="btn primary" onClick={leave}>{doneButton || d.closing.button}</button>
          </>
        )}
      </div>
    </div>
  );
}
