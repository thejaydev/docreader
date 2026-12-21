import { toOverlapCharacters, toOverlapPercent } from "@/lib/format/overlap";

import type { SettingDefaults } from "../schemas";

export type SettingValues = SettingDefaults["defaults"];

export const FIELDS = [
  { name: "chunk_size", label: "Chunk size", whole: true, step: 50 },
  { name: "chunk_overlap", label: "Chunk overlap (%)", whole: true, step: 5 },
  { name: "top_k", label: "Chunks per question", whole: true, step: 1 },
  { name: "temperature", label: "Temperature", whole: false, step: 0.05 },
] as const;

export type FieldName = (typeof FIELDS)[number]["name"];
export type Values = Record<FieldName, string>;
export type Errors = Partial<Record<FieldName, string>>;

export function toValues(settings: SettingValues): Values {
  return {
    chunk_size: String(settings.chunk_size),
    chunk_overlap: String(toOverlapPercent(settings.chunk_overlap, settings.chunk_size)),
    top_k: String(settings.top_k),
    temperature: String(settings.temperature),
  };
}

/** The same rules the server applies, so mistakes show before a round trip. */
export function validate(values: Values, { limits }: SettingDefaults): Errors {
  const errors: Errors = {};
  for (const { name, whole } of FIELDS) {
    if (name === "chunk_overlap") continue;
    const value = values[name].trim() === "" ? Number.NaN : Number(values[name]);
    const { min, max } = limits[name];
    if (!(value >= min && value <= max) || (whole && !Number.isInteger(value))) {
      errors[name] =
        `Enter a ${whole ? "whole number" : "number"} from ${min.toString()} to ${max.toString()}.`;
    }
  }
  const percent = values.chunk_overlap.trim() === "" ? Number.NaN : Number(values.chunk_overlap);
  const mostPercent = limits.chunk_overlap.max_share_of_chunk_size * 100;
  if (!Number.isInteger(percent) || percent < 0 || percent > mostPercent) {
    errors.chunk_overlap = `Enter a whole number from 0 to ${mostPercent.toString()}.`;
  }
  return errors;
}

export function toSettings(values: Values, saved?: SettingValues): SettingValues {
  const chunkSize = Number(values.chunk_size);
  // Untouched values stay exactly as stored, even if the percentage shown was rounded.
  const untouched =
    saved?.chunk_size === chunkSize && values.chunk_overlap === toValues(saved).chunk_overlap;
  return {
    chunk_size: chunkSize,
    chunk_overlap: untouched
      ? saved.chunk_overlap
      : toOverlapCharacters(Number(values.chunk_overlap), chunkSize),
    top_k: Number(values.top_k),
    temperature: Number(values.temperature),
  };
}
