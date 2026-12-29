"use client";

import Link from "next/link";
import { useState } from "react";
import data from "../../lib/decision-demo.json";
import { chartPositions, offerPosition, scenarioOffer, type Preset } from "../../lib/demo-scenario";
import { integer } from "./decision-result";
import { Combobox } from "../ui/combobox";
import "./demo.css";

const modes = {
  buy: { label: "خرید", question: "قیمت فروشنده منطقی است؟", offer: "پیشنهاد فروشنده" },
  rent: { label: "اجاره", question: "اجاره و ودیعه روی هم چقدر می‌شود؟", offer: "پیشنهاد معادل ماهانه" },
  price: { label: "قیمت‌گذاری", question: "برای آگهی از چه بازه‌ای شروع کنم؟", offer: "قیمت آزمایشی آگهی" },
} as const;
type Mode = keyof typeof modes;
type Sample = keyof typeof data;

const presets = { example: "نمونهٔ اولیه", below: "کمتر", within: "نزدیک میانه", above: "بیشتر" } as const;
const findings = { below: "پایین‌تر از بازه", within: "در بازهٔ مرجع", above: "بالاتر از بازه", reference: "بازهٔ مرجع قیمت‌گذاری" } as const;
const guidance = {
  buy: { below: "قبل از تصمیم، وضعیت ملک و شرایط معامله را بررسی کنید.", within: "شرایط معامله و هزینه‌های جانبی را هم در نظر بگیرید.", above: "از فروشنده بخواهید تفاوت قیمت را با امکانات یا شرایط معامله توضیح دهد.", reference: "برای مقایسه، یک پیشنهاد انتخاب کنید." },
  rent: { below: "شرایط قرارداد و هزینه‌های جانبی را بررسی کنید.", within: "ترکیب ودیعه و اجاره را با بودجهٔ نقدی خود بسنجید.", above: "مبلغ معادل را مبنای مقایسه بگذارید و دربارهٔ ودیعه و اجاره مذاکره کنید.", reference: "برای مقایسه، یک پیشنهاد انتخاب کنید." },
  price: { below: "قیمت آگهی پایین‌تر از بازه است؛ این اختلاف را پیش از انتشار بررسی کنید.", within: "قیمت آزمایشی در بازه است، اما قیمت نهایی معامله قطعی نیست.", above: "برای قیمت بالاتر، به تفاوت مستند ملک با نمونه‌های مشابه نیاز دارید.", reference: "از این بازه برای بررسی نقطهٔ شروع آگهی استفاده کنید، نه پیش‌بینی قطعی فروش." },
} as const;
const roleNames: Record<string, string> = { contract: "معاملهٔ قطعی", broker: "نظر مشاور", community: "گزارش محلی", listing: "قیمت آگهی" };
const decimal = new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 2 });
const percent = new Intl.NumberFormat("fa-IR", { style: "percent", maximumFractionDigits: 1 });
const money = (value: number, rent: boolean) => decimal.format(value / (rent ? 1e6 : 1e9));

