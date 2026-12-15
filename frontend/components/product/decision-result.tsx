export type DecisionResult = {
  supported: boolean; action: string; low: number | null; mid: number | null; high: number | null;
  offer: number | null; gap: number | null; comparable_count: number; contract_count: number;
  rent_rate: number | null; as_of: string;
  sources: { provider: string; kind: string; count: number; weight: number; cases: number; error: number | null; observed: string; reference: string }[];
  context: { provider: string; kind: string; change: number; observed: string; reference: string; scope: string }[];
};

export const integer = new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 0 });
const compact = new Intl.NumberFormat("fa-IR", { notation: "compact", maximumFractionDigits: 2 });
const percent = new Intl.NumberFormat("fa-IR", { style: "percent", maximumFractionDigits: 1 });
const roles: Record<string, string> = { contract: "معامله قطعی", broker: "گزارش مشاور", community: "گزارش محلی", listing: "قیمت پیشنهادی" };
const actions: Record<string, string> = { above: "پیشنهاد بالاتر از بازه است", below: "پیشنهاد پایین‌تر از بازه است", within: "پیشنهاد در بازه است", reference: "بازهٔ مرجع قیمت‌گذاری", insufficient: "شواهد کافی برای اعلام قیمت نداریم" };

export function DecisionReadout({ result, demo = false }: { result: DecisionResult; demo?: boolean }) {
  return <section className="decisionReadout" aria-label="نتیجه تحلیل">
    <div className="readoutHeading"><span className="productEyebrow">خروجی تحلیل</span><span className="resultTag">{demo ? "دادهٔ ساختگی" : "فید تأییدشده"}</span></div>
    <h3>{actions[result.action]}</h3>
    {result.mid !== null && result.low !== null && result.high !== null ? <>
      <p className="decisionPrice">{compact.format(result.mid)} <small>تومان{result.rent_rate !== null ? " معادل ماهانه" : ""}</small></p>
      <div className="decisionRange" aria-hidden="true"><i /></div>
      <div className="decisionBounds"><span>کف: {compact.format(result.low)}</span><span>سقف: {compact.format(result.high)}</span></div>
      {result.gap !== null && result.offer !== null && <p className="resultNote">پیشنهاد: {compact.format(result.offer)} تومان · {percent.format(Math.abs(result.gap))} {result.gap < 0 ? "کمتر از میانه" : result.gap > 0 ? "بیشتر از میانه" : "اختلاف با میانه"}</p>}
    </> : <p className="resultNote">برای نمایش بازه دست‌کم سه قرارداد قطعی با شباهت و تازگی کافی لازم است. قیمت آگهی جای معاملهٔ قطعی را نمی‌گیرد.</p>}
    {result.rent_rate !== null && <p className="resultNote">معادل ماهانه = اجاره + {percent.format(result.rent_rate)} ودیعه. این نرخ فرض تحلیل است، نه نرخ رسمی.</p>}
    <p className="resultNote">{integer.format(result.comparable_count)} نمونهٔ مشابه · {integer.format(result.contract_count)} قرارداد قطعی</p>
    {(result.sources.length > 0 || result.context.length > 0) && <details className="decisionEvidence">
      <summary>منابع و وزن اثرگذاری</summary>
      {result.sources.map(source => <div className="sourceLine" key={`${source.provider}-${source.kind}`}>
        <div><strong>{source.provider}</strong><small>{roles[source.kind]} · {integer.format(source.count)} نمونه · {source.reference} · <bdi>{source.observed}</bdi></small>
          <small>{source.cases ? `${integer.format(source.cases)} نتیجهٔ تأییدشده · خطای میانه ${percent.format(source.error ?? 0)}${source.cases < 8 ? " · هنوز بدون کالیبراسیون" : ""}` : "وزن اولیه؛ هنوز بدون شواهد کالیبراسیون"}</small></div>
        <b>{result.supported ? percent.format(source.weight) : "—"}</b>
      </div>)}
      {result.context.length > 0 && <p className="resultNote">شاخص‌های زمینه‌ای؛ بدون وزن مستقیم در قیمت واحد</p>}
      {result.context.map(source => <div className="sourceLine" key={`${source.provider}-${source.scope}`}>
        <div><strong>{source.provider}</strong><small>{source.scope === "city" ? "شهر" : "محله"} · {source.reference} · <bdi>{source.observed}</bdi></small></div><b>{percent.format(source.change)}</b>
      </div>)}
    </details>}
  </section>;
}
