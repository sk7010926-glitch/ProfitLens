import { useId, useState } from "react";
import { Badge, Button, Card } from "../ui/index.js";
import { useFilters } from "../../context/FilterContext.jsx";
import { formatNumber } from "../../utils/formatters.js";

function toggleArrayItem(arr, val) {
  return arr.includes(val) ? arr.filter((item) => item !== val) : [...arr, val];
}

function MultiCheckboxMenu({ label, options, selected, onToggle, onClear, disabled }) {
  const [search, setSearch] = useState("");
  const visible = search.trim()
    ? options.filter((opt) => opt.toLowerCase().includes(search.trim().toLowerCase()))
    : options;

  return (
    <details className="pl-filter-dropdown">
      <summary className="pl-filter-summary">
        <span>{label}</span>
        <Badge tone={selected.length > 0 ? "info" : "neutral"}>
          {selected.length > 0 ? `${selected.length} selected` : `All (${options.length})`}
        </Badge>
      </summary>
      <div className="pl-filter-dropdown-menu">
        <div className="pl-row-between" style={{ marginBottom: 6 }}>
          <input
            type="search"
            className="pl-input"
            style={{ padding: "5px 8px", fontSize: 12 }}
            placeholder={`Search ${label.toLowerCase()}...`}
            aria-label={`Search ${label}`}
            value={search}
            disabled={disabled}
            onChange={(e) => setSearch(e.target.value)}
          />
          {selected.length > 0 && (
            <Button size="sm" variant="ghost" disabled={disabled} onClick={onClear}>
              Clear
            </Button>
          )}
        </div>
        <div className="pl-filter-checkbox-list">
          {visible.length === 0 ? (
            <span className="pl-small pl-muted">No matching options.</span>
          ) : (
            visible.map((opt) => (
              <label key={opt} className="pl-filter-check-item">
                <input
                  type="checkbox"
                  checked={selected.includes(opt)}
                  disabled={disabled}
                  onChange={() => onToggle(opt)}
                />
                <span>{opt}</span>
              </label>
            ))
          )}
        </div>
      </div>
    </details>
  );
}