export function ProductDemo() {
  const [mode, setMode] = useState<Mode>("buy");
  const [sample, setSample] = useState<Sample>("saadat");
  const [preset, setPreset] = useState<Preset>("example");
  const { subject, modes: results } = data[sample];
  const result = results[mode];
  const { low, mid, high } = result;
  const rent = mode === "rent";
  const unit = rent ? "میلیون تومان در ماه" : "میلیارد تومان";
  const range = low === null || mid === null || high === null ? null : { low, mid, high };
  const offer = range && (preset !== "example" || result.offer !== null)
    ? scenarioOffer(range, result.offer ?? range.mid, preset, rent ? 1e5 : 1e7) : null;
  const finding = range && offer !== null ? offerPosition(range, offer) : "reference";
  const chart = range ? chartPositions(range, offer) : null;
  const anchor = result.sources.find(source => source.kind === "contract");

  return (
    <section className="demoStudio" id="demo" aria-labelledby="demo-title">
      <header className="studioHeader">
        <div><span className="productEyebrow"><i /> دموی تعاملی</span><h2 id="demo-title">ببینید یک پیشنهاد کجای بازار می‌ایستد</h2><p>هدف و ملک را انتخاب کنید. بعد پیشنهاد را تغییر دهید و دلیل نتیجه را ببینید.</p></div>
        <span className="studioBadge">دادهٔ ساختگی · بدون ثبت‌نام</span>
      </header>
      <div className="studioFrame">
        <div className="studioModes" role="group" aria-label="هدف تحلیل">
          {(Object.keys(modes) as Mode[]).map(key => (
            <button type="button" key={key} aria-pressed={mode === key} onClick={() => { setMode(key); setPreset("example"); }}>{modes[key].label}</button>
          ))}
        </div>
        <div className="studioGrid">
          <div className="studioControls">
            <div className="studioStep"><span>۰۱</span><h3>ملک نمونه</h3></div>
            <div className="studioProperty">
              <Combobox
                label="محله"
                value={sample}
                onChange={next => { setSample(next as Sample); setPreset("example"); }}
                options={Object.entries(data).map(([key, { subject: property }]) => ({
                  value: key,
                  label: `${property.neighborhood}، ${property.city}`,
                }))}
              />
            </div>
            <dl className="studioFacts">
              <div><dt>متراژ</dt><dd>{integer.format(subject.area)} مترمربع</dd></div>
              <div><dt>سن بنا</dt><dd>{integer.format(subject.age)} سال</dd></div>
              <div><dt>پارکینگ</dt><dd>{subject.parking ? "دارد" : "ندارد"}</dd></div>
            </dl>
            <div className="studioOffer">
              <div className="studioStep"><span>۰۲</span><h3>پیشنهاد را تغییر دهید</h3></div>
              <div className="studioPresets" role="group" aria-label="پیشنهاد آزمایشی">
                {(Object.keys(presets) as Preset[]).map(key => (
                  <button type="button" key={key} aria-pressed={preset === key} onClick={() => setPreset(key)}>{presets[key]}</button>
                ))}
              </div>
              <div className="studioAmount"><span>{modes[mode].offer}</span><strong>{offer === null ? "وارد نشده" : `${money(offer, rent)} ${unit}`}</strong></div>
              {rent && <p className="studioHint">معادل ماهانه = اجاره + {percent.format(result.rent_rate ?? 0)} ودیعه. این نرخ فقط فرض دمو است.</p>}
            </div>
          </div>
          <section className="studioReport" aria-labelledby="studio-result">
            <div className="studioStep"><span>۰۳</span><h3 id="studio-result">نتیجه و دلیل آن</h3></div>
            <p className="studioQuestion">{modes[mode].question}</p>
            <div className="studioLive" aria-live="polite" aria-atomic="true">
              {range && chart ? <>
                <div className="studioVerdict"><span className="studioFinding" data-finding={finding}>{findings[finding]}</span>{offer !== null && <span>{percent.format(Math.abs(offer / range.mid - 1))} {offer < range.mid ? "کمتر از میانه" : offer > range.mid ? "بیشتر از میانه" : "اختلاف با میانه"}</span>}</div>
                <p className="studioPrice"><b>{money(range.low, rent)} تا {money(range.high, rent)}</b> <span>{unit}</span></p>
                <div className="studioChart" aria-hidden="true">
                  <div className="studioAxis" />
                  <div className="studioRange" style={{ insetInlineStart: `${chart.low}%`, inlineSize: `${chart.high - chart.low}%` }} />
                  <i className="studioMid" style={{ insetInlineStart: `${chart.mid}%` }} />
                  {chart.offer !== null && <i className="studioMarker" style={{ insetInlineStart: `${chart.offer}%` }} />}
                </div>
                <div className="studioLegend"><span><i className="legendRange" /> بازهٔ مرجع</span><span><i className="legendMid" /> میانه: {money(range.mid, rent)}</span>{offer !== null && <span><i className="legendOffer" /> پیشنهاد: {money(offer, rent)}</span>}</div>
                <p className="studioAdvice">{guidance[mode][finding]}</p>
              </> : <p className="studioAdvice">برای نمایش بازه، قراردادهای مشابه کافی نیست.</p>}
              <p className="studioProof"><strong>{integer.format(result.contract_count)} قرارداد قطعی</strong> از {integer.format(result.comparable_count)} نمونهٔ مشابه{anchor && result.supported ? ` · سهم قراردادها از وزن تحلیل: ${percent.format(anchor.weight)}` : ""}</p>
            </div>
            <details className="studioEvidence" key={`${sample}-${mode}`}>
              <summary>وزن منابع و شواهد را ببینید</summary>
              {[...result.sources].sort((a, b) => b.weight - a.weight).map(source => (
                <div className="studioSource" key={`${source.provider}-${source.kind}`}>
                  <span>{source.provider}<small>{roleNames[source.kind]} · {integer.format(source.count)} نمونه</small></span>
                  {result.supported && <span className="studioWeight"><b>{percent.format(source.weight)}</b><span aria-hidden="true"><i style={{ inlineSize: `${source.weight * 100}%` }} /></span></span>}
                </div>
              ))}
              <p className="studioHint">{result.context.map(source => source.provider).join("، ")} در این نمونه فقط زمینهٔ بازار را توصیف می‌کنند و وزن مستقیم ندارند.</p>
              <p className="studioHint">وزن‌ها سهم هر منبع در تحلیل‌اند، نه درصد اطمینان.</p>
            </details>
          </section>
        </div>
        <footer className="studioFooter"><p>این اعداد نمایشی‌اند و قیمت واقعی بازار نیستند.</p><Link href="/compare">مقایسهٔ ملک و بودجه <span aria-hidden="true">←</span></Link><Link href="/decision">تحلیل ملک خودتان <span aria-hidden="true">←</span></Link></footer>
      </div>
    </section>
  );
}
