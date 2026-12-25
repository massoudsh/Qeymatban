import type { Metadata } from "next";
import Link from "next/link";
import { PropertyPlanner } from "../../components/product/property-planner";
import "../product.css";
import "./planner.css";

export const metadata: Metadata = {
  title: "مقایسه ملک و بودجه | قیمت‌بان",
  description: "هزینه‌های واقعی ورود، مخارج ماهانه و بودجهٔ خرید یا اجاره را برای چند ملک کنار هم ببینید.",
};

export default function ComparePage() {
  return <div className="productPage">
    <header className="productNav productWrap">
      <Link className="productBrand" href="/"><span aria-hidden="true">ق</span>قیمت‌بان</Link>
      <nav aria-label="ناوبری"><Link href="/#demo">دموی تعاملی</Link><Link href="/decision">تحلیل بازار</Link></nav>
    </header>
    <main className="productWrap planner">
      <header className="plannerHero"><span className="productEyebrow"><i /> دفتر مقایسهٔ ملک</span>
        <h1>انتخاب ملک، با حساب روشن</h1>
        <p>تا سه گزینه را کنار هم بگذارید و ببینید برای هرکدام چقدر پول لازم دارید و بعد از قرارداد چه هزینه‌ای می‌ماند.</p>
      </header>
      <PropertyPlanner />
    </main>
  </div>;
}
