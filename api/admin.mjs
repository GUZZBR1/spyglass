#!/usr/bin/env node
// Approve a beta request:  SPYGLASS_API=https://... ADMIN_SECRET=... node api/admin.mjs invite person@example.com 100
const [command, email, credits] = process.argv.slice(2);
const api = process.env.SPYGLASS_API ?? "http://127.0.0.1:8787";
if (command !== "invite" || !email || !/^\d+$/.test(credits ?? "") || !process.env.ADMIN_SECRET) {
  console.error("usage: ADMIN_SECRET=... node api/admin.mjs invite <email> <credits>");
  process.exit(2);
}
// One grant per person per day: running this again the same day only issues a new code.
const ref = `beta-${email.toLowerCase()}-${new Date().toISOString().slice(0, 10)}`;
const response = await fetch(`${api}/v1/admin/invites`, {
  method: "POST", headers: { authorization: `Bearer ${process.env.ADMIN_SECRET}` }, body: JSON.stringify({ email, credits: Number(credits), ref }),
});
const data = await response.json();
if (!response.ok) { console.error(data.error.message); process.exit(1); }
console.log(data.emailed ? `Invite emailed to ${data.email}. Balance: ${data.balance}.` : `Send this to ${data.email}:\n\n${data.message}`);
