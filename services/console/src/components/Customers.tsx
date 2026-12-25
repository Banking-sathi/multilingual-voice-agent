import type { DemoCustomer } from "../api";
import { Select } from "./Select";

/** The test customers, each with what they hold, so a visitor can pick one that fits their
 * question. `stranger` adds a caller the bank does not know. */
export function CustomerSelect(props: {
  customers: DemoCustomer[];
  value: string;
  onChange: (id: string) => void;
  label: string;
  stranger?: boolean;
}) {
  const options = props.customers.map((c) => ({ value: c.id, label: c.name, detail: c.holds }));
  if (props.stranger && options.length)
    options.push({ value: "none", label: "Someone the bank does not know", detail: "Product answers only, no account details" });
  return (
    <Select
      label={props.label}
      value={props.value}
      options={options}
      onChange={props.onChange}
      disabled={!options.length}
      placeholder="Loading customers…"
    />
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
