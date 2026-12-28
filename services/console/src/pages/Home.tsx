import { ArrowRight, KeyRound, PhoneCall } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, tryApi, type DemoCustomer } from "../api";
import { CustomerSelect } from "../components/Customers";
import { VoiceWave } from "../components/VoiceWave";
import { ASKS, CASES, COST, LANGUAGES, MEASURED } from "../site/content";
import { SiteBar, SiteFoot } from "../site/SiteBar";

type Role = "customer" | "team";

const STEPS = [
  {
    title: "Recognised by number",
    text: "The caller's number is matched to a customer. The AI learns only that someone was recognised, never who.",
  },
  {
    title: "Verified on the keypad",
    text: "Date of birth or the card's last four digits, typed on the keypad. The digits go to the bank, never to speech recognition, the AI or the logs.",
  },
  {
    title: "Answered from the bank's data",
    text: "Balances, deposits, loans, cards and rates come from the bank. The AI does no arithmetic, and a figure the bank did not give is stopped before it is spoken.",
  },
  {
    title: "Read back, then a yes",
    text: "Before a card is blocked, the bank reads the action back in full and waits for the caller's own yes, spoken or on the keypad.",
  },
  {
    title: "Done, or handed to a person",
    text: "The bank writes the outcome, with a reference number. The bank's team can take over with the call's summary in front of them.",
  },
];

const CANNOT = [
  "See a session token, customer ID or full account number",
  "Decide that the caller said yes",
  "Say an action worked before the bank confirms it",
  "Work out a figure about money",
  "Hear keypad digits or one-time codes",
  "Ask for a PIN, password, CVV or OTP",
];

