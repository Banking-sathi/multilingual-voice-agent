import { ArrowLeft, Search } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, type Customer, type CustomerDetail } from "../api";
import { Empty, ErrorLine, Panel, Segmented } from "../components/ui";
import { day, humanise, inr, language } from "../format";

const PRODUCT: Record<string, string> = { savings: "Savings", fixed_deposit: "Fixed deposit", loan: "Loan", credit_card: "Credit card" };
const CARD: Record<string, string> = { active: "Active", temp_blocked: "Blocked for now", perm_blocked: "Blocked for good" };

const EVERY = 4000; // ms: a card changed on a call shows here without a page refresh

/** Data from the server now, again every few seconds while the page is in view, and again at once
 *  when `key` changes. An answer that arrives after a newer one is dropped. */
function useFresh<T>(load: () => Promise<T>, key: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const latest = useRef(load);
  latest.current = load;
  const asked = useRef(0);
  const shown = useRef(0);

  useEffect(() => {
    let open = true;
    const pull = () => {
      if (document.hidden) return;
      const n = ++asked.current;
      latest
        .current()
        .then((d) => {
          if (!open || n < shown.current) return;
          shown.current = n;
          setData(d);
          setError(null);
        })
        .catch((e) => open && setError((e as Error).message));
    };
    const first = window.setTimeout(pull, shown.current ? 250 : 0); // typing: once it pauses
    const again = window.setInterval(pull, EVERY);
    document.addEventListener("visibilitychange", pull);
    return () => {
      open = false;
      window.clearTimeout(first);
      window.clearInterval(again);
      document.removeEventListener("visibilitychange", pull);
    };
  }, [key]);
  return { data, error };
}

/** The bank's simulated customers, read only. */
export function Customers({ openId }: { openId: string | null }) {
  return openId ? <OneCustomer key={openId} id={openId} /> : <AllCustomers />;
}

