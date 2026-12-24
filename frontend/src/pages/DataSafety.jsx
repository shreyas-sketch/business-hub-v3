import React from "react";
import { Link } from "react-router-dom";
import { Logo, useHub } from "../ui.jsx";

/* "Is my data safe?" (/data-safety): open to everyone, logged in or not. Every line here is something the hub does today.
   Change the hub first, then the words: nothing goes on this page as a promise. */
const PARTS = [
  ["Who can see your hub", [
    "You. You log in with a code sent to your WhatsApp number, or with your email and password if you set one.",
    "Team members you add. Managers and staff see only the pages for their role, and you can remove them at any time.",
    "Your coach and the OwnerDesk team, to help you set up. Changes they make are listed on your “Your coach” page.",
    "Other business owners can't open your hub.",
  ]],
  ["What is public", [
    "Your website, digital card and free guide, once you publish them. Anyone with the link can open those.",
  ]],
  ["When you use AI", [
    "The details needed for that task are sent to an AI service, such as Anthropic or OpenAI, which writes the answer. For example, a quotation uses the customer's message and your price list.",
    "If a task doesn't need a customer's private details, leave them out of what you type.",
  ]],
  ["Other services", [
    "Some features need another company to do their part: WhatsApp messages go through a WhatsApp service, emails through an email service, and payments through Razorpay. Each gets what it needs for that job.",
  ]],
  ["Files and recordings", [
    "Bank statement: the file is read and not stored. The list of payments, with long numbers hidden, is deleted after 24 hours, or at once if you press “Delete it now”. What you add to Expenses stays, and so do monthly totals.",
    "Call recording in Call coach: the recording is not stored. The written call and its score are kept in your hub.",
    "Keys and passwords for accounts you connect are encrypted, and are never shown again in the hub.",
  ]],
  ["Taking your data out, or deleting it", [
    "Download your contacts and deals from CRM, and your expenses from Expenses, as a file.",
    "Ask the OwnerDesk team to delete your account. Your hub, website and team logins are removed. Payment records and the log of who made changes are kept.",
  ]],
  ["Please don't type these anywhere in the hub", [
    "Card numbers, bank passwords, PINs or OTPs. OwnerDesk only asks for its own login code, on its login and sign-up pages.",
  ]],
];

export default function DataSafety() {
  const { me } = useHub();
  return (
    <div className="public" style={{ maxWidth: 820 }}>
      <header><span className="mark"><Logo h={40} /></span><Link className="btn sm ghost" to={me ? "/" : "/login"}>{me ? "Back to my hub" : "Log in"}</Link></header>
      <div className="stack">
        <h1>Is my data <em>safe</em>?</h1>
        <p className="sub">Who can see what you put in OwnerDesk, where it goes, and how to take it out.</p>
        {PARTS.map(([title, lines]) => (
          <section key={title} className="panel">
            <h2>{title}</h2>
            <ul style={{ margin: 0, paddingLeft: 20, display: "grid", gap: 8 }}>{lines.map((x) => <li key={x}>{x}</li>)}</ul>
          </section>
        ))}
        <p className="small muted" style={{ marginBottom: 40 }}>Have a question this page doesn't answer? Ask your coach or the OwnerDesk team{me?.links?.support_email ? <> at <a href={`mailto:${me.links.support_email}`}>{me.links.support_email}</a></> : ""}.</p>
      </div>
    </div>
  );
}
