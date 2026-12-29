"use client";

import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from "react";
import "./combobox.css";

export type ComboboxOption = { value: string; label: string; hint?: string };

type ComboboxProps = {
  name?: string;
  label?: string;
  options: ComboboxOption[];
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  searchable?: boolean;
  disabled?: boolean;
  hint?: string;
  className?: string;
  id?: string;
};

/**
 * Accessible custom select/combobox (WAI-ARIA 1.2 pattern) for RTL Persian UI.
 * Replaces native <select> with consistent styling, keyboard navigation and type-ahead.
 */
export function Combobox({
  name,
  label,
  options,
  value,
  onChange,
  placeholder = "انتخاب کنید",
  searchable = false,
  disabled = false,
  hint,
  className = "",
  id,
}: ComboboxProps) {
  const autoId = useId();
  const listId = `${id ?? autoId}-listbox`;
  const labelId = `${id ?? autoId}-label`;
  const rootRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [query, setQuery] = useState("");

  const selectedIndex = useMemo(() => options.findIndex(option => option.value === value), [options, value]);
  const selected = selectedIndex >= 0 ? options[selectedIndex] : undefined;

  const filtered = useMemo(() => {
    const term = query.trim().toLowerCase();
    if (!searchable || !term) return options;
    return options.filter(option => `${option.label} ${option.hint ?? ""}`.toLowerCase().includes(term));
  }, [options, query, searchable]);

  useEffect(() => {
    if (!open) return;
    function onPointer(event: PointerEvent) {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("pointerdown", onPointer);
    return () => document.removeEventListener("pointerdown", onPointer);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const list = listRef.current;
    const node = list?.querySelector<HTMLElement>(`[data-index="${active}"]`);
    node?.scrollIntoView({ block: "nearest" });
  }, [active, open]);

  function openList(initial?: number) {
    if (disabled) return;
    setQuery("");
    setActive(initial ?? Math.max(0, selectedIndex));
    setOpen(true);
    if (searchable) requestAnimationFrame(() => inputRef.current?.focus());
  }

  function closeList(restoreFocus = false) {
    setOpen(false);
    setQuery("");
    if (restoreFocus) triggerRef.current?.focus();
  }

  function commit(index: number) {
    const option = filtered[index];
    if (!option) return;
    onChange(option.value);
    closeList(true);
  }

  function move(step: number) {
    if (!filtered.length) return;
    setActive(current => (current + step + filtered.length) % filtered.length);
  }

  function onTriggerKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (!open) openList(Math.max(0, selectedIndex));
      else move(event.key === "ArrowDown" ? 1 : -1);
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      if (open) commit(active);
      else openList();
    } else if (event.key === "Escape") {
      if (open) {
        event.preventDefault();
        closeList();
      }
    } else if (event.key === "Home" && open) {
      event.preventDefault();
      setActive(0);
    } else if (event.key === "End" && open) {
      event.preventDefault();
      setActive(Math.max(0, filtered.length - 1));
    } else if (event.key === "Tab" && open) {
      closeList();
    }
  }

  function onListKeyDown(event: KeyboardEvent<HTMLUListElement>) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      move(1);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      move(-1);
    } else if (event.key === "Enter") {
      event.preventDefault();
      commit(active);
    } else if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      closeList(true);
    } else if (event.key === "Home") {
      event.preventDefault();
      setActive(0);
    } else if (event.key === "End") {
      event.preventDefault();
      setActive(Math.max(0, filtered.length - 1));
    } else if (event.key === "Tab") {
      closeList();
    }
  }

  const activeId = open && filtered[active] ? `${listId}-${active}` : undefined;

  return (
    <div ref={rootRef} className={`combo ${className}`.trim()} data-open={open || undefined} data-disabled={disabled || undefined}>
      {label && <span id={labelId} className="comboLabel">{label}</span>}
      {name && <input type="hidden" name={name} value={value} />}
      <button
        ref={triggerRef}
        type="button"
        id={id}
        className="comboTrigger"
        role="combobox"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={listId}
        aria-labelledby={label ? `${labelId} ${id ?? autoId}-value` : undefined}
        aria-activedescendant={activeId}
        disabled={disabled}
        onClick={() => (open ? closeList() : openList())}
        onKeyDown={onTriggerKeyDown}
      >
        <span id={`${id ?? autoId}-value`} className={selected ? "comboValue" : "comboPlaceholder"}>
          {selected ? selected.label : placeholder}
        </span>
        <svg className="comboChevron" viewBox="0 0 20 20" aria-hidden="true">
          <path d="M5.5 7.5 10 12l4.5-4.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
      {hint && <span className="comboHint">{hint}</span>}
      {open && (
        <div className="comboPanel">
          {searchable && (
            <input
              ref={inputRef}
              className="comboSearch"
              value={query}
              onChange={event => { setQuery(event.target.value); setActive(0); }}
              onKeyDown={event => {
                if (event.key === "ArrowDown") { event.preventDefault(); move(1); }
                else if (event.key === "ArrowUp") { event.preventDefault(); move(-1); }
                else if (event.key === "Enter") { event.preventDefault(); commit(active); }
                else if (event.key === "Escape") { event.preventDefault(); closeList(true); }
              }}
              placeholder="جستجو…"
              aria-label="جستجو در گزینه‌ها"
              aria-controls={listId}
              aria-activedescendant={activeId}
            />
          )}
          <ul
            ref={listRef}
            id={listId}
            className="comboList"
            role="listbox"
            aria-labelledby={label ? labelId : undefined}
            tabIndex={-1}
            onKeyDown={onListKeyDown}
          >
            {filtered.length === 0 && <li className="comboEmpty" role="presentation">گزینه‌ای یافت نشد</li>}
            {filtered.map((option, index) => (
              <li
                key={option.value}
                id={`${listId}-${index}`}
                data-index={index}
                role="option"
                aria-selected={option.value === value}
                className="comboOption"
                data-active={index === active || undefined}
                onPointerEnter={() => setActive(index)}
                onMouseDown={event => event.preventDefault()}
                onClick={() => commit(index)}
              >
                <span className="comboCheck" aria-hidden="true">
                  {option.value === value && (
                    <svg viewBox="0 0 20 20"><path d="m4.5 10.5 3.5 3.5 7.5-8" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>
                  )}
                </span>
                <span className="comboOptionText">{option.label}{option.hint && <small>{option.hint}</small>}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
