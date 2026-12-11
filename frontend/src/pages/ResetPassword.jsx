import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { Logo, useHub } from "../ui.jsx";

/** /reset#<token>: the link from the "Forgot your password?" email. The token sits after "#", so it never reaches a server log.
    Choosing a new password logs out every other session and logs this one in. */
export default function ResetPassword() {
  const { refresh, toast } = useHub();
  const [token] = useState(() => decodeURIComponent((window.location.hash || "").replace(/^#/, "")));
  const [state, setState] = useState(null);       // null: checking · {ok, email}
  const [pw, setPw] = useState("");
  const [again, setAgain] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (token.length < 20) { setState({ ok: false }); return; }
    api("/auth/password/reset/check", { method: "POST", body: { token } }).then(setState).catch(() => setState({ ok: false }));
  }, [token]);
  const save = async (e) => {
    e.preventDefault();
    if (pw !== again) { toast("The two passwords aren't the same.", "err"); return; }
    setBusy(true);
    try {
      await api("/auth/password/reset", { method: "POST", body: { token, password: pw } });
      window.history.replaceState(null, "", "/reset");     // the used token leaves the address bar
      await refresh();
      toast("Your new password is saved. You're logged in.");
      window.location.href = "/";
    } catch (err) { toast(err.message, "err"); } finally { setBusy(false); }
  };
  return (
    <div className="public" style={{ maxWidth: 680 }}>
      <header><Link to="/" className="mark"><Logo h={40} /><span>Back</span></Link></header>
      <section className="title-sheet login-sheet">
        <span className="kicker">Your password</span>
        {!state ? <h1 style={{ fontSize: 38 }}>Checking your <em>link</em>…</h1> : !state.ok ? (
          <>
            <h1 style={{ fontSize: 38 }}>This link has <em>expired</em>.</h1>
            <p className="sub">Reset links work once, for a short time. Ask for a new one, or log in with the 6-digit code on your WhatsApp.</p>
            <div className="row"><a className="btn primary" href="/login?way=email&forgot=1">Send a new link</a><a className="btn ghost" href="/login">Log in with my mobile</a></div>
          </>
        ) : (
          <>
            <h1 style={{ fontSize: 38 }}>Choose a new <em>password</em>.</h1>
            <p className="sub">For {state.email}. You'll be logged out everywhere else.</p>
            <form className="stack" onSubmit={save}>
              <label className="field"><span className="label">New password</span>
                <input className="input" type="password" autoComplete="new-password" minLength={8} maxLength={200} value={pw} onChange={(e) => setPw(e.target.value)} required autoFocus placeholder="At least 8 characters" />
              </label>
              <label className="field"><span className="label">The same again</span>
                <input className="input" type="password" autoComplete="new-password" minLength={8} maxLength={200} value={again} onChange={(e) => setAgain(e.target.value)} required />
              </label>
              <button className="btn primary" disabled={busy || pw.length < 8 || !again}>{busy ? "Saving…" : "Save and log in"}</button>
            </form>
          </>
        )}
      </section>
    </div>
  );
}
