"use client";

import type { FormEvent } from "react";
import { useEffect, useMemo, useState } from "react";
import { Badge } from "../ui/badge";
import { Button } from "../ui/button";
import { Card } from "../ui/card";
import { Progress } from "../ui/progress";

type NumericField = "area_sqm" | "year_built" | "floor" | "total_floors" | "rooms" | "light_score" | "view_score" | "access_score";
type Adjustment = { feature: string; from: number | string | boolean | null; to: number | string | boolean | null; delta: number };
type Comparable = { id: string; similarity: number; rank?: number; neighborhood?: string | null; sold_price?: number | null; sold_date?: string | null; months_ago?: number | null; time_adjustment_factor?: number | null; adjusted_for_time?: number | null; grid_adjustment?: number | null; final_adjusted_price?: number | null; adjustments?: Adjustment[] };
type Rental = { monthly_rent: number; annual_rent: number; gross_yield: number | null; model_family: string };
type Valuation = { valuation_id?: string | null; price_low: number | null; price_mid: number | null; price_high: number | null; price_per_sqm: number | null; confidence_level: number; confidence_factors?: Record<string, number>; supported?: boolean; refusal_reasons?: string[]; neighborhood_rows?: number; imputed_features?: string[]; valuation_date?: string | null; model_version: string; feature_contributions: Record<string, number>; comparables: Comparable[]; rental?: Rental | null; market_context: { neighborhood: string; sample_size: number; median_price_per_sqm: number | null; source: string; measured_at: string } };

type FormState = { title: string; neighborhood: string; city: string; area_sqm: number; year_built: number; floor: number; total_floors: number; rooms: number; has_parking: boolean; has_elevator: boolean; has_storage: boolean; renovated: boolean; light_score: number; view_score: number; access_score: number; latitude: string; longitude: string };

type Accuracy = { sample_size: number; median_absolute_percentage_error: number | null; within_10_percent: number | null; within_15_percent: number | null; model_version: string | null; benchmark: string };
type Trend = { neighborhood: string; points: Array<{ month: string; median_price_per_sqm: number; sample_size: number }>; change_percent: number | null; source: string };

const confidenceLabels: Record<string, string> = { dispersion: "اتفاق فایل‌های مشابه", density: "تراکم دادهٔ محله", distribution: "نزدیکی به دادهٔ آموزش", completeness: "کامل‌بودن ورودی" };
const labels: Record<string, string> = { area_sqm: "متراژ", year_built: "سال ساخت", floor: "طبقه", total_floors: "تعداد طبقات", rooms: "تعداد خواب", has_parking: "پارکینگ", has_elevator: "آسانسور", has_storage: "انباری", renovated: "بازسازی", light_score: "نورگیری", view_score: "چشم‌انداز", access_score: "دسترسی" };
const initialForm: FormState = { title: "آپارتمان جدید", neighborhood: "نیاوران", city: "تهران", area_sqm: 92, year_built: 1397, floor: 3, total_floors: 6, rooms: 2, has_parking: true, has_elevator: true, has_storage: true, renovated: false, light_score: 4, view_score: 3, access_score: 4, latitude: "", longitude: "" };
const money = (value: number | null) => value === null
    ? "—"
    : new Intl.NumberFormat("fa-IR", { notation: "compact", maximumFractionDigits: 1 }).format(value) + " تومان";
const percent = (value: number | null) => value === null
    ? "—"
    : new Intl.NumberFormat("fa-IR", { style: "percent", maximumFractionDigits: 0 }).format(value);

