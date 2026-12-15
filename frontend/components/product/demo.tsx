"use client";

import { useState } from "react";
import data from "../../lib/decision-demo.json";
import { DecisionReadout, integer } from "./decision-result";

export const modes = { buy: "خرید", rent: "اجاره", price: "قیمت‌گذاری" } as const;
export type Mode = keyof typeof modes;

export function ProductDemo() {
  const [mode, setMode] = useState<Mode>("buy");
  const [sample, setSample] = useState<keyof typeof data>("saadat");
  const { subject, modes: results } = data[sample];
  return <section className="productDemo" id="demo" aria-labelledby="demo-title">
    <header className="demoHeader"><span className="productEyebrow">دموی تعاملی · بدون ثبت‌نام</span><h2 id="demo-title">یک ملک، سه مسیر تصمیم</h2><p>ملک و هدف را عوض کنید و ببینید چه داده‌ای پشت نتیجه است.</p></header>
    <div className="demoGrid">
      <div className="decisionControls">
        <div className="modeSwitch" role="group" aria-label="هدف تحلیل">
          {(Object.keys(modes) as Mode[]).map(key => <button key={key} type="button" aria-pressed={mode === key} onClick={() => setMode(key)}>{modes[key]}</button>)}
        </div>
        <label className="decisionField">ملک نمونه<select value={sample} onChange={event => setSample(event.target.value as keyof typeof data)}>
          {Object.entries(data).map(([key, value]) => <option key={key} value={key}>{value.subject.neighborhood} · {integer.format(value.subject.area)} متر</option>)}
        </select></label>
        <dl className="sampleFacts"><div><dt>شهر</dt><dd>{subject.city}</dd></div><div><dt>سن بنا</dt><dd>{integer.format(subject.age)} سال</dd></div><div><dt>پارکینگ</dt><dd>{subject.parking ? "دارد" : "ندارد"}</dd></div></dl>
        <p>این اعداد فقط برای نمایش نحوهٔ کار موتور هستند و قیمت واقعی بازار نیستند.</p>
      </div>
      <div aria-live="polite"><DecisionReadout result={results[mode]} demo /></div>
    </div>
  </section>;
}
