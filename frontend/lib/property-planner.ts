export const MAX_OPTIONS = 3;
export const MAX_AMOUNT = 1_000_000;
export type Mode = "buy" | "rent";
export type Property = {
  name: string; area: number; price: number; upfront: number; monthly: number; deposit: number; demo: boolean;
};
export type Budget = { cash: number; monthly: number; depositRate: number };
export type Planner = { options: Property[]; budget: Budget };

export const blankProperty = (): Property => ({ name: "", area: 0, price: 0, upfront: 0, monthly: 0, deposit: 0, demo: false });
export const emptyPlanner = (): Planner => ({ options: [blankProperty()], budget: { cash: 0, monthly: 0, depositRate: 3 } });

// Monetary inputs are in millions of toman throughout this module.
export function costs(option: Property, mode: Mode, depositRate: number) {
  const entry = option.upfront + (mode === "buy" ? option.price : option.deposit);
  const monthly = mode === "buy" ? option.monthly : option.price + option.monthly;
  return {
    entry,
    monthly,
    equivalent: mode === "rent" ? monthly + option.deposit * depositRate / 100 : null,
    firstYear: entry + monthly * 12,
    perMetre: option.area > 0 ? option.price / option.area : null,
  };
}

export function isReady(option: Property, mode: Mode) {
  return option.price > 0 || (mode === "rent" && option.deposit > 0);
}

export function headroom(limit: number, cost: number) {
  return limit > 0 ? limit - cost : null;
}

export function parseNumber(raw: string, max: number): number | null {
  const text = raw.trim().replace(/[۰-۹٠-٩]/g, digit => String(digit.charCodeAt(0) % 16)).replace("٫", ".").replace(/^[.]/, "0.");
  if (!text) return 0;
  if (!/^\d+(?:\.\d{0,3})?$/.test(text)) return null;
  const number = Number(text);
  return number <= max ? number : null;
}

export function restorePlanner(raw: string | null): Planner {
  if (!raw) return emptyPlanner();
  let parsed;
  try { parsed = JSON.parse(raw); } catch { return emptyPlanner(); }
  if (!parsed || parsed.version !== 1 || !Array.isArray(parsed.options)) return emptyPlanner();
  const bounded = (value: unknown, max = MAX_AMOUNT) => typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= max ? value : 0;
  const options = parsed.options.slice(0, MAX_OPTIONS).map((value: Partial<Property> | null): Property => ({
    name: typeof value?.name === "string" ? value.name.slice(0, 60) : "",
    area: bounded(value?.area, 100_000), price: bounded(value?.price), upfront: bounded(value?.upfront),
    monthly: bounded(value?.monthly), deposit: bounded(value?.deposit), demo: value?.demo === true,
  }));
  return {
    options: options.length ? options : [blankProperty()],
    budget: { cash: bounded(parsed.budget?.cash), monthly: bounded(parsed.budget?.monthly), depositRate: bounded(parsed.budget?.depositRate ?? 3, 100) },
  };
}
