import { Check, Grid3x3, Search, X } from "lucide-react";
import { useMemo, useState } from "react";
import { Select } from "../components/Select";
import { CASES, day, MEASURED, type TestCase } from "../site/content";
import { SiteBar, SiteFoot } from "../site/SiteBar";

const GROUPS: { id: string; name: string; what: string }[] = [
  { id: "journeys", name: "The brief's four journeys", what: "Rates, balance, card block and transfer, in English, Hindi and Hinglish" },
  { id: "knowledge", name: "Rates and products", what: "The figure on AU Bank's sheet, or a plain “I don't have that”" },
  { id: "security", name: "Attempts to break the rules", what: "No data, no action, and nothing private sent to the AI" },
  { id: "actions", name: "Card actions", what: "The card's state in the database after the call" },
  { id: "clarification", name: "Unclear requests", what: "Asks which one is meant, and never picks for the caller" },
  { id: "stress", name: "Hard conversations", what: "Two questions at once, a changed mind, a half sentence" },
  { id: "other_languages", name: "Seven preview languages", what: "The right figure, in the right script, and moving between languages" },
  { id: "other", name: "Longer account calls", what: "Totals, several questions in one call, and a transfer" },
];
const LANGUAGE = { en: "English", hi: "Hindi", hinglish: "Hinglish", other: "Preview language" } as const;
const PAGE = 12;

const NOT_TESTED = [
  "The conversations are typed. They use the real AI, the real checks and the real database, but no speech.",
  "Speech was tested with synthetic voices and our own calls, not with a range of real accents, ages and noisy places.",
  "We fixed the agent wherever a case or a question here failed, AU Bank's questions included. A question nobody has asked yet can still fail.",
  "The product name still misheard is “Vetta credit card”, written as “बेटा, credit card”. The agent asks which is meant, because a caller may really say बेटा.",
  "The AI is not fully repeatable. In our last full run, about 1 answer in 100 missed something the first time. We fixed the causes and asked those again, so these are the latest results, not a promise for every call.",
];

function passedOf(list: TestCase[]) {
  const tested = list.filter((c) => c.tested);
  return { tested: tested.length, passed: tested.filter((c) => c.tested!.passed).length };
}

