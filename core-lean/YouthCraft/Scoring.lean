import YouthCraft.Types
import YouthCraft.Units
/-!
# Scoring

Mirrors `backend/app/scoring/reference.py` exactly (integer arithmetic, list orders,
tie-breaking). The pipeline is a chain of list `filter`/`filterMap`/`map` steps so that
the safety theorems in `YouthCraft.Theorems` reduce to membership lemmas.
-/
namespace YouthCraft

def DAY : Int := 86400
/-- Readings up to one day in the future (timezone skew) are accepted. -/
def FUTURE_TOLERANCE : Int := DAY

/-- `v` lies below the (optional) lower bound. -/
def belowLo (r : Range) (v : Int) : Bool :=
  match r.lo with
  | some lo => decide (v < lo)
  | none => false

/-- `v` lies above the (optional) upper bound. -/
def aboveHi (r : Range) (v : Int) : Bool :=
  match r.hi with
  | some hi => decide (hi < v)
  | none => false

def inRange (r : Range) (v : Int) : Bool :=
  (match r.lo with | none => true | some lo => decide (lo ≤ v)) &&
  (match r.hi with | none => true | some hi => decide (v ≤ hi))

/-- Specification-level statement: `v` crosses one of the critical thresholds of `s`. -/
def CrossesCritical (s : MetricSpec) (v : Int) : Prop :=
  (∃ lo, s.critical.lo = some lo ∧ v < lo) ∨ (∃ hi, s.critical.hi = some hi ∧ hi < v)

def criticalSide (s : MetricSpec) (v : Int) : Option Side :=
  if belowLo s.critical v then some .low
  else if aboveHi s.critical v then some .high
  else none

def classify (s : MetricSpec) (v : Int) : Status :=
  if (criticalSide s v).isSome then .critical
  else if inRange s.optimal v then .optimal
  else if inRange s.reference v then .suboptimal
  else .outOfRange

def direction (s : MetricSpec) (v : Int) : String :=
  match criticalSide s v with
  | some side => side.toString
  | none =>
    if belowLo s.optimal v then "low"
    else if aboveHi s.optimal v then "high"
    else "in_range"

def points : Status → Int
  | .optimal => 100
  | .suboptimal => 75
  | .outOfRange => 40
  | .critical => 0

/-- Resolve an observation against the catalog: known metric + convertible unit. -/
def resolveObs (catalog : List MetricSpec) (o : Observation) : Option Resolved :=
  match findSpec catalog o.metricId with
  | none => none
  | some s =>
    match normalize s o.unit o.value with
    | none => none
    | some v => some ⟨o, s, v⟩

/-- Why a resolved observation may not be scored (`none` = eligible). Order of checks
matches the reference implementation. -/
def exclusionReason (asOf : Int) (r : Resolved) : Option String :=
  if r.obs.reviewStatus ≠ .approved then some "not_approved"
  else
    match r.obs.effectiveAt with
    | none => some "invalid_timestamp"
    | some t =>
      if t > asOf + FUTURE_TOLERANCE then some "invalid_timestamp"
      else if t + r.spec.validityDays * DAY < asOf then some "expired"
      else if r.spec.diagnosticOnly then some "diagnostic_only"
      else none

def eligible (asOf : Int) (r : Resolved) : Bool :=
  (exclusionReason asOf r).isNone

/-- Every observation with a known metric and a convertible unit, in input order. -/
def resolvedObs (catalog : List MetricSpec) (obs : List Observation) : List Resolved :=
  obs.filterMap (resolveObs catalog)

/-- The scoring set: resolved observations that pass every eligibility check. -/
def scoringSet (asOf : Int) (catalog : List MetricSpec) (obs : List Observation) :
    List Resolved :=
  (resolvedObs catalog obs).filter (eligible asOf)

def tOf (r : Resolved) : Int := r.obs.effectiveAt.getD 0

/-- `(effective_at, id)` lexicographic `≤` (string order = code-point order). -/
def keyLe (a b : Resolved) : Bool :=
  decide (tOf a < tOf b) || (decide (tOf a = tOf b) && !decide (b.obs.id < a.obs.id))