function AllCustomers() {
  const [show, setShow] = useState<"test" | "all">("test");
  const [find, setFind] = useState("");

  const { data: all, error } = useFresh<Customer[]>(api.customers, find);

  const rows = useMemo(() => {
    const words = find.toLowerCase().trim();
    return (all ?? []).filter(
      (c) => (words || show === "all" || c.test) && `${c.name} ${c.id} ${c.phone_last4}`.toLowerCase().includes(words),
    );
  }, [all, show, find]);

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Customer data</h1>
          <p className="lede">What the simulated bank holds for each customer right now, to check the agent's answers against. View only.</p>
        </div>
      </div>
      <div className="filters">
        <Segmented
          label="Show"
          value={show}
          onChange={setShow}
          options={[
            { value: "test", label: "Test customers" },
            { value: "all", label: all ? `All ${all.length}` : "All" },
          ]}
        />
        <label className="field search">
          Find a customer
          <span className="search-box">
            <Search size={16} aria-hidden />
            <input className="input" type="search" placeholder="Name, customer ID or last 4 of phone" value={find} onChange={(e) => setFind(e.target.value)} />
          </span>
        </label>
      </div>
      <ErrorLine error={error} />
      <section className="panel">
        {!all ? (
          !error && <Empty title="Loading customers" />
        ) : rows.length === 0 ? (
          <Empty title="No customer matches">Try part of a name, or a customer ID such as CIF100012.</Empty>
        ) : (
          <div className="table-wrap">
            <table className="data-grid">
              <thead>
                <tr>
                  <th>Customer</th>
                  <th>Savings accounts</th>
                  <th>Fixed deposit</th>
                  <th>Loan</th>
                  <th>Credit card</th>
                  <th>Debit card</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((c) => (
                  <tr
                    key={c.id}
                    className="clickable"
                    onClick={() => (location.hash = `#/customers/${c.id}`)}
                  >
                    <td>
                      <a className="cell-main" href={`#/customers/${c.id}`} onClick={(e) => e.stopPropagation()}>
                        {c.name}
                      </a>
                      <span className="cell-sub mono">{c.id}</span>
                      <span className="cell-sub">Phone ending {c.phone_last4}</span>
                    </td>
                    <Cell items={c.accounts.map((a) => [inr(a.balance), `${a.type}, ending ${a.last4}`])} />
                    <Cell items={c.deposits.map((d) => [inr(d.principal), `${d.rate}%, matures ${day(d.matures)}`])} />
                    <Cell items={c.loans.map((l) => [inr(l.outstanding), `${l.type}, EMI ${inr(l.emi)}, due ${day(l.due)}`])} />
                    <Cell items={c.credit_cards.map((k) => [`${inr(k.outstanding)} due`, `${k.type || "Credit card"}, ending ${k.last4}, by ${day(k.due)}`, k.status])} />
                    <Cell items={c.debit_cards.map((k) => [`Ending ${k.last4}`, `${k.type}. ${channels(k)}`, k.status])} />
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <p className="muted small-print">
        All data is synthetic. Phone, account and card numbers show only their last four digits. Card status changes here when a caller blocks a card.
      </p>
    </>
  );
}

/** Each thing held: the figure, then what it is. */
function Cell({ items }: { items: [string, string, string?][] }) {
  return (
    <td>
      {items.length === 0 && <span className="cell-none">None</span>}
      {items.map(([main, sub, status], i) => (
        <span key={i} className="cell-item">
          <span className="cell-main">
            {main}
            {status && status !== "active" && <CardStatus status={status} />}
          </span>
          <span className="cell-sub">{sub}</span>
        </span>
      ))}
    </td>
  );
}

const CardStatus = ({ status }: { status: string }) => <span className={status === "active" ? "tag allow" : "tag deny"}>{CARD[status] ?? humanise(status)}</span>;

function channels(k: { ecom_on: boolean; pos_on: boolean; atm_on: boolean }) {
  const on = [k.ecom_on && "online", k.pos_on && "shops", k.atm_on && "ATM"].filter(Boolean);
  return on.length ? `On for ${on.join(", ")}` : "Online, shops and ATM are off";
}

function OneCustomer({ id }: { id: string }) {
  const { data: c, error } = useFresh<CustomerDetail>(() => api.customer(id), id);

  return (
    <>
      <a className="btn small back" href="#/customers">
        <ArrowLeft size={14} aria-hidden /> All customers
      </a>
      <ErrorLine error={error} />
      {c && (
        <>
          <div className="page-head">
            <div>
              <h1>{c.name}</h1>
              <p className="lede">
                <span className="mono">{c.id}</span>, phone ending {c.phone_last4}
                {c.language && `, prefers ${language(c.language)}`}
                {c.test && ". You can call as this customer."}
              </p>
            </div>
          </div>
          <div className="customer-grid">
            <Holding title="Savings accounts" rows={c.accounts.map((a) => ({ name: `${a.type}, ending ${a.last4}`, facts: [["Balance", inr(a.balance)]] }))} />
            <Holding
              title="Fixed deposits"
              rows={c.deposits.map((d) => ({
                name: `${d.rate}% a year`,
                facts: [["Amount", inr(d.principal)], ["Started", d.starts ? day(d.starts) : "Not in the data"], ["Matures", day(d.matures)]],
              }))}
            />
            <Holding
              title="Loans"
              rows={c.loans.map((l) => ({
                name: l.type,
                facts: [["Outstanding", inr(l.outstanding)], ["EMI", inr(l.emi)], ["EMIs paid", String(l.emis_paid)], ["EMIs left", String(l.emis_left)], ["Next due", day(l.due)]],
              }))}
            />
            <Holding
              title="Credit card"
              rows={c.credit_cards.map((k) => ({
                name: `${k.type || "Credit card"}, ending ${k.last4}`,
                facts: [["Outstanding", inr(k.outstanding)], ["Limit", inr(k.credit_limit)], ["Due by", day(k.due)], ["Status", <CardStatus key="s" status={k.status} />]],
              }))}
            />
            <Holding
              title="Debit card"
              rows={c.debit_cards.map((k) => ({
                name: `${k.type}, ending ${k.last4}`,
                facts: [["Status", <CardStatus key="s" status={k.status} />], ["Online", onOff(k.ecom_on)], ["Shops", onOff(k.pos_on)], ["ATM", onOff(k.atm_on)]],
              }))}
            />
          </div>
          <Panel title={`Transactions (${c.transactions.length})`} flush>
            {c.transactions.length === 0 ? (
              <Empty title="No transactions" />
            ) : (
              <div className="table-wrap">
                <table className="data-grid">
                  <thead>
                    <tr>
                      <th>Date</th>
                      <th>Description</th>
                      <th>Product</th>
                      <th className="num">Money in</th>
                      <th className="num">Money out</th>
                    </tr>
                  </thead>
                  <tbody>
                    {c.transactions.map((t, i) => (
                      <tr key={i}>
                        <td className="nowrap">{day(t.date)}</td>
                        <td>{t.description}</td>
                        <td>
                          {PRODUCT[t.product] ?? humanise(t.product)}, ending {t.last4}
                        </td>
                        <td className="num">{t.cr_dr === "CR" ? inr(t.amount) : ""}</td>
                        <td className="num">{t.cr_dr === "DR" ? inr(t.amount) : ""}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        </>
      )}
    </>
  );
}

const onOff = (on: boolean) => (on ? "On" : "Off");

function Holding({ title, rows }: { title: string; rows: { name: string; facts: [string, ReactNode][] }[] }) {
  return (
    <Panel title={title}>
      {rows.length === 0 && <p className="muted">None</p>}
      {rows.map((r, i) => (
        <div key={i} className="holding">
          <strong>{r.name}</strong>
          <dl>
            {r.facts.map(([k, v]) => (
              <div key={k}>
                <dt>{k}</dt>
                <dd>{v}</dd>
              </div>
            ))}
          </dl>
        </div>
      ))}
    </Panel>
  );
}
