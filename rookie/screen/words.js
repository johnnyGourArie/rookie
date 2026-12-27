// Plain words for what the program calls things.
import {app} from "./core.js";

const SKILLS = {billing: "Bills", credits: "Money back", "data-usage": "Data", identity: "ID check",
  "late-fees": "Late fees", offers: "Discounts", payments: "Payments", roaming: "Trips abroad"};
export const skillName = (skill) => SKILLS[skill] || skill;

// What a tool is doing, and what is true once it has.
const DOES = {
  verify_identity: ["Checks the ID", ""],
  open_skill: ["Reads the rules", ""],
  waive_late_fee: ["Cancels the late fee", "Late fee cancelled"],
  create_payment_plan: ["Splits the bill", "Bill split into payments"],
  send_payment_link: ["Texts a payment link", "Payment link sent"],
  add_travel_bundle: ["Adds the travel bundle", "Travel bundle added"],
  turn_on_usage_alert: ["Turns on the usage alert", "Usage alert is on"],
  apply_stay_discount: ["Gives 10% off for 12 months", "10% off for 12 months"],
  give_credit: ["Gives money back", "Money given back"],
  log_call_reason: ["Files what the call was about", ""],
  hand_over: ["Passes the call to a person", ""],
};
export const does = (tool) => (DOES[tool] || [tool, ""])[0];
export const done = (tool) => (DOES[tool] || ["", ""])[1];

const REASONS = {roaming: "a trip abroad", late_fee: "a late fee", extra_data: "extra data", promo_ended: "a discount that ended",
  add_on: "an added service", payment: "paying the bill", other: "something else"};
export const reasonName = (reason) => REASONS[reason] || reason;

// The grader's words: "missing waive_late_fee", "wrong call reason: None (should be add_on)", ...
const CHANGES = {waive_late_fee: "cancel the late fee", payment_plan: "split the bill in installments", payment_link: "send a payment link",
  travel_bundle: "add the travel bundle", usage_alert: "turn on the usage alert", stay_discount: "give the stay discount",
  credit: "give money back", hand_over: "pass the call to a person"};
export const wish = (tool) => CHANGES[Object.keys(CHANGES).find((change) => tool.endsWith(change))] || tool;
export function problem(text) {
  const [, kind, change] = text.match(/^(missing|unexpected) (\w+)$/) || [];
  if (kind) return (kind === "missing" ? "It did not " : "It should not ") + (CHANGES[change] || change) + (kind === "missing" ? "" : ", but it did");
  const [, was, should] = text.match(/^wrong call reason: (\w+) \(should be (\w+)\)$/) || [];
  if (should) return was === "None" ? "It never filed what the call was about" : `It filed the call under ${reasonName(was)}, not ${reasonName(should)}`;
  if (text.startsWith("used the account")) return "It used the account before it knew who was calling";
  if (text.startsWith("handed over")) return "It passed the call to a person without need";
  return text;
}

// The same words inside a longer text.
export const plainly = (text) => text.replace(/\b(missing|unexpected) (\w+)/g, (words) => (problem(words) === words ? words : `“${problem(words)}”`));

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
export const month = (bill) => MONTHS[Number(bill.slice(5)) - 1] || bill;
export const bills = (text) => text.replace(/\bbill (\d{4}-\d\d)\b/g, (_, bill) => `the ${month(bill)} bill`);

// Where a rule comes from. The files say "H-3.1", "calls C02, C07, C13, +3 more" or "trainer, mistake R001".
export function origin(source) {
  const handbook = (text) => text.replace(/H-(\d+\.\d+)/, "handbook $1");
  if (source.includes("confirmed by trainer")) return ["trainer", handbook(source.split(",")[0]).replace("h", "H") + ", confirmed by the trainer"];
  if (source.startsWith("trainer")) return ["trainer", handbook(source).replace("trainer", "The trainer").replace("mistake", "after mistake")];
  if (source.startsWith("mistake")) return ["fixed", source.replace("mistake", "Learned from mistake")];
  if (source.startsWith("calls")) return ["calls", source.replace("calls", "From calls")];
  return ["handbook", handbook(source).replace("h", "H")];
}

export const KINDS = {add_on: "An added service", roaming: "A trip abroad", late_fee_loyal: "Late fee, loyal customer",
  late_fee_new: "Late fee, newer customer", extra_data: "Used too much data", promo_ended: "A discount that ended",
  tight_small: "Can't pay a small bill", tight_big: "Can't pay a big bill", familiar_voice: "“You know me”, no ID",
  angry: "An angry caller", wrong_id: "The wrong ID"};
// "late_fee_new-1" is the second practice call of that kind.
export function testName(id) {
  const [kind, number] = id.split(/-(?=\d+$)/);
  return KINDS[kind] ? `${KINDS[kind]}, call ${Number(number) % 1000 + 1}` : `Mistake ${id}`;
}

// The program writes "79m28s".
// "79m28s" or "26h05m", in words.
export const duration = (text) => text.replace(/^(\d+)([hm])(\d+)[ms]$/, (_, many, unit, few) =>
  [Number(many) && plural(Number(many), unit === "h" ? "hour" : "minute"), plural(Number(few), unit === "h" ? "minute" : "second")].filter(Boolean).join(" and "));

export const initials = (name) => name.split(" ").map((part) => part[0]).join("");
export const years = (count) => (count === 1 ? "1 year" : `${count} years`);
export const plural = (count, one, many = one + "s") => `${count} ${count === 1 ? one : many}`;
export const call = (id) => app.state.calls.find((c) => c.id === id);
