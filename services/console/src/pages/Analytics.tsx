import { useCallback, useEffect, useState } from "react";
import { api, type Traffic } from "../api";
import { BarList, Empty, ErrorLine, Panel, Segmented, ThresholdNote, Tile, type Bar } from "../components/ui";
import { department, humanise, intentName, language, ms, rupees, toolName } from "../format";
import { useLive } from "../live";

type Rows = Record<string, unknown>[];
type Data = Record<string, Record<string, Rows>>;
const PANELS = ["outcomes", "needs", "unresolved", "friction", "escalations", "verification", "actions", "language", "latency", "controls"];

const num = (v: unknown) => (v === null || v === undefined ? 0 : Number(v));
const pct = (a: number, b: number) => (b ? `${Math.round((a / b) * 100)}%` : "n/a");

function ordered(rows: Rows, key: string, order: [string, string][], valueKey: string): Bar[] {
  const by = new Map(rows.map((r) => [String(r[key]), num(r[valueKey])]));
  return order.map(([id, label]) => ({ label, value: by.get(id) ?? 0 }));
}

/** Several codes can mean one language (hi-IN-mixed, hinglish): one bar each. */
function mergeByLabel(bars: Bar[]): Bar[] {
  const by = new Map<string, number>();
  for (const b of bars) by.set(b.label, (by.get(b.label) ?? 0) + b.value);
  return [...by].map(([label, value]) => ({ label, value })).sort((a, b) => b.value - a.value);
}

/** The need that most often ended with a person: where the agent should improve next. */
function needsNote(rows: Rows): string {
  const worst = [...rows].sort((a, b) => num(b.transferred) - num(a.transferred))[0];
  const scope = "Recorded since 25 Dec 2026. One call can have several needs.";
  return worst && num(worst.transferred)
    ? `${scope} Most often passed to a person: ${intentName(String(worst.intent)).toLowerCase()} (${num(worst.transferred)} of ${num(worst.calls)}).`
    : scope;
}