export default function GlobalFilterBar({
  filterBounds,
  rowCount = null,
  disabled = false,
  defaultExpanded = true,
}) {
  const { filters, activeFilterCount, updateFilters, resetFilters } = useFilters();
  const [expanded, setExpanded] = useState(() =>
    typeof window !== "undefined" && window.innerWidth < 768 ? false : defaultExpanded
  );
  const baseId = useId();

  const bounds = filterBounds || {};
  const regions = bounds.regions || [];
  const categories = bounds.categories || [];
  const segments = bounds.segments || [];
  const shipModes = bounds.ship_modes || [];
  const subCategories = bounds.sub_categories || [];
  const states = bounds.states || [];

  const discMinPct = Math.round((filters.discount_min ?? 0) * 100);
  const discMaxPct = Math.round((filters.discount_max ?? 1) * 100);

  function handleDateFromChange(value) {
    const nextFrom = value || null;
    if (nextFrom && filters.date_to && nextFrom > filters.date_to) {
      updateFilters({ date_from: nextFrom, date_to: nextFrom });
    } else {
      updateFilters({ date_from: nextFrom });
    }
  }

  function handleDateToChange(value) {
    const nextTo = value || null;
    if (nextTo && filters.date_from && nextTo < filters.date_from) {
      updateFilters({ date_from: nextTo, date_to: nextTo });
    } else {
      updateFilters({ date_to: nextTo });
    }
  }

  function handleDiscountMinChange(rawVal) {
    const pct = rawVal === "" ? 0 : Math.min(100, Math.max(0, Number(rawVal) || 0));
    const decimal = Number((pct / 100).toFixed(4));
    updateFilters({
      discount_min: decimal,
      discount_max: Math.max(decimal, filters.discount_max ?? 1),
    });
  }

  function handleDiscountMaxChange(rawVal) {
    const pct = rawVal === "" ? 100 : Math.min(100, Math.max(0, Number(rawVal) || 0));
    const decimal = Number((pct / 100).toFixed(4));
    updateFilters({
      discount_min: Math.min(filters.discount_min ?? 0, decimal),
      discount_max: decimal,
    });
  }

  const activeChips = [];
  if (filters.date_from || filters.date_to) {
    activeChips.push({
      key: "dates",
      label: `Order Date: ${filters.date_from || bounds.date_min || "Start"} → ${
        filters.date_to || bounds.date_max || "End"
      }`,
      onRemove: () => updateFilters({ date_from: null, date_to: null }),
    });
  }
  filters.regions.forEach((r) =>
    activeChips.push({
      key: `reg-${r}`,
      label: `Region: ${r}`,
      onRemove: () => updateFilters({ regions: filters.regions.filter((x) => x !== r) }),
    })
  );
  filters.states.forEach((s) =>
    activeChips.push({
      key: `st-${s}`,
      label: `State: ${s}`,
      onRemove: () => updateFilters({ states: filters.states.filter((x) => x !== s) }),
    })
  );
  filters.categories.forEach((c) =>
    activeChips.push({
      key: `cat-${c}`,
      label: `Category: ${c}`,
      onRemove: () => updateFilters({ categories: filters.categories.filter((x) => x !== c) }),
    })
  );
  filters.sub_categories.forEach((sc) =>
    activeChips.push({
      key: `sub-${sc}`,
      label: `Sub-Category: ${sc}`,
      onRemove: () =>
        updateFilters({ sub_categories: filters.sub_categories.filter((x) => x !== sc) }),
    })
  );
  filters.segments.forEach((seg) =>
    activeChips.push({
      key: `seg-${seg}`,
      label: `Segment: ${seg}`,
      onRemove: () => updateFilters({ segments: filters.segments.filter((x) => x !== seg) }),
    })
  );
  filters.ship_modes.forEach((sm) =>
    activeChips.push({
      key: `sm-${sm}`,
      label: `Ship Mode: ${sm}`,
      onRemove: () => updateFilters({ ship_modes: filters.ship_modes.filter((x) => x !== sm) }),
    })
  );
  if (discMinPct > 0 || discMaxPct < 100) {
    activeChips.push({
      key: "disc",
      label: `Discount: ${discMinPct}% – ${discMaxPct}%`,
      onRemove: () => updateFilters({ discount_min: 0.0, discount_max: 1.0 }),
    });
  }
  if (filters.profit_sign !== "all") {
    activeChips.push({
      key: "psign",
      label: `Profit Sign: ${filters.profit_sign.replace("_", " ")}`,
      onRemove: () => updateFilters({ profit_sign: "all" }),
    });
  }
  if (filters.duplicate_mode === "exclude") {
    activeChips.push({
      key: "dup",
      label: "Duplicates: Excluded",
      onRemove: () => updateFilters({ duplicate_mode: "include" }),
    });
  }

  return (
    <Card
      className="no-print pl-filter-card"
      title="Unified Analytics Filters"
      subtitle={
        rowCount !== null
          ? `${formatNumber(rowCount)} matching order lines across dashboard, matrix, inspector & exports`
          : "Synchronized across Dashboard, Profitability Matrix, Inspector & Filtered Exports"
      }
      headerRight={
        <div className="pl-row-wrap">
          <Badge tone={activeFilterCount > 0 ? "info" : "neutral"}>
            {activeFilterCount} Active {activeFilterCount === 1 ? "Filter" : "Filters"}
          </Badge>
          <Button
            variant="secondary"
            size="sm"
            disabled={disabled || activeFilterCount === 0}
            onClick={resetFilters}
          >
            Reset Filters
          </Button>
          <Button
            variant="ghost"
            size="sm"
            aria-expanded={expanded}
            aria-controls={`${baseId}-body`}
            onClick={() => setExpanded((prev) => !prev)}
          >
            {expanded ? "Hide Filters" : "Show Filters"}
          </Button>
        </div>
      }
    >
      <div id={`${baseId}-body`}>
        {expanded && (
          <div className="pl-stack-md">
            <div className="pl-filter-grid">
              <div className="pl-field">
                <label className="pl-label" htmlFor={`${baseId}-date-from`}>
                  Order Date From
                </label>
                <input
                  id={`${baseId}-date-from`}
                  type="date"
                  className="pl-input"
                  value={filters.date_from || ""}
                  min={bounds.date_min || undefined}
                  max={filters.date_to || bounds.date_max || undefined}
                  disabled={disabled}
                  onChange={(e) => handleDateFromChange(e.target.value)}
                />
              </div>

              <div className="pl-field">
                <label className="pl-label" htmlFor={`${baseId}-date-to`}>
                  Order Date To
                </label>
                <input
                  id={`${baseId}-date-to`}
                  type="date"
                  className="pl-input"
                  value={filters.date_to || ""}
                  min={filters.date_from || bounds.date_min || undefined}
                  max={bounds.date_max || undefined}
                  disabled={disabled}
                  onChange={(e) => handleDateToChange(e.target.value)}
                />
              </div>

              <div className="pl-field">
                <label className="pl-label" htmlFor={`${baseId}-disc-min`}>
                  Min Discount (%)
                </label>
                <input
                  id={`${baseId}-disc-min`}
                  type="number"
                  className="pl-input tabular-nums"
                  min={0}
                  max={100}
                  step={5}
                  value={discMinPct}
                  disabled={disabled}
                  onChange={(e) => handleDiscountMinChange(e.target.value)}
                />
              </div>

              <div className="pl-field">
                <label className="pl-label" htmlFor={`${baseId}-disc-max`}>
                  Max Discount (%)
                </label>
                <input
                  id={`${baseId}-disc-max`}
                  type="number"
                  className="pl-input tabular-nums"
                  min={0}
                  max={100}
                  step={5}
                  value={discMaxPct}
                  disabled={disabled}
                  onChange={(e) => handleDiscountMaxChange(e.target.value)}
                />
              </div>

              <div className="pl-field">
                <label className="pl-label" htmlFor={`${baseId}-profit-sign`}>
                  Profit Sign
                </label>
                <select
                  id={`${baseId}-profit-sign`}
                  className="pl-select"
                  value={filters.profit_sign}
                  disabled={disabled}
                  onChange={(e) => updateFilters({ profit_sign: e.target.value })}
                >
                  <option value="all">All Order Lines</option>
                  <option value="profitable">Profitable Only (&gt; 0)</option>
                  <option value="break_even">Break-Even Only (= 0)</option>
                  <option value="loss_making">Loss-Making Only (&lt; 0)</option>
                </select>
              </div>

              <div className="pl-field">
                <label className="pl-label" htmlFor={`${baseId}-dup-mode`}>
                  Duplicate Mode
                </label>
                <select
                  id={`${baseId}-dup-mode`}
                  className="pl-select"
                  value={filters.duplicate_mode}
                  disabled={disabled}
                  onChange={(e) => updateFilters({ duplicate_mode: e.target.value })}
                >
                  <option value="include">Include Duplicates</option>
                  <option value="exclude">Exclude Duplicates</option>
                </select>
              </div>
            </div>

            <div className="pl-filter-chips-grid">
              {regions.length > 0 && (
                <div className="pl-stack-sm">
                  <span className="pl-label">Region</span>
                  <div className="pl-chip-list">
                    {regions.map((region) => {
                      const active = filters.regions.includes(region);
                      return (
                        <button
                          key={region}
                          type="button"
                          className={`pl-chip-btn ${active ? "active" : ""}`}
                          aria-pressed={active}
                          disabled={disabled}
                          onClick={() =>
                            updateFilters({ regions: toggleArrayItem(filters.regions, region) })
                          }
                        >
                          {region}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              {categories.length > 0 && (
                <div className="pl-stack-sm">
                  <span className="pl-label">Category</span>
                  <div className="pl-chip-list">
                    {categories.map((cat) => {
                      const active = filters.categories.includes(cat);
                      return (
                        <button
                          key={cat}
                          type="button"
                          className={`pl-chip-btn ${active ? "active" : ""}`}
                          aria-pressed={active}
                          disabled={disabled}
                          onClick={() =>
                            updateFilters({ categories: toggleArrayItem(filters.categories, cat) })
                          }
                        >
                          {cat}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              {segments.length > 0 && (
                <div className="pl-stack-sm">
                  <span className="pl-label">Customer Segment</span>
                  <div className="pl-chip-list">
                    {segments.map((seg) => {
                      const active = filters.segments.includes(seg);
                      return (
                        <button
                          key={seg}
                          type="button"
                          className={`pl-chip-btn ${active ? "active" : ""}`}
                          aria-pressed={active}
                          disabled={disabled}
                          onClick={() =>
                            updateFilters({ segments: toggleArrayItem(filters.segments, seg) })
                          }
                        >
                          {seg}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              {shipModes.length > 0 && (
                <div className="pl-stack-sm">
                  <span className="pl-label">Ship Mode</span>
                  <div className="pl-chip-list">
                    {shipModes.map((mode) => {
                      const active = filters.ship_modes.includes(mode);
                      return (
                        <button
                          key={mode}
                          type="button"
                          className={`pl-chip-btn ${active ? "active" : ""}`}
                          aria-pressed={active}
                          disabled={disabled}
                          onClick={() =>
                            updateFilters({
                              ship_modes: toggleArrayItem(filters.ship_modes, mode),
                            })
                          }
                        >
                          {mode}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>

            {(subCategories.length > 0 || states.length > 0) && (
              <div className="pl-grid-2">
                {subCategories.length > 0 && (
                  <MultiCheckboxMenu
                    label="Sub-Category"
                    options={subCategories}
                    selected={filters.sub_categories}
                    disabled={disabled}
                    onToggle={(val) =>
                      updateFilters({
                        sub_categories: toggleArrayItem(filters.sub_categories, val),
                      })
                    }
                    onClear={() => updateFilters({ sub_categories: [] })}
                  />
                )}

                {states.length > 0 && (
                  <MultiCheckboxMenu
                    label="State"
                    options={states}
                    selected={filters.states}
                    disabled={disabled}
                    onToggle={(val) =>
                      updateFilters({ states: toggleArrayItem(filters.states, val) })
                    }
                    onClear={() => updateFilters({ states: [] })}
                  />
                )}
              </div>
            )}
          </div>
        )}

        {activeChips.length > 0 && (
          <div
            className="pl-chip-list"
            style={{ marginTop: expanded ? 12 : 0 }}
            aria-label="Active filter pills"
          >
            {activeChips.map((chip) => (
              <button
                key={chip.key}
                type="button"
                className="pl-chip-btn active"
                disabled={disabled}
                onClick={chip.onRemove}
                title={`Remove ${chip.label}`}
              >
                <span>{chip.label}</span>
                <span aria-hidden="true">×</span>
              </button>
            ))}
          </div>
        )}
      </div>
    </Card>
  );
}
