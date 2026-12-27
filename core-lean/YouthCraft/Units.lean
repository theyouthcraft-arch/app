import YouthCraft.Types
/-!
# UCUM unit conversion

A unit is convertible for a metric iff it appears in the metric's conversion table.
`convert` demands a proof of `ConvertibleUnit`, so it cannot be called for a
non-convertible unit; `normalize` is the total, `Option`-returning variant used at runtime.
-/
namespace YouthCraft

/-- Integer division rounding half away from zero (divisor assumed positive).
Mirrors `round_div` in `reference.py`; both numerators below are non-negative, so
Lean's `Int` division coincides with Python's floor division. -/
def roundDiv (a b : Int) : Int :=
  if a ≥ 0 then (2 * a + b) / (2 * b) else -((-2 * a + b) / (2 * b))

def applyFactor (c : UnitConv) (value : Int) : Int :=
  roundDiv (value * c.mantissa) ((10 : Int) ^ c.exponent)

/-- First spec in the catalog with this id (same as Python `find_spec`). -/
def findSpec (catalog : List MetricSpec) (metricId : String) : Option MetricSpec :=
  catalog.find? (fun s => s.id == metricId)

/-- First conversion row for this unit. -/
def findConv (s : MetricSpec) (u : String) : Option UnitConv :=
  s.conversions.find? (fun c => c.unit == u)

/-- `u` is convertible to the canonical unit of `m`. -/
def ConvertibleUnit (m : MetricSpec) (u : String) : Prop :=
  ∃ c ∈ m.conversions, c.unit = u

theorem findConv_isSome_iff (m : MetricSpec) (u : String) :
    (findConv m u).isSome ↔ ConvertibleUnit m u := by
  unfold findConv ConvertibleUnit
  rw [List.find?_isSome]
  simp

instance (m : MetricSpec) (u : String) : Decidable (ConvertibleUnit m u) :=
  decidable_of_iff _ (findConv_isSome_iff m u)

/-- Type-safe conversion: requires a proof that the unit is convertible. -/
def convert (m : MetricSpec) (u : String) (h : ConvertibleUnit m u) (value : Int) : Int :=
  match hc : findConv m u with
  | some c => applyFactor c value
  | none => absurd ((findConv_isSome_iff m u).2 h) (by simp [hc])

/-- Runtime normalization: `none` iff the unit is not in the conversion table. -/
def normalize (m : MetricSpec) (u : String) (value : Int) : Option Int :=
  (findConv m u).map (fun c => applyFactor c value)

theorem normalize_none_iff (m : MetricSpec) (u : String) (value : Int) :
    normalize m u value = none ↔ ¬ ConvertibleUnit m u := by
  rw [← findConv_isSome_iff]
  unfold normalize
  cases findConv m u <;> simp

theorem normalize_eq_convert (m : MetricSpec) (u : String) (value : Int)
    (h : ConvertibleUnit m u) : normalize m u value = some (convert m u h value) := by
  unfold normalize convert
  split
  · rename_i c hc; simp [hc]
  · rename_i hc; exact absurd ((findConv_isSome_iff m u).2 h) (by simp [hc])

theorem convertible_of_normalize_some {m : MetricSpec} {u : String} {value v : Int}
    (h : normalize m u value = some v) : ConvertibleUnit m u := by
  by_cases hc : ConvertibleUnit m u
  · exact hc
  · rw [(normalize_none_iff m u value).2 hc] at h; cases h

/-- Catalog-level normalization (the `normalize` op). -/
def normalizeOne (catalog : List MetricSpec) (metricId unit : String) (value : Int) :
    NormalizeResult :=
  match findSpec catalog metricId with
  | none => ⟨false, none, none, some "unknown_metric"⟩
  | some s =>
    match normalize s unit value with
    | some v => ⟨true, some v, some s.canonicalUnit, none⟩
    | none => ⟨false, none, none, some "unit_not_convertible"⟩

end YouthCraft
