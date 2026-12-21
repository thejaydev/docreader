import { useQuery } from "@tanstack/react-query";
import { z } from "zod";

import { apiRequest } from "@/lib/api/client";
import { strategySchema } from "@/lib/strategy";

const availableSchema = z.object({ strategies: z.array(strategySchema) });

/** The strategies the server has built; it refuses the rest. */
export function useStrategies() {
  return useQuery({
    queryKey: ["strategies"],
    queryFn: ({ signal }) => apiRequest("/settings/defaults", availableSchema, { signal }),
    select: (data) => data.strategies,
    staleTime: Infinity,
  });
}
