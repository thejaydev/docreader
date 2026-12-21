/** Screens show overlap as a share of the chunk; the server stores characters. */
export function toOverlapPercent(characters: number, chunkSize: number): number {
  return Math.round((characters / chunkSize) * 100);
}

export function toOverlapCharacters(percent: number, chunkSize: number): number {
  return Math.floor((chunkSize * percent) / 100);
}
