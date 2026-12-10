import { createContext, useCallback, useContext, useMemo, useState } from "react";

export const DEFAULT_FILTER_STATE = Object.freeze({
  date_from: null,
  date_to: null,
  regions: [],
  states: [],
  categories: [],
  sub_categories: [],
  segments: [],
  ship_modes: [],
  discount_min: 0.0,
  discount_max: 1.0,
  profit_sign: "all",
  duplicate_mode: "include",
});

export function countActiveFilters(f) {
  if (!f) return 0;
  let count = 0;
  if (f.date_from) count += 1;
  if (f.date_to) count += 1;
  if (f.regions?.length) count += f.regions.length;
  if (f.states?.length) count += f.states.length;
  if (f.categories?.length) count += f.categories.length;
  if (f.sub_categories?.length) count += f.sub_categories.length;
  if (f.segments?.length) count += f.segments.length;
  if (f.ship_modes?.length) count += f.ship_modes.length;
  if ((f.discount_min ?? 0) > 0) count += 1;
  if ((f.discount_max ?? 1) < 1) count += 1;
  if (f.profit_sign && f.profit_sign !== "all") count += 1;
  if (f.duplicate_mode === "exclude") count += 1;
  return count;
}

const FilterContext = createContext(null);

export function FilterProvider({ children }) {
  const [filters, setFilters] = useState(() => ({ ...DEFAULT_FILTER_STATE }));

  const setDuplicateMode = useCallback((mode) => {
    const normalized = mode === "exclude" ? "exclude" : "include";
    setFilters((prev) =>
      prev.duplicate_mode === normalized ? prev : { ...prev, duplicate_mode: normalized }
    );
  }, []);

  const updateFilters = useCallback((patch) => {
    setFilters((prev) => ({ ...prev, ...patch }));
  }, []);

  const resetFilters = useCallback(() => {
    setFilters({ ...DEFAULT_FILTER_STATE });
  }, []);

  const activeFilterCount = useMemo(() => countActiveFilters(filters), [filters]);

  return (
    <FilterContext.Provider
      value={{
        filters,
        activeFilterCount,
        duplicateMode: filters.duplicate_mode,
        setDuplicateMode,
        updateFilters,
        resetFilters,
      }}
    >
      {children}
    </FilterContext.Provider>
  );
}

export function useFilters() {
  const ctx = useContext(FilterContext);
  if (!ctx) {
    throw new Error("useFilters must be used inside FilterProvider");
  }
  return ctx;
}
