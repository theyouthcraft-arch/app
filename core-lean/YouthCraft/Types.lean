/-!
# YouthCraft core types

All numeric quantities are integers. Biomarker values are *micro units*
(value × 10^6); timestamps are Unix seconds. A conversion factor is
`mantissa / 10^exponent`.
-/
namespace YouthCraft

/-- Clinical review status of an observation. Only `approved` observations may be scored. -/
inductive ReviewStatus where
  | approved
  | pending
  | rejected
  /-- Any other status string (treated exactly like a non-approved status). -/
  | other (s : String)
  deriving Repr, DecidableEq, Inhabited

def ReviewStatus.ofString : String → ReviewStatus
  | "approved" => .approved
  | "pending" => .pending
  | "rejected" => .rejected
  | s => .other s

/-- A closed interval with optional bounds (`none` = unbounded on that side). -/
structure Range where
  lo : Option Int
  hi : Option Int
  deriving Repr, DecidableEq, Inhabited

/-- One row of a metric's UCUM conversion table: `canonical = value * mantissa / 10^exponent`. -/
structure UnitConv where
  unit : String
  mantissa : Int
  exponent : Nat
  deriving Repr, DecidableEq, Inhabited

/-- Engine-side biomarker specification (see `Biomarker.to_engine` in the backend). -/
structure MetricSpec where
  id : String
  domain : String
  canonicalUnit : String
  conversions : List UnitConv
  optimal : Range
  reference : Range
  critical : Range
  validityDays : Int
  weight : Int
  diagnosticOnly : Bool
  deriving Repr, Inhabited

/-- A raw, not-yet-normalized observation. -/
structure Observation where
  id : String
  metricId : String
  unit : String
  value : Int
  effectiveAt : Option Int
  reviewStatus : ReviewStatus
  deriving Repr, Inhabited

/-- Classification of a normalized value against a metric spec. -/
inductive Status where
  | optimal
  | suboptimal
  | outOfRange
  | critical
  deriving Repr, DecidableEq, Inhabited

def Status.toString : Status → String
  | .optimal => "optimal"
  | .suboptimal => "suboptimal"
  | .outOfRange => "out_of_range"
  | .critical => "critical"

/-- Which critical threshold was crossed. -/
inductive Side where
  | low
  | high
  deriving Repr, DecidableEq, Inhabited

def Side.toString : Side → String
  | .low => "low"
  | .high => "high"

/-- An observation that resolved to a known metric with a convertible unit. -/
structure Resolved where
  obs : Observation
  spec : MetricSpec
  v : Int
  deriving Repr, Inhabited

/-- Safety flag raised for every resolved observation that crosses a critical threshold. -/
structure SafetyFlag where
  observationId : String
  metricId : String
  normalizedValue : Int
  side : Side
  deriving Repr, Inhabited

/-- Scored biomarker row. -/
structure BiomarkerScore where
  observationId : String
  metricId : String
  domain : String
  normalizedValue : Int
  unit : String
  status : Status
  direction : String
  points : Int
  weight : Int
  deriving Repr, Inhabited

structure DomainScore where
  domain : String
  score : Int
  count : Nat
  deriving Repr, Inhabited

structure Exclusion where
  observationId : String
  reason : String
  deriving Repr, Inhabited

structure ScoreRequest where
  asOf : Int
  domains : List String
  catalog : List MetricSpec
  observations : List Observation
  deriving Repr, Inhabited

structure ScoreResult where
  youthScore : Option Int
  domains : List DomainScore
  /-- The observations actually used for scoring (not rendered; `biomarkers` is derived from it). -/
  picked : List Resolved
  biomarkers : List BiomarkerScore
  contributingIds : List String
  excluded : List Exclusion
  safetyFlags : List SafetyFlag
  deriving Repr, Inhabited

structure NormalizeItem where
  metricId : String
  unit : String
  value : Int
  deriving Repr, Inhabited

structure NormalizeResult where
  ok : Bool
  normalizedValue : Option Int
  unit : Option String
  error : Option String
  deriving Repr, Inhabited

end YouthCraft
