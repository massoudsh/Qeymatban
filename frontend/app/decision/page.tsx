import Link from "next/link";
import { LiveDecision } from "../../components/product/live-decision";
import "../product.css";

export default function DecisionPage() {
  return <div className="productPage">
    <header className="productNav productWrap"><Link className="productBrand" href="/">قیمت‌بان</Link><nav aria-label="ناوبری"><Link href="/compare">مقایسهٔ ملک</Link><Link href="/office">پنل دفتر</Link><Link href="/#demo">دموی تعاملی</Link></nav></header>
    <main className="productWrap"><LiveDecision /></main>
  </div>;
}
