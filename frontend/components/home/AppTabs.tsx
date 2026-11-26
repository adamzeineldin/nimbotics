"use client";

import { useRef, useState, type KeyboardEvent } from "react";
import { APP_TABS, DEFAULT_APP_TAB } from "./tabContent";

const NEXT_KEYS = ["ArrowDown", "ArrowRight"];
const PREVIOUS_KEYS = ["ArrowUp", "ArrowLeft"];

/** Tabs for what the app does with a task. Arrow keys, Home and End move between tabs, as the tabs pattern expects. */
export function AppTabs() {
  const [selected, setSelected] = useState(DEFAULT_APP_TAB);
  const buttons = useRef(new Map<string, HTMLButtonElement>());
  const tab = APP_TABS.find((t) => t.id === selected) ?? APP_TABS[0];

  const onKeyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    const at = APP_TABS.findIndex((t) => t.id === selected);
    const step = NEXT_KEYS.includes(event.key) ? 1 : PREVIOUS_KEYS.includes(event.key) ? -1 : 0;
    const target = event.key === "Home" ? 0 : event.key === "End" ? APP_TABS.length - 1
      : step === 0 ? null : (at + step + APP_TABS.length) % APP_TABS.length;
    if (target === null) return;
    event.preventDefault();
    const next = APP_TABS[target];
    setSelected(next.id);
    buttons.current.get(next.id)?.focus();
  };

  return (
    <div className="flex flex-col gap-8 md:flex-row md:gap-10">
      <div role="tablist" aria-label="What the app can do with a task"
        className="flex shrink-0 flex-row flex-wrap gap-1 md:w-[150px] md:flex-col">
        {APP_TABS.map((t) => {
          const active = t.id === tab.id;
          return (
            <button key={t.id} type="button" role="tab" id={`app-tab-${t.id}`} aria-selected={active} aria-controls="app-tab-panel"
              tabIndex={active ? 0 : -1} onClick={() => setSelected(t.id)} onKeyDown={onKeyDown}
              ref={(el) => { if (el) buttons.current.set(t.id, el); else buttons.current.delete(t.id); }}
              className={`flex min-h-11 items-center rounded-lg px-3 text-left text-[15px] transition-colors ${active ? "bg-panel-2 text-ink" : "text-ink-3 hover:text-ink"}`}>
              {t.label}
            </button>
          );
        })}
      </div>
      <div role="tabpanel" id="app-tab-panel" aria-labelledby={`app-tab-${tab.id}`} tabIndex={0}
        className="grid min-w-0 flex-1 gap-x-[72px] gap-y-8 md:min-h-[230px] md:border-l md:border-line md:pl-10 lg:grid-cols-[5fr_6fr]">
        <div className="space-y-2.5">
          <h3 className="text-[22px] font-medium tracking-[-0.015em]">{tab.title}</h3>
          <p className="text-base text-ink-2">{tab.body}</p>
        </div>
        <dl className="grid gap-x-7 gap-y-6 sm:grid-cols-2">
          {tab.points.map((point) => (
            <div key={point.title} className="space-y-1">
              <dt className="font-medium">{point.title}</dt>
              <dd className="text-sm text-ink-3">{point.body}</dd>
            </div>
          ))}
        </dl>
      </div>
    </div>
  );
}
