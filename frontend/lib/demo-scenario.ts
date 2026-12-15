export type Preset = "example" | "below" | "within" | "above";
export type PriceRange = { low: number; mid: number; high: number };

export function scenarioOffer(range: PriceRange, example: number, preset: Preset, step: number) {
  if (preset === "example") return example;
  if (preset === "within") return range.mid;
  return preset === "below"
    ? Math.max(0, Math.floor(range.low * 0.94 / step) * step)
    : Math.ceil(range.high * 1.06 / step) * step;
}

export function offerPosition(range: PriceRange, offer: number) {
  return offer < range.low ? "below" : offer > range.high ? "above" : "within";
}

export function chartPositions({ low, mid, high }: PriceRange, offer: number | null) {
  const min = Math.min(low, offer ?? low);
  const max = Math.max(high, offer ?? high);
  const padding = Math.max((max - min) * 0.14, 1);
  const position = (value: number) => 100 * (value - min + padding) / (max - min + 2 * padding);
  return { low: position(low), mid: position(mid), high: position(high), offer: offer === null ? null : position(offer) };
}
