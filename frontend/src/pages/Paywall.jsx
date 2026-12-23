import React, { useState } from "react";
import { api } from "../api.js";
import { Busy, Field, FormError, Logo, useHub } from "../ui.jsx";
import { JoinPlans } from "./Plans.jsx";

/** Paid only (Admin → Onboarding): what a signed-up owner sees until they pay or enter an access code, and again when it ends. */
export default function Paywall() {
  const { me, refresh, toast, nav } = useHub();
  const [code, setCode] = useState("");
  const [err, setErr] = useState("");
  const ended = me.paywall.ended;
  const use = async () => {
    setErr("");
    await api("/access-code", { method: "POST", body: { code } });
    await refresh();
    toast("Your free access is on.");
    nav("/");
  };
  return (
    <div className="public" style={{ maxWidth: 860 }}>
      <header>
        <span className="mark"><Logo h={40} /></span>
        <button type="button" className="btn sm ghost" onClick={async () => { await api("/auth/logout", { method: "POST" }); window.location.href = "/"; }}>Log out</button>
      </header>
      <section className="title-sheet login-sheet">
        <span className="kicker">{me.membership?.name || "OwnerDesk Membership"}</span>
        {ended ? <h1 style={{ fontSize: 38 }}>Your free access has <em>ended</em>.</h1> : <h1 style={{ fontSize: 38 }}>Your account is <em>ready</em>.</h1>}
        <p className="sub">{ended ? "Everything you made is saved. Subscribe and carry on from where you stopped." : "Subscribe to open OwnerDesk, or enter your access code."}</p>
        <form className="stack" onSubmit={(e) => e.preventDefault()}>
          <Field label="Access code" hint={ended ? "Each code works once for an account." : "From your webinar or event."}>
            <input className="input mono" value={code} maxLength={40} autoCapitalize="characters" autoComplete="off" onChange={(e) => { setCode(e.target.value); setErr(""); }} />
          </Field>
          <FormError msg={err} />
          <div><Busy className="btn primary" disabled={code.trim().length < 4} onError={setErr} run={use}>Use code</Busy></div>
        </form>
        <JoinPlans />
      </section>
    </div>
  );
}