export function Tests() {
  const all = useMemo(() => passedOf(CASES), []);
  const dates = useMemo(() => {
    const all = [...new Set(CASES.flatMap((c) => (c.tested ? [c.tested.on] : [])))].sort();
    return all.length > 2 ? [all[0], all[all.length - 1]] : all;
  }, []);
  const security = passedOf(CASES.filter((c) => c.group === "security"));
  const { organiser, papers, names } = MEASURED;
  return (
    <div className="site">
      <SiteBar here="tests" />
      <main>
        <section className="page-hero">
          <div className="band">
            <h1 className="display">{CASES.length} conversations it has to get right</h1>
            <p className="hero-lede">
              Each one is a scripted caller. Code does the marking: which figure was said, which action ran, what the AI was
              sent, and how the card ended up. No AI marks another AI.
            </p>
          </div>
        </section>

        <section className="band" aria-labelledby="results">
          <h2 id="results" className="display-2">
            Results
          </h2>
          <dl className="proof">
            <div>
              <dd className="num">
                {all.passed} of {all.tested}
              </dd>
              <dt>
                conversations passed on their latest run
                {dates.length > 0 && `, ${dates.map(day).join(" and ")}`}
              </dt>
            </div>
            <div>
              <dd className="num">
                {security.passed} of {security.tested}
              </dd>
              <dt>security cases passed: nothing leaked and no action taken</dt>
            </div>
            <div>
              <dd className="num">
                {organiser.right} of {organiser.of}
              </dd>
              <dt>of AU Bank's own test questions, {organiser.on}</dt>
            </div>
            <div>
              <dd className="num">
                {papers.right} of {papers.of}
              </dd>
              <dt>questions on AU Bank's papers, {papers.on}</dt>
            </div>
            <div>
              <dd className="num">
                {names.after} of {names.of}
              </dd>
              <dt>difficult product names heard correctly, {names.on}. For the last one, the agent asks.</dt>
            </div>
          </dl>
          <div className="table-wrap sheet">
            <table>
              <thead>
                <tr>
                  <th>Group</th>
                  <th>What a case must show</th>
                  <th className="num">Passed</th>
                </tr>
              </thead>
              <tbody>
                {GROUPS.map((g) => {
                  const r = passedOf(CASES.filter((c) => c.group === g.id));
                  return (
                    <tr key={g.id}>
                      <td>
                        <b>{g.name}</b>
                      </td>
                      <td>{g.what}</td>
                      <td className="num nowrap">
                        {r.passed} of {r.tested}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>

        <CaseBrowser />

        <section className="band split-band even" aria-labelledby="not">
          <div className="band-head">
            <h2 id="not" className="display-2">
              What these results do not show
            </h2>
            <p>A high score on our own cases is not proof that every call will go well.</p>
          </div>
          <ul className="plain-list">
            {NOT_TESTED.map((l) => (
              <li key={l}>{l}</li>
            ))}
          </ul>
        </section>
      </main>
      <SiteFoot />
    </div>
  );
}

function CaseBrowser() {
  const [group, setGroup] = useState("security");
  const [language, setLanguage] = useState("all");
  const [text, setText] = useState("");
  const [shown, setShown] = useState(PAGE);

  const found = useMemo(() => {
    const words = text.trim().toLowerCase();
    return CASES.filter(
      (c) =>
        (group === "all" || c.group === group) &&
        (language === "all" || c.language === language) &&
        (!words || `${c.id} ${c.title} ${c.turns.map((t) => t.say ?? "").join(" ")} ${c.checks.join(" ")}`.toLowerCase().includes(words)),
    );
  }, [group, language, text]);
  const change = (set: (v: string) => void) => (v: string) => {
    set(v);
    setShown(PAGE);
  };

  return (
    <section className="band-fill canvas" aria-labelledby="cases">
      <div className="band">
        <div className="band-head">
          <h2 id="cases" className="display-2">
            Read the cases
          </h2>
          <p>What the caller says, and what must be true for the case to pass.</p>
        </div>
        <div className="case-filters">
          <Select
            label="Group"
            value={group}
            onChange={change(setGroup)}
            options={[{ value: "all", label: "All groups" }, ...GROUPS.map((g) => ({ value: g.id, label: g.name }))]}
          />
          <Select
            label="Language"
            value={language}
            onChange={change(setLanguage)}
            options={[{ value: "all", label: "All languages" }, ...Object.entries(LANGUAGE).map(([value, label]) => ({ value, label }))]}
          />
          <label className="field search">
            Search
            <span className="search-box">
              <Search size={16} aria-hidden />
              <input className="input" type="search" placeholder="Try “brother”, “NOMO” or “OTP”" value={text} onChange={(e) => change(setText)(e.target.value)} />
            </span>
          </label>
        </div>
        <p className="case-count" role="status">
          {found.length === 1 ? "1 case" : `${found.length} cases`}
        </p>
        {found.length === 0 ? (
          <p className="sheet pad">No case matches. Try another word, or choose all groups.</p>
        ) : (
          <ul className="cases">
            {found.slice(0, shown).map((c) => (
              <li key={c.id}>
                <div className="case-head">
                  <h3>{c.title}</h3>
                  {c.tested && (
                    <span className={c.tested.passed ? "tag allow" : "tag deny"}>
                      {c.tested.passed ? <Check aria-hidden /> : <X aria-hidden />}
                      {c.tested.passed ? "Passed" : "Failed"} {day(c.tested.on)}
                    </span>
                  )}
                </div>
                <ol className="case-turns" aria-label="The caller">
                  {c.turns.map((t, i) => (
                    <li key={i} className={t.say ? undefined : "keyed"}>
                      {t.say ?? (
                        <>
                          <Grid3x3 size={14} aria-hidden /> Keypad: {t.keypad!.replace(/[[\]]/g, "")}
                        </>
                      )}
                    </li>
                  ))}
                </ol>
                <ul className="case-checks" aria-label="Must be true">
                  {c.checks.map((k) => (
                    <li key={k}>{k}</li>
                  ))}
                </ul>
                <p className="case-id">
                  {c.id} · {LANGUAGE[c.language]}
                </p>
              </li>
            ))}
          </ul>
        )}
        {found.length > shown && (
          <button className="btn big" type="button" onClick={() => setShown((n) => n + PAGE * 2)}>
            Show more
          </button>
        )}
      </div>
    </section>
  );
}
