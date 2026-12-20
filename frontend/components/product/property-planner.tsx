"use client";

import { useEffect, useState } from "react";
import samples from "../../lib/decision-demo.json";
import { blankProperty, costs, emptyPlanner, headroom, isReady, MAX_AMOUNT, MAX_OPTIONS, parseNumber, restorePlanner, type Mode, type Planner, type Property } from "../../lib/property-planner";

const fa = new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 3 });
const amount = (n: number | null) => n === null ? "—" : fa.format(n);
const keyFor = (mode: Mode) => `qeymatban.compare.v1.${mode}`;

function NumberField({ label, value, change, max = MAX_AMOUNT }: { label: string; value: number; change: (n: number) => void; max?: number }) {
  const [draft, setDraft] = useState<string | null>(null);
  const invalid = draft !== null && parseNumber(draft, max) === null;
  return <label className="plannerField">
    <span>{label}</span>
    <input type="text" inputMode="decimal" dir="ltr" value={draft ?? (value ? fa.format(value).replaceAll("٬", "") : "")} placeholder="۰" maxLength={14}
      aria-invalid={invalid} onChange={(event) => {
        const text = event.target.value;
        setDraft(text);
        const parsed = parseNumber(text, max);
        if (parsed !== null) change(parsed);
      }} onBlur={() => { if (!invalid) setDraft(null); }} />
    {invalid && <small className="plannerError">عدد ۰ تا {fa.format(max)} با حداکثر سه رقم اعشار وارد کنید؛ محاسبه بر اساس آخرین مقدار معتبر است.</small>}
  </label>;
}

function scenarioOptions(mode: Mode): Property[] {
  return Object.values(samples).map(({ subject, modes }, index) => {
    const deposit = mode === "rent" ? (index ? 500 : 800) : 0;
    const offer = (modes[mode].offer ?? 0) / 1e6;
    return { ...blankProperty(), name: subject.neighborhood, area: subject.area, demo: true, deposit,
      price: mode === "rent" ? Math.max(0, offer - deposit * .03) : offer };
  });
}

export function PropertyPlanner() {
  const [mode, setMode] = useState<Mode>("buy");
  return <>
    <div className="plannerModes" role="group" aria-label="نوع معامله">
      <button type="button" aria-pressed={mode === "buy"} onClick={() => setMode("buy")}>مقایسهٔ خرید</button>
      <button type="button" aria-pressed={mode === "rent"} onClick={() => setMode("rent")}>مقایسهٔ اجاره</button>
    </div>
    <section hidden={mode !== "buy"}><Workspace mode="buy" /></section>
    <section hidden={mode !== "rent"}><Workspace mode="rent" /></section>
  </>;
}

