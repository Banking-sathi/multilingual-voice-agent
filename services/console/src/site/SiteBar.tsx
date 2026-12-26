import { ArrowUpRight, Menu, PhoneCall, X } from "lucide-react";
import { useEffect, useState } from "react";

export type SitePage = "home" | "built" | "tests" | "try";

const PAGES: { page: SitePage; label: string; href: string }[] = [
  { page: "home", label: "Home", href: "#/" },
  { page: "built", label: "How it's built", href: "#/built" },
  { page: "tests", label: "Test cases", href: "#/tests" },
];

/** Header for the public pages. The console has its own rail. */
export function SiteBar({ here }: { here: SitePage }) {
  const [open, setOpen] = useState(false);
  useEffect(() => setOpen(false), [here]);
  return (
    <>
      <div className="util">
        <p>
          Hackathon prototype <span className="util-more">for AUreka. Not a service of AU Small Finance Bank.</span>
        </p>
        <p>Simulated customers and money</p>
      </div>
      <header className="site-bar">
        <a className="wordmark" href="#/" aria-label="AU Saathi, home">
          <img className="logo" src={`${import.meta.env.BASE_URL}logo-wordmark.png`} alt="AU Sathi" width={119} height={40} />
        </a>
        <nav id="site-nav" className={open ? "site-nav open" : "site-nav"} aria-label="Site">
          {PAGES.map((p) => (
            <a key={p.page} href={p.href} aria-current={here === p.page ? "page" : undefined}>
              {p.label}
            </a>
          ))}
          {/* The console opens in its own tab, so the public pages stay open beside it. */}
          <a href="#/live" target="_blank" rel="noopener">
            Bank team
            <ArrowUpRight size={14} aria-hidden />
          </a>
        </nav>
        {here !== "try" && (
          <a className="btn primary site-call" href="#/try">
            <PhoneCall size={16} aria-hidden />
            Try a call
          </a>
        )}
        <button className="btn site-menu" aria-expanded={open} aria-controls="site-nav" aria-label={open ? "Close menu" : "Open menu"} onClick={() => setOpen((o) => !o)}>
          {open ? <X size={20} aria-hidden /> : <Menu size={20} aria-hidden />}
        </button>
      </header>
    </>
  );
}

export function SiteFoot() {
  return (
    <footer className="site-foot">
      <div className="site-foot-in">
        <div className="site-foot-about">
          <strong>AU Saathi</strong>
          <p>
            A prototype built for the AUreka hackathon, Use Case 3. It is not a service of AU Small Finance Bank. Every
            customer, account and card here is dummy data, and nothing connects to a real bank system.
          </p>
        </div>
        <nav aria-label="Pages">
          <h2>See it</h2>
          <a href="#/try">Try a call</a>
          <a href="#/live" target="_blank" rel="noopener">
            Bank team console
          </a>
        </nav>
        <nav aria-label="About">
          <h2>Check it</h2>
          <a href="#/built">How it's built</a>
          <a href="#/tests">Test cases</a>
        </nav>
      </div>
    </footer>
  );
}
