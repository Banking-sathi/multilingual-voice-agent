import { Check, ChevronDown } from "lucide-react";
import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

export type Option<V extends string | number> = { value: V; label: string; detail?: string };

/** The one dropdown used on every page. Options can carry a second line, which the browser's own
 * dropdown cannot show. Keyboard: arrows, Home, End, a first letter, Enter and Escape. */
export function Select<V extends string | number>(props: {
  label: ReactNode;
  value: V;
  options: Option<V>[];
  onChange: (v: V) => void;
  placeholder?: string;
  disabled?: boolean;
}) {
  const { options, value } = props;
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const [open, setOpen] = useState(false);
  const [up, setUp] = useState(false);
  const [active, setActive] = useState(0);
  const chosen = options.findIndex((o) => o.value === value);
  const current = options[chosen];

  const show = () => {
    const box = root.current?.getBoundingClientRect();
    if (box) setUp(window.innerHeight - box.bottom < 300 && box.top > window.innerHeight - box.bottom);
    setActive(Math.max(0, chosen));
    setOpen(true);
  };
  const pick = (i: number) => {
    if (options[i]) props.onChange(options[i].value);
    setOpen(false);
  };

  useEffect(() => {
    if (!open) return;
    const away = (e: PointerEvent) => !root.current?.contains(e.target as Node) && setOpen(false);
    document.addEventListener("pointerdown", away);
    return () => document.removeEventListener("pointerdown", away);
  }, [open]);
  useEffect(() => {
    // Scroll the list only, never the page.
    const ul = list.current;
    const li = ul?.children[active] as HTMLElement | undefined;
    if (!open || !ul || !li) return;
    if (li.offsetTop < ul.scrollTop) ul.scrollTop = li.offsetTop;
    else if (li.offsetTop + li.offsetHeight > ul.scrollTop + ul.clientHeight) ul.scrollTop = li.offsetTop + li.offsetHeight - ul.clientHeight;
  }, [open, active]);

  const onKey = (e: KeyboardEvent) => {
    const last = options.length - 1;
    if (!open) {
      if (["ArrowDown", "ArrowUp", "Enter", " "].includes(e.key)) {
        e.preventDefault();
        show();
      }
      return;
    }
    if (e.key === "Tab") return setOpen(false);
    const step: Record<string, () => void> = {
      ArrowDown: () => setActive((a) => Math.min(last, a + 1)),
      ArrowUp: () => setActive((a) => Math.max(0, a - 1)),
      Home: () => setActive(0),
      End: () => setActive(last),
      Enter: () => pick(active),
      " ": () => pick(active),
      Escape: () => setOpen(false),
    };
    if (step[e.key]) {
      e.preventDefault();
      step[e.key]();
    } else if (e.key.length === 1) {
      const from = [...options.slice(active + 1), ...options.slice(0, active + 1)];
      const hit = from.find((o) => o.label.toLowerCase().startsWith(e.key.toLowerCase()));
      if (hit) setActive(options.indexOf(hit));
    }
  };

  return (
    <div className="field" ref={root}>
      <span id={`${id}-label`}>{props.label}</span>
      <div className="dropdown">
        <button
          type="button"
          className="dropdown-button"
          role="combobox"
          aria-haspopup="listbox"
          aria-expanded={open}
          aria-controls={`${id}-list`}
          aria-labelledby={`${id}-label ${id}-value`}
          aria-activedescendant={open ? `${id}-${active}` : undefined}
          disabled={props.disabled}
          onClick={() => (open ? setOpen(false) : show())}
          onKeyDown={onKey}
        >
          <span id={`${id}-value`} className="dropdown-text">
            <span className="dropdown-label">{current?.label ?? props.placeholder ?? "Choose"}</span>
            {current?.detail && <span className="dropdown-detail">{current.detail}</span>}
          </span>
          <ChevronDown size={18} aria-hidden />
        </button>
        {open && (
          <ul id={`${id}-list`} ref={list} className={up ? "dropdown-list up" : "dropdown-list"} role="listbox" aria-labelledby={`${id}-label`}>
            {options.map((o, i) => (
              <li
                key={o.value}
                id={`${id}-${i}`}
                role="option"
                aria-selected={i === chosen}
                className={i === active ? "active" : undefined}
                onPointerMove={() => setActive(i)}
                onPointerDown={(e) => e.preventDefault() /* keep focus on the button */}
                onClick={() => pick(i)}
              >
                <span className="dropdown-text">
                  <span className="dropdown-label">{o.label}</span>
                  {o.detail && <span className="dropdown-detail">{o.detail}</span>}
                </span>
                {i === chosen && <Check size={18} aria-hidden />}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