function Workspace({ mode }: { mode: Mode }) {
  const [state, setState] = useState<Planner>(emptyPlanner);
  const [ready, setReady] = useState(false);
  const [localError, setLocalError] = useState(false);
  const [notice, setNotice] = useState("");
  const [resetting, setResetting] = useState(false);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    try { setState(restorePlanner(localStorage.getItem(keyFor(mode)))); }
    catch { setLocalError(true); }
    setReady(true);
  }, [mode]);

  if (!ready) return <p role="status">در حال آماده‌سازی دفتر مقایسه…</p>;

  function update(next: Planner, clear = false) {
    setState(next);
    try {
      if (clear) localStorage.removeItem(keyFor(mode));
      else localStorage.setItem(keyFor(mode), JSON.stringify({ version: 1, ...next }));
      setLocalError(false);
    } catch { setLocalError(true); }
  }
  const rent = mode === "rent";
  const { options, budget } = state;
  const updateProperty = (index: number, patch: Partial<Property>) => update({ ...state, options: options.map((option, i) => i === index ? { ...option, ...patch } : option) });
  const comparable = options.filter(option => isReady(option, mode));
  return <>
    <div className="plannerToolbar">
      <p>همهٔ مبالغ بر حسب <strong>میلیون تومان</strong> هستند. {localError ? "ذخیرهٔ محلی در دسترس نیست؛ تغییرات ممکن است بعد از بستن صفحه از دست بروند." : "تغییرات فقط در همین مرورگر ذخیره می‌شوند."}</p>
      <div>
        <button type="button" disabled={options.length >= MAX_OPTIONS} onClick={() => {
          update({ ...state, options: [...options, blankProperty()] }); setNotice("یک گزینه اضافه شد.");
        }}>+ افزودن ملک</button>
        <button type="button" disabled={options.length >= MAX_OPTIONS || options.some(option => option.demo)} onClick={() => {
          const untouched = options.length === 1 && Object.keys(blankProperty()).every(key => options[0][key as keyof Property] === blankProperty()[key as keyof Property]);
          update({ ...state, options: [...(untouched ? [] : options), ...scenarioOptions(mode)].slice(0, MAX_OPTIONS) });
          setNotice("نمونهٔ ساختگی برای تمرین اضافه شد.");
        }}>افزودن نمونهٔ دمو</button>
        <button type="button" onClick={() => setResetting(!resetting)} aria-expanded={resetting}>پاک‌کردن دفتر</button>
      </div>
    </div>
    {resetting && <div className="plannerConfirm"><p>همهٔ ملک‌ها و بودجهٔ همین بخش پاک شوند؟</p><button type="button" onClick={() => {
      update(emptyPlanner(), true); setRevision(revision + 1); setResetting(false); setNotice("دفتر پاک شد.");
    }}>بله، پاک شود</button> <button type="button" onClick={() => setResetting(false)}>انصراف</button></div>}
    <p className="plannerStatus" role="status">{notice}</p>
    <div className="plannerEdit" key={revision}>
      <fieldset className="plannerCard plannerBudget">
        <legend>بودجهٔ شما</legend>
        <NumberField label="سقف نقد برای شروع" value={budget.cash} change={cash => update({ ...state, budget: { ...budget, cash } })} />
        <NumberField label="سقف هزینهٔ ماهانه" value={budget.monthly} change={monthly => update({ ...state, budget: { ...budget, monthly } })} />
        {rent && <NumberField label="نرخ ماهانهٔ تبدیل ودیعه (٪)" value={budget.depositRate} max={100} change={depositRate => update({ ...state, budget: { ...budget, depositRate } })} />}
        <p>بودجهٔ صفر یعنی سقف مشخص نشده.{rent ? " نرخ تبدیل صرفاً فرض مقایسه است و مبلغ پرداختی واقعی را تغییر نمی‌دهد." : " این ابزار خرید نقدی را می‌سنجد و اقساط وام را محاسبه نمی‌کند."}</p>
      </fieldset>
      <div className="plannerOptions">
        {options.map((option, index) => <fieldset className="plannerCard" key={index}>
          <legend>ملک {fa.format(index + 1)} {option.demo && <span className="plannerBadge">نمونهٔ ساختگی</span>}</legend>
          <label className="plannerField">نام دلخواه<input value={option.name} maxLength={60} placeholder="مثلاً گزینهٔ نزدیک مترو" onChange={event => updateProperty(index, { name: event.target.value })} /></label>
          <NumberField label="متراژ (مترمربع)" value={option.area} max={100_000} change={area => updateProperty(index, { area })} />
          <NumberField label={rent ? "اجارهٔ ماهانه" : "قیمت خرید"} value={option.price} change={price => updateProperty(index, { price })} />
          {rent && <NumberField label="ودیعهٔ قابل برگشت" value={option.deposit} change={deposit => updateProperty(index, { deposit })} />}
          <NumberField label="هزینه‌های یک‌باره (مثلاً کمیسیون)" value={option.upfront} change={upfront => updateProperty(index, { upfront })} />
          <NumberField label="هزینه‌های جانبی ماهانه" value={option.monthly} change={monthly => updateProperty(index, { monthly })} />
          <button type="button" className="plannerRemove" aria-label={`حذف ملک ${fa.format(index + 1)}`} onClick={() => {
            const remaining = options.filter((_, i) => i !== index);
            update({ ...state, options: remaining.length ? remaining : [blankProperty()] });
            setRevision(revision + 1); setNotice("گزینه حذف شد.");
          }}>حذف گزینه</button>
        </fieldset>)}
      </div>
    </div>
    <section className="plannerResults" aria-labelledby={`results-${mode}`}>
      <h2 id={`results-${mode}`}>مقایسهٔ هزینه‌ها</h2>
      {comparable.length === 0 ? <p>برای شروع، {rent ? "اجاره یا ودیعهٔ" : "قیمت خریدِ"} دست‌کم یک ملک را وارد کنید.</p> : <>
        <div className="plannerTable" role="region" aria-label="جدول قابل پیمایش هزینه‌ها" tabIndex={0}>
          <table><caption>مبالغ به میلیون تومان</caption>
            <thead><tr><th scope="col">شاخص</th>{comparable.map((option, i) => <th key={i} scope="col">{option.name.trim() || `ملک ${fa.format(options.indexOf(option) + 1)}`} {option.demo && <small className="plannerBadge">دمو</small>}</th>)}</tr></thead>
            <tbody>{([
              ["نقد لازم در شروع", "entry"], ["پرداخت ماهانه با هزینه‌های جانبی", "monthly"],
              ...(rent ? [["هزینهٔ معادل ماهانه با ودیعه", "equivalent"]] : [["قیمت هر مترمربع", "perMetre"]]),
              ["کل وجه پرداختی در سال اول", "firstYear"],
            ] as [string, keyof ReturnType<typeof costs>][]).map(([label, field]) => <tr key={field}><th scope="row">{label}</th>{comparable.map((option, i) => <td key={i}>{amount(costs(option, mode, budget.depositRate)[field])}</td>)}</tr>)}
            {([ ["بودجهٔ نقدی", "entry", budget.cash], ["بودجهٔ ماهانه", "monthly", budget.monthly] ] as const).map(([label, field, limit]) => <tr key={field}><th scope="row">{label}</th>{comparable.map((option, i) => {
              const difference = headroom(limit, costs(option, mode, budget.depositRate)[field]);
              return <td key={i} data-gap={difference === null ? undefined : difference < -1e-8 ? "deficit" : "within"}>{difference === null ? "تعیین نشده" : Math.abs(difference) < 1e-8 ? "برابر سقف" : `${amount(Math.abs(difference))} ${difference < 0 ? "کسری" : "باقی‌مانده"}`}</td>;
            })}</tr>)}</tbody>
          </table>
        </div>
        <p>{rent ? "وجه پرداختی سال اول شامل ودیعهٔ قابل برگشت است؛ هزینهٔ معادل ماهانه فقط برای مقایسه است، نه پرداخت واقعی." : "وجه پرداختی سال اول شامل کل قیمت خرید است؛ این عدد هزینهٔ خالص مالکیت یا بازده سرمایه‌گذاری نیست."}</p>
      </>}
    </section>
  </>;
}
