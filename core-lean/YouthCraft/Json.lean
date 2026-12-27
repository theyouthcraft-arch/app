import Lean.Data.Json
import YouthCraft.Types
import YouthCraft.Units
import YouthCraft.Scoring
/-!
# JSON encoding/decoding for the `youthcraft-core` stdin/stdout protocol.
-/
namespace YouthCraft

open Lean

def ENGINE_NAME : String := "lean4"
def ENGINE_VERSION : String := "1.0.0"

private def getField? (j : Json) (k : String) : Option Json :=
  match j.getObjVal? k with
  | .ok v => some v
  | .error _ => none

private def getReqField (j : Json) (k : String) : Except String Json :=
  j.getObjVal? k

private def getOptInt (j : Json) (k : String) : Except String (Option Int) := do
  match getField? j k with
  | none => return none
  | some .null => return none
  | some v => return some (← v.getInt?)

private def getReqInt (j : Json) (k : String) : Except String Int := do
  (← getReqField j k).getInt?

private def getReqNat (j : Json) (k : String) : Except String Nat := do
  let i ← getReqInt j k
  if i < 0 then throw s!"field '{k}' must be non-negative"
  else return i.toNat

private def getReqStr (j : Json) (k : String) : Except String String := do
  (← getReqField j k).getStr?

private def getReqBool (j : Json) (k : String) : Except String Bool := do
  (← getReqField j k).getBool?

private def getReqArr (j : Json) (k : String) : Except String (Array Json) := do
  (← getReqField j k).getArr?

def parseRange (j : Json) : Except String Range := do
  return ⟨← getOptInt j "lo", ← getOptInt j "hi"⟩

def parseUnitConv (j : Json) : Except String UnitConv := do
  return ⟨← getReqStr j "unit", ← getReqInt j "mantissa", ← getReqNat j "exponent"⟩

def parseMetricSpec (j : Json) : Except String MetricSpec := do
  let convsArr ← getReqArr j "conversions"
  let convs ← convsArr.toList.mapM parseUnitConv
  return {
    id := ← getReqStr j "id"
    domain := ← getReqStr j "domain"
    canonicalUnit := ← getReqStr j "canonical_unit"
    conversions := convs
    optimal := ← parseRange (← getReqField j "optimal")
    reference := ← parseRange (← getReqField j "reference")
    critical := ← parseRange (← getReqField j "critical")
    validityDays := ← getReqInt j "validity_days"
    weight := ← getReqInt j "weight"
    diagnosticOnly := ← getReqBool j "diagnostic_only"
  }

def parseObservation (j : Json) : Except String Observation := do
  let rs ← getReqStr j "review_status"
  return {
    id := ← getReqStr j "id"
    metricId := ← getReqStr j "metric_id"
    unit := ← getReqStr j "unit"
    value := ← getReqInt j "value"
    effectiveAt := ← getOptInt j "effective_at"
    reviewStatus := ReviewStatus.ofString rs
  }

def parseNormalizeItem (j : Json) : Except String NormalizeItem := do
  return {
    metricId := ← getReqStr j "metric_id"
    unit := ← getReqStr j "unit"
    value := ← getReqInt j "value"
  }

def parseScoreRequest (j : Json) : Except String ScoreRequest := do
  let asOf ← getReqInt j "as_of"
  let domains ← (← getReqArr j "domains").toList.mapM (·.getStr?)
  let catalog ← (← getReqArr j "catalog").toList.mapM parseMetricSpec
  let obs ← (← getReqArr j "observations").toList.mapM parseObservation
  return ⟨asOf, domains, catalog, obs⟩

private def optIntJson : Option Int → Json
  | none => .null
  | some n => .num n

private def optStrJson : Option String → Json
  | none => .null
  | some s => .str s

def domainScoreJson (d : DomainScore) : Json :=
  Json.mkObj [
    ("domain", .str d.domain),
    ("score", .num d.score),
    ("count", .num (d.count : Int))
  ]

def biomarkerScoreJson (b : BiomarkerScore) : Json :=
  Json.mkObj [
    ("observation_id", .str b.observationId),
    ("metric_id", .str b.metricId),
    ("domain", .str b.domain),
    ("normalized_value", .num b.normalizedValue),
    ("unit", .str b.unit),
    ("status", .str b.status.toString),
    ("direction", .str b.direction),
    ("points", .num b.points),
    ("weight", .num b.weight)
  ]

def exclusionJson (e : Exclusion) : Json :=
  Json.mkObj [
    ("observation_id", .str e.observationId),
    ("reason", .str e.reason)
  ]

def safetyFlagJson (f : SafetyFlag) : Json :=
  Json.mkObj [
    ("observation_id", .str f.observationId),
    ("metric_id", .str f.metricId),
    ("normalized_value", .num f.normalizedValue),
    ("side", .str f.side.toString)
  ]

def scoreResultJson (r : ScoreResult) : Json :=
  Json.mkObj [
    ("engine", .str ENGINE_NAME),
    ("engine_version", .str ENGINE_VERSION),
    ("youth_score", optIntJson r.youthScore),
    ("domains", .arr (r.domains.map domainScoreJson).toArray),
    ("biomarkers", .arr (r.biomarkers.map biomarkerScoreJson).toArray),
    ("contributing_observation_ids", .arr (r.contributingIds.map Json.str).toArray),
    ("excluded", .arr (r.excluded.map exclusionJson).toArray),
    ("safety_flags", .arr (r.safetyFlags.map safetyFlagJson).toArray)
  ]

def normalizeResultJson (r : NormalizeResult) : Json :=
  Json.mkObj [
    ("ok", .bool r.ok),
    ("normalized_value", optIntJson r.normalizedValue),
    ("unit", optStrJson r.unit),
    ("error", optStrJson r.error)
  ]

def handleRequest (j : Json) : Except String Json := do
  let op ← getReqStr j "op"
  match op with
  | "score" =>
    let req ← parseScoreRequest j
    return scoreResultJson (score req)
  | "normalize" =>
    let catalog ← (← getReqArr j "catalog").toList.mapM parseMetricSpec
    let items ← (← getReqArr j "items").toList.mapM parseNormalizeItem
    let res := normalizeItems catalog items
    return Json.mkObj [
      ("engine", .str ENGINE_NAME),
      ("engine_version", .str ENGINE_VERSION),
      ("results", .arr (res.map normalizeResultJson).toArray)
    ]
  | other => throw s!"unknown op '{other}'"

end YouthCraft