/-- Latest-per-metric selection, implemented as a filter over the scoring set: keep `r`
iff it is `keyLe`-maximal among scoring observations of the same metric. -/
def pickLatest (sc : List Resolved) : List Resolved :=
  sc.filter (fun r => sc.all (fun r2 => r2.spec.id != r.spec.id || keyLe r2 r))

def safetyFlag (r : Resolved) : Option SafetyFlag :=
  (criticalSide r.spec r.v).map (fun side => ⟨r.obs.id, r.spec.id, r.v, side⟩)

/-- Safety flags are computed over *all* resolved observations, regardless of review
status, timestamp or eligibility. -/
def safetyFlags (catalog : List MetricSpec) (obs : List Observation) : List SafetyFlag :=
  (resolvedObs catalog obs).filterMap safetyFlag

/-- Primary exclusion (at most one per observation), in input order. -/
def primaryExclusion (asOf : Int) (catalog : List MetricSpec) (o : Observation) :
    Option Exclusion :=
  match findSpec catalog o.metricId with
  | none => some ⟨o.id, "unknown_metric"⟩
  | some s =>
    match normalize s o.unit o.value with
    | none => some ⟨o.id, "unit_not_convertible"⟩
    | some v => (exclusionReason asOf ⟨o, s, v⟩).map (fun reason => ⟨o.id, reason⟩)

/-- Ids of scoring observations that were not picked (deduplicated, like the Python set). -/
def supersededIds (sc picked : List Resolved) : List String :=
  let pickedIds := picked.map (·.obs.id)
  ((sc.filter (fun r => !(pickedIds.contains r.obs.id))).map (·.obs.id)).eraseDups

def lastIndexAux : List Observation → String → Nat → Nat → Nat
  | [], _, _, acc => acc
  | o :: os, id, i, acc => lastIndexAux os id (i + 1) (if o.id == id then i else acc)

/-- Python's `order[id]`: index of the *last* observation with this id. -/
def lastIndex (obs : List Observation) (id : String) : Nat := lastIndexAux obs id 0 0

/-- Stable sort of exclusions by input position. -/
def sortExclusions (obs : List Observation) (es : List Exclusion) : List Exclusion :=
  ((es.map (fun e => (lastIndex obs e.observationId, e))).mergeSort
    (fun a b => decide (a.1 ≤ b.1))).map (·.2)

def bioOf (r : Resolved) : BiomarkerScore :=
  let st := classify r.spec r.v
  { observationId := r.obs.id
    metricId := r.spec.id
    domain := r.spec.domain
    normalizedValue := r.v
    unit := r.spec.canonicalUnit
    status := st
    direction := direction r.spec r.v
    points := points st
    weight := max 1 r.spec.weight }

/-- Weighted domain score; `none` when the domain has no picked biomarker (never imputed). -/
def domainScore (bios : List BiomarkerScore) (d : String) : Option DomainScore :=
  let items := bios.filter (fun b => b.domain == d)
  if items.isEmpty then none
  else some ⟨d, roundDiv (items.map (fun b => b.points * b.weight)).sum
                        (items.map (·.weight)).sum, items.length⟩

def domainScores (domains : List String) (bios : List BiomarkerScore) : List DomainScore :=
  domains.filterMap (domainScore bios)

/-- Mean of domain scores; `none` when no domain has data (never zero-filled). -/
def youthScore (ds : List DomainScore) : Option Int :=
  if ds.isEmpty then none else some (roundDiv (ds.map (·.score)).sum ds.length)

def score (req : ScoreRequest) : ScoreResult :=
  let sc := scoringSet req.asOf req.catalog req.observations
  let picked := pickLatest sc
  let bios := picked.map bioOf
  let ds := domainScores req.domains bios
  let primary := req.observations.filterMap (primaryExclusion req.asOf req.catalog)
  let sup := (supersededIds sc picked).map (fun i => (⟨i, "superseded"⟩ : Exclusion))
  { youthScore := youthScore ds
    domains := ds
    picked := picked
    biomarkers := bios
    contributingIds := bios.map (·.observationId)
    excluded := sortExclusions req.observations (primary ++ sup)
    safetyFlags := safetyFlags req.catalog req.observations }

def normalizeItems (catalog : List MetricSpec) (items : List NormalizeItem) :
    List NormalizeResult :=
  items.map (fun i => normalizeOne catalog i.metricId i.unit i.value)

end YouthCraft