export function ValuationWorkspace({ compact = false }: { compact?: boolean }) {
  const [form, setForm] = useState<FormState>(initialForm);
  const [result, setResult] = useState<Valuation | null>(null);
  const [loading, setLoading] = useState(false);
  const [scenario, setScenario] = useState<"base" | "renovated" | "quick_sale">("base");
  const [error, setError] = useState("");
  const contributions = useMemo(() => Object.entries(result?.feature_contributions ?? {}).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).slice(0, 6), [result]);
  const maxContribution = Math.max(1, ...contributions.map(([, value]) => Math.abs(value)));
  const scenarioFactor = scenario === "renovated" ? 1.06 : scenario === "quick_sale" ? 0.94 : 1;
  const scenarioPrice = result?.price_mid != null ? result.price_mid * scenarioFactor : null;
  const supported = result?.supported !== false;

  const [accuracy, setAccuracy] = useState<Accuracy | null>(null);
  const [trend, setTrend] = useState<Trend | null>(null);
  const [reportedPrice, setReportedPrice] = useState("");
  const [outcomeMessage, setOutcomeMessage] = useState("");
  const [reviewState, setReviewState] = useState<"idle" | "sending" | "sent">("idle");

  useEffect(() => {
    fetch("/api/backend/model/accuracy")
      .then((response) => (response.ok ? response.json() : null))
      .then((payload: Accuracy | null) => setAccuracy(payload))
      .catch(() => setAccuracy(null));
  }, []);

  useEffect(() => {
    if (!result) return;
    const name = encodeURIComponent(result.market_context.neighborhood);
    fetch(`/api/backend/neighborhoods/${name}/trend`)
      .then((response) => (response.ok ? response.json() : null))
      .then((payload: Trend | null) => setTrend(payload))
      .catch(() => setTrend(null));
  }, [result]);

  async function sendOutcome(event: FormEvent) {
    event.preventDefault();
    if (!result?.valuation_id || !reportedPrice) return;
    const response = await fetch(`/api/backend/valuations/${result.valuation_id}/feedback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reported_price: Number(reportedPrice) }),
    });
    setOutcomeMessage(response.ok ? "قیمت واقعی ثبت شد؛ در ارزیابی دقت مدل استفاده می‌شود." : "ثبت قیمت واقعی انجام نشد.");
    if (response.ok) setReportedPrice("");
  }

  async function requestReview() {
    if (!result?.valuation_id) return;
    setReviewState("sending");
    const response = await fetch(`/api/backend/valuations/${result.valuation_id}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({}),
    });
    setReviewState(response.ok ? "sent" : "idle");
  }

  async function submit(event: FormEvent) {
    event.preventDefault(); setLoading(true); setError("");
    try {
      const response = await fetch("/api/valuations", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({
        ...form,
        latitude: form.latitude ? Number(form.latitude) : null,
        longitude: form.longitude ? Number(form.longitude) : null,
      }) });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail ?? "ارزش‌گذاری انجام نشد");
      setResult(payload);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "ارتباط با سرویس برقرار نشد"); }
    finally { setLoading(false); }
  }

  function setNumber(key: NumericField, value: string) { setForm((current) => ({ ...current, [key]: Number(value) })); }

  return <div className={`valuationWorkspace ${compact ? "valuationWorkspaceCompact" : ""}`}>
    <Card className="valuationFormCard">
      <div className="cardHeading"><div className="stepNumber">۱</div><div><span className="sectionKicker">ورودی تحلیل</span><h2>مشخصات ملک</h2><p>اطلاعات دقیق‌تر، تحلیل قابل اتکاتر</p></div></div>
      <form onSubmit={submit}>
        <div className="fieldGrid">
          <label>عنوان ملک<input type="text" value={form.title} onChange={(event) => setForm((current) => ({ ...current, title: event.target.value }))} /></label>
          <label>محله<input type="text" value={form.neighborhood} onChange={(event) => setForm((current) => ({ ...current, neighborhood: event.target.value }))} /></label>
        </div>
        <div className="fieldGrid">
          {(["area_sqm", "year_built", "floor", "total_floors", "rooms"] as NumericField[]).map((key) => <label key={key}>{labels[key]}<input type="number" min={key === "year_built" ? 1300 : 0} value={form[key]} onChange={(event) => setNumber(key, event.target.value)} /></label>)}
        </div>
        <div className="fieldGrid">
          <label>عرض جغرافیایی (اختیاری)<input type="number" step="0.0001" placeholder="35.7448" value={form.latitude} onChange={(event) => setForm((current) => ({ ...current, latitude: event.target.value }))} /></label>
          <label>طول جغرافیایی (اختیاری)<input type="number" step="0.0001" placeholder="51.3753" value={form.longitude} onChange={(event) => setForm((current) => ({ ...current, longitude: event.target.value }))} /></label>
        </div>
        <div className="scoreBox"><div className="scoreBoxHeader"><span>شاخص‌های کیفی</span><small>از ۱ تا ۵</small></div>{(["light_score", "view_score", "access_score"] as NumericField[]).map((key) => <label className="scoreRow" key={key}><span>{labels[key]}</span><input type="range" min="1" max="5" value={form[key]} onChange={(event) => setNumber(key, event.target.value)} /><b>{form[key]}</b></label>)}</div>
        <div className="toggleGrid">{(["has_parking", "has_elevator", "has_storage", "renovated"] as const).map((key) => <label key={key}><input type="checkbox" checked={form[key]} onChange={(event) => setForm((current) => ({ ...current, [key]: event.target.checked }))} /><span />{labels[key]}</label>)}</div>
        <Button className="submitButton" size="lg" disabled={loading}>{loading ? "در حال تحلیل…" : "تحلیل ارزش ملک"}<span>←</span></Button>
        {error && <p className="formError" role="alert">{error}</p>}
      </form>
    </Card>
    <Card className={`valuationResultCard ${result ? "hasResult" : ""}`} aria-live="polite">
      {!result ? <div className="emptyResult"><div className="emptyChart"><i /><i /><i /><i /></div><span className="sectionKicker">نتیجهٔ تحلیل</span><h2>تحلیل شما اینجا شکل می‌گیرد</h2><p>مشخصات ملک را وارد کنید تا بازهٔ قیمت و منطق پشت آن را ببینید.</p><div className="skeletonLines"><i /><i /><i /></div></div> : <>
        <div className="resultTop"><div><span className="sectionKicker">برآورد مدل</span><h2>{supported ? money(scenarioPrice) : "قابل قیمت‌گذاری نیست"}</h2><p>{supported ? "قیمت میانی سناریوی انتخاب‌شده" : "دادهٔ کافی برای انتشار عدد وجود ندارد"}</p></div><div className="resultActions"><Badge tone={supported ? "success" : "warning"}>اطمینان {percent(result.confidence_level)}</Badge><button className="printButton" type="button" onClick={() => window.print()}>چاپ گزارش</button>{result.valuation_id && <a className="printButton" href={`/api/backend/valuations/${result.valuation_id}/report`} download>دانلود گزارش JSON</a>}<button className="printButton" type="button" onClick={requestReview} disabled={reviewState === "sending"}>{reviewState === "sent" ? "درخواست کارشناس ثبت شد" : "درخواست کارشناس"}</button></div></div>
        {!supported && <div className="refusalBox"><strong>این ملک ارزش‌گذاری نشد</strong><ul>{result.refusal_reasons?.map((reason) => <li key={reason}>{reason}</li>)}</ul><small>{new Intl.NumberFormat("fa-IR").format(result.neighborhood_rows ?? 0)} معامله در این محله ثبت شده است.</small></div>}
        <div className="scenarioBox"><div className="subsectionHeading"><h3>سناریوی تصمیم</h3><span>برای مقایسه، مدل را دوباره آموزش نمی‌دهیم</span></div><div className="scenarioOptions"><button type="button" className={scenario === "base" ? "selected" : ""} onClick={() => setScenario("base")}>وضعیت فعلی</button><button type="button" className={scenario === "renovated" ? "selected" : ""} onClick={() => setScenario("renovated")}>بازسازی‌شده <small>+۶٪</small></button><button type="button" className={scenario === "quick_sale" ? "selected" : ""} onClick={() => setScenario("quick_sale")}>فروش سریع <small>−۶٪</small></button></div></div>
        <div className="marketContext"><div><span>قیمت هر متر</span><strong>{money(result.price_per_sqm)}</strong></div><div><span>محله</span><strong>{result.market_context.neighborhood}</strong></div><div><span>نمونهٔ مرجع</span><strong>{new Intl.NumberFormat("fa-IR").format(result.market_context.sample_size)} فایل</strong></div></div>
        <div className="transparency"><div className="subsectionHeading"><h3>دقت منتشرشدهٔ مدل</h3><span>{accuracy?.benchmark ?? "در حال محاسبه"}</span></div>{accuracy && accuracy.median_absolute_percentage_error !== null ? <div className="transparencyGrid"><div><span>خطای میانه</span><strong>{percent(accuracy.median_absolute_percentage_error)}</strong></div><div><span>داخل ۱۰٪</span><strong>{accuracy.within_10_percent !== null ? percent(accuracy.within_10_percent) : "—"}</strong></div><div><span>نمونهٔ بازآزمون</span><strong>{new Intl.NumberFormat("fa-IR").format(accuracy.sample_size)} معامله</strong></div></div> : <p className="transparencyNote">برای انتشار دقت، معاملات کافی ثبت نشده است. عدد ساختگی نمایش نمی‌دهیم.</p>}</div>
        <div className="trendSection"><div className="subsectionHeading"><h3>روند قیمت محله</h3><span>{trend?.change_percent != null ? `${trend.change_percent >= 0 ? "+" : "−"}${percent(Math.abs(trend.change_percent))} در بازه` : "دادهٔ کافی نیست"}</span></div>{trend && trend.points.length > 0 ? <div className="trendBars">{trend.points.slice(-6).map((point) => { const max = Math.max(...trend.points.map((item) => item.median_price_per_sqm)); return <div className="trendBar" key={point.month}><i style={{ height: `${Math.max(8, (point.median_price_per_sqm / max) * 100)}%` }} /><small>{point.month.slice(2)}</small></div>; })}</div> : <p className="transparencyNote">{trend?.source ?? "در حال بارگذاری…"}</p>}</div>
        <form className="outcomeForm" onSubmit={sendOutcome}><div><label htmlFor="reportedPrice">قیمت واقعی فروش (اختیاری)</label><small>با ثبت نتیجه، دقت مدل برای همین بازار سنجیده می‌شود.</small></div><input id="reportedPrice" type="number" min={1} inputMode="numeric" placeholder="مثلاً ۹۸۰۰۰۰۰۰۰۰" value={reportedPrice} onChange={(event) => setReportedPrice(event.target.value)} /><button type="submit" className="printButton">ثبت نتیجه</button></form>
        {outcomeMessage && <p className="transparencyNote">{outcomeMessage}</p>}
        <div className="priceRange"><span className="rangeTrack" /><span className="rangeDot" /><div><strong>{money(result.price_low)}</strong><small>کف بازه</small></div><div><strong>{money(result.price_high)}</strong><small>سقف بازه</small></div></div>
        <div className="analysisSection"><div className="subsectionHeading"><h3>چه چیزی قیمت را ساخته؟</h3><span>سهم ویژگی‌ها</span></div>{contributions.map(([key, value]) => <div className="factorRow" key={key}><span>{labels[key] ?? key}</span><Progress value={Math.abs(value) / maxContribution * 100} tone={value < 0 ? "coral" : "turquoise"} /><strong className={value < 0 ? "negativeValue" : ""}>{value >= 0 ? "+" : "−"}{money(Math.abs(value))}</strong></div>)}</div>
        <div className="comparablesSection"><div className="subsectionHeading"><h3>شبکهٔ فایل‌های تعدیل‌شده</h3><span>قیمت به تاریخ ارزش‌گذاری تعدیل شده است</span></div>{result.comparables.slice(0, 3).map((item, index) => <div className="gridRow" key={item.id}><div className="gridHead"><span className="comparableIndex">{new Intl.NumberFormat("fa-IR").format(index + 1)}</span><code>{item.id.slice(0, 12)}</code><b>{percent(item.similarity)} شباهت</b></div><div className="gridNumbers"><div><span>فروش</span><strong>{money(item.sold_price ?? null)}</strong><small>{item.sold_date ?? "—"}{item.months_ago != null ? ` · ${new Intl.NumberFormat("fa-IR").format(item.months_ago)} ماه پیش` : ""}</small></div><div><span>تعدیل زمان</span><strong>{item.time_adjustment_factor != null ? `×${item.time_adjustment_factor.toFixed(3)}` : "—"}</strong><small>شاخص بازار</small></div><div><span>تعدیل ویژگی‌ها</span><strong className={(item.grid_adjustment ?? 0) < 0 ? "negativeValue" : ""}>{item.grid_adjustment != null ? `${item.grid_adjustment >= 0 ? "+" : "−"}${money(Math.abs(item.grid_adjustment))}` : "—"}</strong><small>{(item.adjustments?.length ?? 0)} مورد</small></div><div><span>قیمت تعدیل‌شده</span><strong>{money(item.final_adjusted_price ?? null)}</strong><small>مبنای مقایسه</small></div></div>{(item.adjustments?.length ?? 0) > 0 && <div className="gridAdjustments">{item.adjustments?.slice(0, 4).map((adjustment) => <span key={adjustment.feature}>{labels[adjustment.feature] ?? adjustment.feature} <b className={adjustment.delta < 0 ? "negativeValue" : ""}>{adjustment.delta >= 0 ? "+" : "−"}{money(Math.abs(adjustment.delta))}</b></span>)}</div>}</div>)}</div>
        {result.confidence_factors && Object.keys(result.confidence_factors).length > 0 && <div className="transparency"><div className="subsectionHeading"><h3>اجزای امتیاز اطمینان</h3><span>هر جزء بین ۰ و ۱</span></div><div className="transparencyGrid">{Object.entries(result.confidence_factors).map(([key, value]) => <div key={key}><span>{confidenceLabels[key] ?? key}</span><strong>{percent(value)}</strong></div>)}</div></div>}
        {result.rental && <div className="rentalBox"><div className="subsectionHeading"><h3>برآورد اجاره و بازده</h3><span>مدل جداگانه روی آگهی‌های اجاره</span></div><div className="transparencyGrid"><div><span>اجارهٔ ماهانه</span><strong>{money(result.rental.monthly_rent)}</strong></div><div><span>اجارهٔ سالانه</span><strong>{money(result.rental.annual_rent)}</strong></div><div><span>بازده ناخالص</span><strong>{percent(result.rental.gross_yield)}</strong></div></div></div>}
        {result.imputed_features && result.imputed_features.length > 0 && <p className="transparencyNote">ویژگی‌های جای‌گذاری‌شده: {result.imputed_features.join("، ")}</p>}
        <small className="modelVersion">نسخه مدل: {result.model_version}</small>
      </>}
    </Card>
  </div>;
}
