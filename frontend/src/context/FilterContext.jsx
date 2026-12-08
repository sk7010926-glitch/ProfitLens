import { createContext, useCallback, useContext, useState } from "react";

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

  return (
    <FilterContext.Provider
      value={{
        filters,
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
