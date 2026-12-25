import type { DemoCustomer } from "../api";

/** The test customers in one dropdown, each with what they hold, so a visitor can pick one that
 * fits their question. `stranger` adds a caller the bank does not know. */
export function CustomerSelect(props: {
  customers: DemoCustomer[];
  value: string;
  onChange: (id: string) => void;
  label: string;
  stranger?: boolean;
}) {
  const picked = props.customers.find((c) => c.id === props.value);
  return (
    <label className="field">
      {props.label}
      <select className="select" value={props.value} disabled={!props.customers.length} onChange={(e) => props.onChange(e.target.value)}>
        {!props.customers.length && <option value={props.value}>Loading customers…</option>}
        {props.customers.map((c) => (
          <option key={c.id} value={c.id}>
            {c.name} ({c.holds})
          </option>
        ))}
        {props.stranger && props.customers.length > 0 && <option value="none">Someone the bank does not know (new customer)</option>}
      </select>
      <span className="field-note">
        {picked ? `Holds ${picked.holds}.` : props.value === "none" ? "Gets product answers only, no account details." : "\u00a0"}
      </span>
    </label>
  );
}

const dobText = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" });

/** What to type on the keypad to verify as this customer. */
export function VerifyDetails({ person }: { person: DemoCustomer }) {
  return (
    <dl className="verify-list">
      <div>
        <dt>Date of birth</dt>
        <dd>
          <span>{dobText(person.dob)}</span>
          <kbd className="num">{person.dob_keypad}#</kbd>
        </dd>
      </div>
      {person.debit_last4 && (
        <div>
          <dt>Debit card ending</dt>
          <dd>
            <kbd className="num">{person.debit_last4}#</kbd>
          </dd>
        </div>
      )}
    </dl>
  );
}
