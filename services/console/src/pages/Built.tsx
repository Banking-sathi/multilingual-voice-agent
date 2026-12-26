import { ArrowDown, ArrowRight, Database, MessageCircle, PhoneCall, ShieldCheck } from "lucide-react";
import { ms } from "../format";
import { COST, MEASURED, ONE_REPLY } from "../site/content";
import { SiteBar, SiteFoot } from "../site/SiteBar";

const LANES = [
  {
    icon: MessageCircle,
    title: "The voice agent talks",
    text: "It listens, understands and words the answer. It holds no keys, so it has none to give away.",
    parts: ["Speech to text", "Language model", "A check on every sentence", "Text to speech"],
    then: "asks for one of 17 tools",
  },
  {
    icon: ShieldCheck,
    title: "The control layer decides",
    text: "Ordinary code. It knows who is calling, and checks each request against one policy file.",
    parts: ["Who is calling?", "Is this allowed?", "Did the caller say yes?", "Write the audit record first"],
    then: "only if allowed",
  },
  {
    icon: Database,
    title: "The bank answers",
    text: "Dummy accounts and AU Bank's own rate sheet. The bank writes the read-back and the outcome.",
    parts: ["Accounts, cards and loans", "Rate sheet of 23 April 2026", "AU Bank's three product documents", "Audit trail, append-only"],
    then: null,
  },
];

// services/bank/src/aus_bank/control/policy.yaml
const LEVELS = [
  { level: "L0", name: "Anonymous", how: "Any caller", opens: "Rates, charges, product questions, a person" },
  { level: "L1", name: "Recognised", how: "Calls from a registered number", opens: "The same. A number alone proves nothing" },
  { level: "L2", name: "Verified", how: "Date of birth or the debit card's last 4 digits, on the keypad", opens: "Account details, and anything that makes a card safer, such as a block" },
  { level: "L3", name: "Step-up", how: "A one-time code, on the keypad", opens: "Anything that opens a card up again, such as an unblock" },
];

const STACK = [
  ["Speech to text", "Sarvam Saaras v4", "Made for Indian languages and mixed Hindi and English"],
  ["Language model", "OpenAI GPT-5.6 Luna", "Understands the caller, chooses a tool, words the answer"],
  ["Text to speech", "Sarvam Bulbul v4 Flash", "One voice in every language"],
  ["Voice pipeline", "Pipecat", "Turn-taking, interruptions and the keypad"],
  ["Phone line", "Plivo", "An Indian number, 8 kHz phone audio"],
  ["Bank and control layer", "FastAPI and PostgreSQL on Supabase", "Policy, tools, audit trail"],
  ["This site and the console", "React", "Live calls, agent desk, analytics"],
  ["Hosting", "AWS EC2, Mumbai", "Tests run before every release"],
];

const LIMITS = [
  "It cannot move money, open or close a deposit, or raise a dispute. It offers the right team instead.",
  "Seven languages are a preview. A native speaker has not checked them yet.",
  "Few real people have called it. Accents, ages and noisy places are not measured.",
  "Our own target for a reply, a median of 1.5 seconds, is not met yet.",
  "One speech service does both listening and speaking. If it is down, calls fail.",
];

