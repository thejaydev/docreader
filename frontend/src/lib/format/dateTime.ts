const FORMAT = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short" });

export function formatDateTime(value: string | null): string {
  return value === null ? "Never" : FORMAT.format(new Date(value));
}

const CLOCK = new Intl.DateTimeFormat("en-GB", { timeStyle: "medium" });

export function formatClock(epochMilliseconds: number): string {
  return CLOCK.format(new Date(epochMilliseconds));
}
