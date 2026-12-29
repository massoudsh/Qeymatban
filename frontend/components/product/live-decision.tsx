"use client";

import { useState, type FormEvent } from "react";
import { DecisionReadout, type DecisionResult } from "./decision-result";
import { Combobox } from "../ui/combobox";

const labels = { buy: "خرید", rent: "اجاره", price: "قیمت‌گذاری" } as const;
type Mode = keyof typeof labels;

export function LiveDecision() {
  const [mode, setMode] = useState<Mode>("buy");
  const [result, setResult] = useState<DecisionResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [parking, setParking] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    function numeric(key: string) {
      const digits = "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩";
      const raw = String(fields.get(key) ?? "").trim();
      if (!raw) return null;
      const normalized = raw.replace(/[۰-۹٠-٩]/g, digit => String(digits.indexOf(digit) % 10)).replace(/[,٬]/g, "").replace("٫", ".");
      if (!/^\d+(\.\d+)?$/.test(normalized)) throw new Error("لطفاً مبلغ، متراژ و سن بنا را به‌صورت عدد وارد کنید.");
      return Number(normalized);
    }
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const body = { mode, city: fields.get("city"), neighborhood: fields.get("neighborhood"), area: numeric("area"), age: numeric("age"), parking: parking ? parking === "yes" : null, offer: numeric("offer"), deposit: numeric("deposit") ?? 0 };
      if ((body.area ?? 0) < 10 || (body.area ?? 0) > 3000 || (body.age ?? 0) > 150 || (body.offer ?? 0) > 1e15 || body.deposit > 1e15) {
        throw new Error("متراژ باید بین ۱۰ تا ۳۰۰۰، سن بنا حداکثر ۱۵۰ و مبلغ در محدودهٔ مجاز باشد.");
      }
      let response: Response;
      try {
        response = await fetch("/api/backend/decisions", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal: AbortSignal.timeout(12000) });
      } catch {
        throw new Error("ارتباط با سرویس تحلیل برقرار نشد.");
      }
      if (!response.ok) throw new Error(response.status === 503 ? "فید تأییدشدهٔ بازار در دسترس نیست؛ دموی سایت همچنان قابل استفاده است." : response.status === 422 ? "ورودی‌ها را بررسی کنید؛ برای خرید و قیمت‌گذاری، مبلغ پیشنهادی باید مثبت یا خالی باشد." : "تحلیل بازار در دسترس نیست.");
      setResult(await response.json() as DecisionResult);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "تحلیل انجام نشد.");
    } finally {
      setBusy(false);
    }
  }

  return <section className="decisionLive" aria-labelledby="live-title">
    <header className="demoHeader"><span className="productEyebrow">موتور تصمیم‌یار</span><h2 id="live-title">تحلیل بازار برای ملک شما</h2><p>این بخش فقط از فیدهای واردشده استفاده می‌کند و اعداد دمو را جایگزین دادهٔ واقعی نمی‌کند.</p></header>
    <div className="demoGrid">
      <form className="decisionControls" onSubmit={submit}>
        <fieldset disabled={busy} className="liveFields">
          <legend className="productEyebrow">مشخصات تحلیل</legend>
          <div className="modeSwitch" role="group" aria-label="هدف تحلیل">{(Object.keys(labels) as Mode[]).map(key => <button key={key} type="button" aria-pressed={mode === key} onClick={() => { setMode(key); setResult(null); setError(""); }}>{labels[key]}</button>)}</div>
          <div className="decisionInputs">
            <label className="decisionField">شهر<input name="city" required maxLength={80} /></label>
            <label className="decisionField">محله<input name="neighborhood" required maxLength={80} /></label>
            <label className="decisionField">متراژ (مترمربع)<input name="area" inputMode="decimal" required maxLength={12} /></label>
            <label className="decisionField">سن بنا (اختیاری)<input name="age" inputMode="decimal" maxLength={8} /></label>
            <div className="decisionField">
              <Combobox
                label="پارکینگ"
                name="parking"
                value={parking}
                onChange={setParking}
                options={[
                  { value: "", label: "نامشخص" },
                  { value: "yes", label: "دارد" },
                  { value: "no", label: "ندارد" },
                ]}
              />
            </div>
            <label className="decisionField" key={mode}> {mode === "rent" ? "اجارهٔ ماهانه" : "قیمت پیشنهادی"} (تومان، اختیاری)<input name="offer" inputMode="decimal" maxLength={24} /></label>
            {mode === "rent" && <label className="decisionField">ودیعه (تومان، اختیاری)<input name="deposit" inputMode="decimal" maxLength={24} /></label>}
          </div>
          <button type="submit" className="productAction">{busy ? "در حال تحلیل…" : "تحلیل ملک"}</button>
        </fieldset>
        {error && <p role="alert">{error}</p>}
      </form>
      <div aria-live="polite" aria-busy={busy}>{result ? <DecisionReadout result={result} /> : <p className="decisionEmpty">پس از تحلیل، بازهٔ مرجع و شواهد پشت قیمت اینجا نمایش داده می‌شود.</p>}</div>
    </div>
  </section>;
}
