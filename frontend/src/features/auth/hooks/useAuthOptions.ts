import { useQuery } from "@tanstack/react-query";

import { getAuthOptions } from "../api";

const OPTIONS_STALE_MS = 5 * 60_000;

export function useAuthOptions() {
  return useQuery({
    queryKey: ["auth", "options"],
    queryFn: ({ signal }) => getAuthOptions(signal),
    staleTime: OPTIONS_STALE_MS,
  });
}
