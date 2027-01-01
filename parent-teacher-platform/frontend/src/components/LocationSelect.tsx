import type { SubCity } from "../types";
import { Field } from "./ui";

export default function LocationSelect({ cities, cityId, hoodId, onChange, optional }: {
  cities: SubCity[]; cityId: number | ""; hoodId: number | ""; optional?: boolean;
  onChange: (city: number | "", hood: number | "") => void;
}) {
  const hoods = cities.find((c) => c.id === cityId)?.neighborhoods ?? [];
  const num = (v: string) => (v ? Number(v) : "");
  return (
    <>
      <Field label="Sub-city (Kifle Ketema)">
        <select className="field" required={!optional} value={cityId} onChange={(e) => onChange(num(e.target.value), "")}>
          <option value="">{optional ? "All sub-cities" : "Choose a sub-city"}</option>
          {cities.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
      </Field>
      <Field label="Neighborhood">
        <select className="field" required={!optional} disabled={!cityId} value={hoodId} onChange={(e) => onChange(cityId, num(e.target.value))}>
          <option value="">{cityId ? (optional ? "All neighborhoods" : "Choose a neighborhood") : "Choose a sub-city first"}</option>
          {hoods.map((h) => <option key={h.id} value={h.id}>{h.name}</option>)}
        </select>
      </Field>
    </>
  );
}