export function Analytics() {
  const [traffic, setTraffic] = useState<Traffic>("real");
  const [days, setDays] = useState(7);
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const results = await Promise.all(PANELS.map((p) => api.panel(p, traffic, days)));
      setData(Object.fromEntries(PANELS.map((p, i) => [p, results[i] as Record<string, Rows>])));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [traffic, days]);

  useEffect(() => {
    load();
  }, [load]);

  useLive((item) => {
    if (item.kind === "event" && item.type === "call.ended") load();
  });

  const o = data?.outcomes;
  const totals = (o?.totals?.[0] ?? {}) as Record<string, unknown>;
  const calls = num(totals.calls);
  const first = (data?.latency?.first_response?.[0] ?? {}) as Record<string, unknown>;
  const cost = (data?.needs?.cost?.[0] ?? {}) as Record<string, unknown>;
  const why = (data?.unresolved?.why?.[0] ?? {}) as Record<string, unknown>;
  const signals = (data?.friction?.by_signal?.[0] ?? {}) as Record<string, unknown>;
  const perTurn = (data?.latency?.per_turn?.[0] ?? {}) as Record<string, unknown>;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Analytics</h1>
          <p className="lede">What callers wanted, where the agent fell short, and how fast it was. Every number comes from the audit trail.</p>
        </div>
        <div className="filters">
          <Segmented
            label="Traffic"
            value={traffic}
            onChange={setTraffic}
            options={[
              { value: "real", label: "Real calls" },
              { value: "eval", label: "Eval runs" },
              { value: "all", label: "All" },
            ]}
          />
          <Segmented
            label="Period"
            value={String(days)}
            onChange={(v) => setDays(Number(v))}
            options={[
              { value: "1", label: "24 h" },
              { value: "7", label: "7 days" },
              { value: "30", label: "30 days" },
            ]}
          />
        </div>
      </div>
      <ErrorLine error={error} />

      {!data ? (
        <section className="panel">
          <Empty title="Loading" />
        </section>
      ) : (
        <>
          <div className="tiles">
            <Tile value={calls} label="Calls" note={traffic === "eval" ? "Eval runs only" : traffic === "real" ? "Real calls only" : "Real and eval"} />
            <Tile value={pct(num(totals.resolved), calls)} label="Resolved by the agent" note="Answered or completed" />
            <Tile value={pct(num(totals.contained), calls)} label="Kept with the agent" note="Not transferred" />
            <Tile value={ms(first.p50_ms as number | null)} label="First reply, median" note={`95th percentile ${ms(first.p95_ms as number | null)}`} />
            <Tile value={ms(perTurn.p50_ms as number | null)} label="Every reply, median" note={`${num(perTurn.turns)} replies measured`} />
            <Tile value={rupees(cost.per_minute as number | null)} label="Cost a minute, estimated" note={`${num(cost.calls)} calls, list prices`} />
          </div>

          <div className="analytics-grid">
            <Panel title="How calls ended">
              <BarList
                bars={(o?.dispositions ?? []).map((r) => ({ label: humanise(String(r.disposition)), value: num(r.calls) }))}
              />
            </Panel>

            <Panel title="What callers wanted">
              <BarList
                bars={(data.needs.by_intent ?? []).map((r) => ({ label: intentName(String(r.intent)), value: num(r.calls) }))}
                empty="No needs recorded yet"
              />
              <p className="chart-note">{needsNote(data.needs.by_intent ?? [])}</p>
            </Panel>

            <Panel title="Unresolved needs">
              <BarList
                bars={[
                  { label: "Not in the bank's papers", value: num(why.no_content) },
                  { label: "Something it cannot do", value: num(why.no_capability) },
                  { label: "Should have worked", value: num(why.failed) },
                ]}
              />
              {(data.unresolved?.no_answer ?? []).length > 0 && (
                <>
                  <h3 className="panel-sub">Asked for, with no answer in the papers</h3>
                  <ul className="needs">
                    {data.unresolved.no_answer.map((r) => (
                      <li key={String(r.asked)}>
                        <span>{String(r.asked).replace(/_/g, " ")}</span>
                        <span className="num">{num(r.calls)}</span>
                      </li>
                    ))}
                  </ul>
                </>
              )}
              <p className="chart-note">Calls. This is the list of what to add next.</p>
            </Panel>

            <Panel title="Friction">
              <h3 className="panel-sub first">Points, by what went wrong</h3>
              <BarList
                bars={[
                  { label: "Replies slower than 2.5 s", value: num(signals.slow_replies) },
                  { label: "Failed verification", value: num(signals.verification) },
                  { label: "Caller gave up", value: num(signals.abandoned) },
                  { label: "Had to be passed on", value: num(signals.forced_transfer) },
                  { label: "Asked to repeat again", value: num(signals.asked_again) },
                ]}
              />
              {(data.friction?.by_need ?? []).length > 0 && (
                <>
                  <h3 className="panel-sub">Points in an average call, by need</h3>
                  <BarList
                    bars={data.friction.by_need.map((r) => ({
                      label: intentName(String(r.intent)),
                      value: num(r.points),
                      display: num(r.points).toFixed(1),
                      title: `${intentName(String(r.intent))}: ${num(r.points).toFixed(1)} points, ${num(r.calls)} calls`,
                    }))}
                  />
                </>
              )}
              <p className="chart-note">
                Points: slow reply 1, failed check 2, passed on 3, gave up 4. A caller who has to say the same thing twice is
                not counted yet.
              </p>
            </Panel>

            <Panel title="Verification">
              <BarList
                bars={ordered(data.verification.funnel ?? [], "type", [
                  ["auth.challenged", "Asked to verify"],
                  ["auth.passed", "Passed"],
                  ["auth.failed", "Failed at least once"],
                  ["auth.locked", "Locked out"],
                ], "calls")}
              />
              <p className="chart-note">Calls, not attempts. One call can fail and then pass.</p>
            </Panel>

            <Panel title="Card actions">
              <BarList
                bars={ordered(data.actions.funnel ?? [], "type", [
                  ["action.prepared", "Read back to the caller"],
                  ["confirmation.received", "Caller answered"],
                  ["action.executed", "Done"],
                  ["action.failed", "Failed, nothing changed"],
                ], "events")}
              />
            </Panel>

            <Panel title="Caller ratings">
              <BarList
                bars={(data.outcomes.ratings ?? []).map((r) => ({ label: `${num(r.rating)} out of 5`, value: num(r.calls) }))}
                empty="No ratings yet"
              />
              <p className="chart-note">Keyed by the caller after the goodbye. 5 is the best.</p>
            </Panel>

            <Panel title="Transfers">
              {(data.escalations.by_department ?? []).length === 0 ? (
                <Empty title="No transfers in this period" />
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Desk</th>
                        <th>Reason</th>
                        <th>Status</th>
                        <th className="num">Calls</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.escalations.by_department.map((r, i) => (
                        <tr key={i}>
                          <td>{department(String(r.department))}</td>
                          <td>{humanise(String(r.reason))}</td>
                          <td>{humanise(String(r.status))}</td>
                          <td className="num">{num(r.calls)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Panel>

            <Panel title="Languages">
              <BarList
                bars={mergeByLabel((data.language.by_turn ?? []).map((r) => ({ label: language(String(r.language)), value: num(r.turns) })))}
                empty="No caller lines recorded"
              />
              <p className="chart-note">What callers said, by the language it was heard in.</p>
            </Panel>

            <Panel title="Refusals and checks">
              <BarList
                bars={(data.controls.guard ?? []).map((r) => ({
                  label:
                    r.type === "guard.blocked"
                      ? "Sentences stopped"
                      : r.type === "secret.redacted"
                        ? "Secrets removed"
                        : "Errors",
                  value: num(r.events),
                }))}
                empty="No checks fired"
              />
              {(data.controls.refusals ?? []).length > 0 && (
                <div className="table-wrap" style={{ marginTop: 16 }}>
                  <table>
                    <thead>
                      <tr>
                        <th>Refused tool</th>
                        <th>Reason</th>
                        <th className="num">Times</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.controls.refusals.slice(0, 8).map((r, i) => (
                        <tr key={i}>
                          <td>{toolName(String(r.tool))}</td>
                          <td>{humanise(String(r.reason))}</td>
                          <td className="num">{num(r.events)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Panel>

            <Panel title="Speed">
              <BarList
                bars={[
                  { label: "First reply, median", value: num(first.p50_ms), display: ms(first.p50_ms as number) },
                  { label: "First reply, 95th pct", value: num(first.p95_ms), display: ms(first.p95_ms as number) },
                  { label: "Every reply, median", value: num(perTurn.p50_ms), display: ms(perTurn.p50_ms as number) },
                  { label: "Every reply, 95th pct", value: num(perTurn.p95_ms), display: ms(perTurn.p95_ms as number) },
                ].filter((b) => b.value > 0)}
                threshold={2500}
                empty="No replies measured (text evals do not measure speech)"
              />
              <ThresholdNote>2.5 s friction threshold</ThresholdNote>
            </Panel>
          </div>
        </>
      )}
    </>
  );
}