export function Built() {
  const longest = Math.max(...ONE_REPLY.parts.map((p) => p.value));
  const { names } = MEASURED;
  return (
    <div className="site">
      <SiteBar here="built" />
      <main>
        <section className="page-hero">
          <div className="band">
            <h1 className="display">The AI talks. The bank decides.</h1>
            <p className="hero-lede">
              A language model can be talked into things, so this one is given nothing worth talking it out of. Three parts,
              each with one job.
            </p>
          </div>
        </section>

        <section className="band lanes-band" aria-label="The three parts">
          <ol className="lanes">
            {LANES.map((l) => (
              <li key={l.title}>
                <l.icon size={24} aria-hidden />
                <h2>{l.title}</h2>
                <p>{l.text}</p>
                <ul>
                  {l.parts.map((p) => (
                    <li key={p}>{p}</li>
                  ))}
                </ul>
                {l.then && (
                  <span className="lane-then">
                    <ArrowRight size={16} className="across" aria-hidden />
                    <ArrowDown size={16} className="down" aria-hidden />
                    {l.then}
                  </span>
                )}
              </li>
            ))}
          </ol>
        </section>

        <section className="band-fill wash" aria-labelledby="levels">
          <div className="band">
            <div className="band-head">
              <h2 id="levels" className="display-2">
                What each caller can reach
              </h2>
              <p>The more a request could hurt the customer, the more proof the bank asks for.</p>
            </div>
            <div className="table-wrap sheet">
              <table>
                <thead>
                  <tr>
                    <th>Level</th>
                    <th>How the caller gets there</th>
                    <th>What it opens</th>
                  </tr>
                </thead>
                <tbody>
                  {LEVELS.map((l) => (
                    <tr key={l.level}>
                      <td>
                        <b className="num">{l.level}</b> {l.name}
                      </td>
                      <td>{l.how}</td>
                      <td>{l.opens}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>

        <section className="band split-band even" aria-label="Answers and names">
          <div className="band-head">
            <h2 className="display-2">Figures come from the sheet, not from memory</h2>
            <p>
              Every rate and charge is a row in a table made from AU Bank's rate sheet: 239 rows, read against the papers in
              both directions. Code finds the row. The AI only says it.
            </p>
            <p>
              Before a sentence is spoken, its figures are checked against what the bank just returned. If one has no source,
              the caller never hears it. If the papers do not say, the agent says so and offers a colleague.
            </p>
          </div>
          <div className="band-head">
            <h2 className="display-2">Hearing names that are not words</h2>
            <p>
              Speech recognition writes “NOMO card” as “no more card” and “COVID Shield” as “Covishield”. We give it a short
              list of the hardest names, and put known mistakes right before the AI reads them.
            </p>
            <p>
              On the same {names.of} recorded questions, {names.before} names came through before and {names.after} do now. The
              corrections were written from these recordings and the voice is clear and synthetic, so real calls will do worse.
            </p>
          </div>
        </section>

        <section className="band-fill canvas" aria-labelledby="speed">
          <div className="band split-band wide-right">
            <div className="band-head">
              <h2 id="speed" className="display-2">
                Where the time goes in one reply
              </h2>
              <p>
                A real reply on the phone line, 27 December 2026: {ms(ONE_REPLY.total)} from the caller's last word to the
                agent's first sound. A look-up in the bank adds about 0.02 seconds.
              </p>
            </div>
            <div className="sheet pad">
              <div className="bars" role="list">
                {ONE_REPLY.parts.map((p) => (
                  <div className="bar-row" role="listitem" key={p.label}>
                    <span className="bar-label">{p.label}</span>
                    <span className="bar-track">
                      <span className="bar-fill" style={{ width: `${(p.value / longest) * 100}%` }} />
                    </span>
                    <span className="bar-value">{(p.value / 1000).toFixed(2)} s</span>
                  </div>
                ))}
              </div>
              <p className="chart-note">The parts add up to 1.67 s. The rest is the connection between them.</p>
            </div>
          </div>
        </section>

        <section className="band split-band wide-right" aria-labelledby="cost">
          <div className="band-head">
            <h2 id="cost" className="display-2">
              A 3-minute call costs about ₹{Math.round(COST.perMinute * 3)}
            </h2>
            <p>
              That is the services behind it at their standard prices: ₹{COST.perMinute.toFixed(2)} a minute, the average of{" "}
              {COST.calls} real phone calls of a minute or longer, on 25 to 27 December 2026. Almost half of it is the agent's own voice, so short
              answers cost less as well as sounding better.
            </p>
            <p>A call from the browser has no phone line to pay for.</p>
          </div>
          <div>
            <div className="table-wrap sheet">
              <table>
                <thead>
                  <tr>
                    <th>Part</th>
                    <th>Service and its list price</th>
                    <th className="num">Per minute</th>
                    <th className="num">3-minute call</th>
                  </tr>
                </thead>
                <tbody>
                  {COST.parts.map((p) => (
                    <tr key={p.label}>
                      <td>
                        <b>{p.label}</b>
                      </td>
                      <td>
                        {p.who}
                        <small className="cell-note">{p.price}</small>
                      </td>
                      <td className="num nowrap" data-label="Per minute">
                        ₹{p.value.toFixed(2)}
                      </td>
                      <td className="num nowrap" data-label="3-minute call">
                        ₹{(p.value * 3).toFixed(2)}
                      </td>
                    </tr>
                  ))}
                  <tr className="total">
                    <td>
                      <b>Total</b>
                    </td>
                    <td />
                    <td className="num nowrap" data-label="Per minute">
                      <b>₹{COST.perMinute.toFixed(2)}</b>
                    </td>
                    <td className="num nowrap" data-label="3-minute call">
                      <b>₹{(COST.perMinute * 3).toFixed(2)}</b>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p className="chart-note">
              An estimate from measured use at list prices of December 2026, with a dollar taken as ₹88. It is not a bill, and{" "}
              {COST.minutes} minutes is a small sample. The phone company bills in 30-second steps, and the
              greeting is always spoken, so a call under a minute costs more a minute and is left out here. This demo runs the language model on OpenAI's
              Fast tier for quicker replies, which adds ₹{COST.fastTierExtra.toFixed(2)} a minute. Not included: tax, the server, the database, ₹200 a month for the phone number, and the time
              of a colleague who takes over a call.
            </p>
          </div>
        </section>

        <section className="band-fill canvas" aria-label="Tools and limits">
        <div className="band split-band even">
          <div>
            <h2 className="display-2">Built with</h2>
            <dl className="stack-list">
              {STACK.map(([what, name, why]) => (
                <div key={what}>
                  <dt>{what}</dt>
                  <dd>
                    <strong>{name}</strong>
                    <span>{why}</span>
                  </dd>
                </div>
              ))}
            </dl>
          </div>
          <div>
            <h2 className="display-2">What it cannot do yet</h2>
            <ul className="plain-list">
              {LIMITS.map((l) => (
                <li key={l}>{l}</li>
              ))}
            </ul>
            <a className="btn primary big" href="#/try">
              <PhoneCall size={18} aria-hidden />
              Try a call
            </a>
          </div>
        </div>
        </section>
      </main>
      <SiteFoot />
    </div>
  );
}