export function Home() {
  const [role, setRole] = useState<Role>("customer");
  return (
    <div className="site">
      <SiteBar here="home" />

      <main>
        <section className="hero">
          <div className="hero-in">
            <div className="hero-copy">
              <h1 className="display">Banking by voice, in the language you speak</h1>
              <p className="hero-lede">
                AU Saathi answers a bank's phone line in Hindi, English or a mix of both, and in seven more Indian
                languages. It gives rates and balances, blocks a lost card and hands over to a person. The bank's own
                code decides what it may say and do, not the AI.
              </p>
              <HeroWave />
            </div>

            <div className="entry" aria-label="Open AU Saathi">
              <div className="entry-switch" role="tablist" aria-label="Open as">
                <button role="tab" aria-selected={role === "customer"} onClick={() => setRole("customer")}>
                  Customer
                </button>
                <button role="tab" aria-selected={role === "team"} onClick={() => setRole("team")}>
                  Bank team
                </button>
              </div>
              {role === "customer" ? <CustomerEntry /> : <TeamEntry />}
            </div>
          </div>
        </section>

        <section className="asks" aria-labelledby="asks">
          <h2 id="asks">What would you like to ask?</h2>
          <ul>
            {ASKS.map((a, i) => (
              <li key={a.title}>
                <a href={`#/try?ask=${i}`}>
                  <a.icon size={22} aria-hidden />
                  <strong>{a.title}</strong>
                  <span>“{a.say}”</span>
                </a>
              </li>
            ))}
          </ul>
        </section>

        <Languages />

        <section className="band" aria-labelledby="how">
          <div className="band-head">
            <h2 id="how" className="display-2">
              What happens on a call
            </h2>
            <p>The same steps on the phone line and in the browser.</p>
          </div>
          <ol className="steps">
            {STEPS.map((s, i) => (
              <li key={s.title}>
                <span className="step-no num">{i + 1}</span>
                <h3>{s.title}</h3>
                <p>{s.text}</p>
              </li>
            ))}
          </ol>
        </section>

        <section className="band-fill night" aria-labelledby="cannot">
          <div className="band split-band">
            <div className="band-head">
              <h2 id="cannot" className="display-2">
                What the AI cannot do
              </h2>
              <p>
                Each limit is held in the bank's code, outside the AI. A clever caller cannot talk it out of them, and you
                are welcome to try.
              </p>
              <a className="btn sun big" href="#/built">
                How it's built
                <ArrowRight size={18} aria-hidden />
              </a>
            </div>
            <ul className="rules">
              {CANNOT.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          </div>
        </section>

        <section className="band split-band wide-right" aria-labelledby="see">
          <div className="band-head">
            <h2 id="see" className="display-2">
              See every decision as it is made
            </h2>
            <p>
              Beside the conversation you see how far the caller is verified, each check the bank makes before the agent
              may speak or act, and how long each reply took.
            </p>
            <a className="btn primary big" href="#/try">
              <PhoneCall size={18} aria-hidden />
              Try a call
            </a>
          </div>
          <figure className="shot">
            <img
              src={`${import.meta.env.BASE_URL}call-view.webp`}
              alt="A call as the bank records it. On the left the agent reads a card change back, the caller says yes, and the bank gives a reference number. On the right, the one-time code, the read-back and the yes, each checked."
              loading="lazy"
              width={1212}
              height={884}
            />
            <figcaption>A real browser call with a test customer, as the bank recorded it.</figcaption>
          </figure>
        </section>

        <Proof />
      </main>

      <SiteFoot />
    </div>
  );
}

/** Real sentences: what the bank reads back, a yes it accepts, and the outcome, in each language. */
function Languages() {
  const [code, setCode] = useState("ta");
  const l = LANGUAGES.find((x) => x.code === code) ?? LANGUAGES[0];
  const htmlLang = l.code === "hl" ? "hi" : l.code;
  const group = (preview: boolean) =>
    LANGUAGES.filter((x) => x.preview === preview).map((x) => (
      <button key={x.code} type="button" aria-pressed={x.code === code} onClick={() => setCode(x.code)}>
        <span lang={x.code === "hl" ? "hi" : x.code}>{x.native}</span>
        {x.native !== x.name && <small>{x.name}</small>}
      </button>
    ));
  return (
    <section className="band-fill wash" aria-labelledby="langs">
      <div className="band split-band wide-right langs">
        <div className="band-head">
          <h2 id="langs" className="display-2">
            No language menu. Just speak.
          </h2>
          <p>The agent follows the caller, sentence by sentence. Pick a language to see how a card block sounds in it.</p>
          <div className="lang-group">
            <h3>Main languages</h3>
            <div className="lang-buttons">{group(false)}</div>
          </div>
          <div className="lang-group">
            <h3>Preview languages</h3>
            <div className="lang-buttons">{group(true)}</div>
          </div>
        </div>
        <div className="lang-call" aria-live="polite">
          <p className="said-by">AU Saathi reads it back</p>
          <p className="bubble" lang={htmlLang}>
            {l.readback}
          </p>
          <p className="said-by right">Caller</p>
          <p className="bubble caller" lang={htmlLang}>
            {l.yes}
          </p>
          <p className="said-by">AU Saathi, after the bank has done it</p>
          <p className="bubble" lang={htmlLang}>
            {l.outcome}
          </p>
          <p className="lang-note">
            {l.preview
              ? `These are the bank's own fixed sentences. ${l.name} is a preview: we wrote and tested it, and a native speaker has not checked it yet.`
              : `These are the bank's own fixed sentences. ${l.name} is one of the three main languages, with the most test calls.`}
          </p>
        </div>
      </div>
    </section>
  );
}

function Proof() {
  const tested = CASES.filter((c) => c.tested);
  const passed = tested.filter((c) => c.tested!.passed).length;
  const { names, papers } = MEASURED;
  return (
    <section className="band-fill canvas" aria-labelledby="proof">
      <div className="band">
        <div className="band-head">
          <h2 id="proof" className="display-2">
            Tested before you call
          </h2>
          <p>When a call goes wrong, we turn it into a test case before we fix it.</p>
        </div>
        <dl className="proof">
          <div>
            <dd className="num">
              {passed} of {tested.length}
            </dd>
            <dt>scripted conversations passed, with the real AI and the bank's real checks</dt>
          </div>
          <div>
            <dd className="num">
              {papers.right} of {papers.of}
            </dd>
            <dt>questions on AU Bank's papers answered right, {papers.on}</dt>
          </div>
          <div>
            <dd className="num">
              {names.after} of {names.of}
            </dd>
            <dt>difficult product names heard correctly. For the last one, the agent asks.</dt>
          </div>
          <div>
            <dd className="num">₹{COST.perMinute.toFixed(2)}</dd>
            <dt>a minute is what a phone call costs, at standard list prices. <a href="#/built">See the breakdown</a></dt>
          </div>
        </dl>
        <a className="btn primary big" href="#/tests">
          Read the test cases
          <ArrowRight size={18} aria-hidden />
        </a>
      </div>
    </section>
  );
}

/** The voice waveform under the intro, as wide as the text column (it re-measures on resize). */
function HeroWave() {
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const measure = () => setWidth(Math.min(560, Math.floor(el.clientWidth)));
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return (
    <div className="hero-wave" ref={box}>
      {width > 0 && <VoiceWave width={width} height={Math.round(Math.min(96, width * 0.18))} />}
    </div>
  );
}

function CustomerEntry() {
  const [customers, setCustomers] = useState<DemoCustomer[]>([]);
  const [who, setWho] = useState("CIF100012");
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    tryApi
      .customers()
      .then(setCustomers)
      .catch(() => setError("Could not reach the bank just now. Try again in a moment."));
  }, []);
  const person = customers.find((c) => c.id === who);
  return (
    <div className="entry-body" role="tabpanel">
      <p className="entry-lede">Call the agent from this browser as a test customer. Use headphones if you can.</p>
      <CustomerSelect label="Call as" customers={customers} value={who} onChange={setWho} stranger />
      {person && (
        <p className="entry-key">
          <KeyRound size={16} aria-hidden />
          <span>
            When asked, type <kbd className="num">{person.dob_keypad}#</kbd> on the keypad
          </span>
        </p>
      )}
      {error && <p className="error-line">{error}</p>}
      <a className="btn primary big" href={`#/try?c=${who}&go=1`}>
        <PhoneCall size={18} aria-hidden />
        Start a call
      </a>
    </div>
  );
}

function TeamEntry() {
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [opened, setOpened] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.login(password);
      // The console gets its own tab; this page stays for test calls. If the browser blocks
      // the new tab, open the console here instead.
      const tab = window.open(`${location.pathname}#/live`, "_blank");
      if (tab) {
        tab.opener = null;
        setPassword("");
        setOpened(true);
      } else {
        location.hash = "#/live";
      }
    } catch {
      setError("That password is not right.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <form className="entry-body" role="tabpanel" onSubmit={submit}>
      <p className="entry-lede">Watch calls live, take handoffs on the agent desk, verify the audit chain and reset the demo.</p>
      <label className="field">
        Console password
        <input className="input" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
      </label>
      {error && (
        <p className="error-line" role="alert">
          {error}
        </p>
      )}
      {opened && (
        <p className="entry-note" role="status">
          The console is open in a new tab. This page stays here for test calls.
        </p>
      )}
      <button className="btn primary big" type="submit" disabled={!password || busy}>
        Open the console
        <ArrowRight size={18} aria-hidden />
      </button>
    </form>
  );
}
