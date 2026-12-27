import YouthCraft.Types
import YouthCraft.Units
import YouthCraft.Scoring
/-!
# Formally verified clinical invariants

Every theorem is proven against the exact functions invoked by `Main.lean` (`score`,
`pickLatest`, `scoringSet`, `safetyFlags`, `classify`, `domainScore`, `youthScore`,
`normalize`). No `sorry`, no `axiom`, no `native_decide`.
-/
namespace YouthCraft

/-- Helper: every observation in `picked` is in the `scoringSet`. -/
theorem mem_scoringSet_of_mem_picked {req : ScoreRequest} {r : Resolved}
    (h : r ∈ (score req).picked) : r ∈ scoringSet req.asOf req.catalog req.observations := by
  simp only [score, pickLatest, List.mem_filter] at h
  exact h.1

/-- Helper: every observation in `scoringSet` is resolved and passes `eligible`. -/
private theorem eligible_of_mem_picked {req : ScoreRequest} {r : Resolved}
    (h : r ∈ (score req).picked) : eligible req.asOf r = true := by
  have hs := mem_scoringSet_of_mem_picked h
  simp only [scoringSet, List.mem_filter] at hs
  exact hs.2

/-- Helper: `eligible = true` unpacks to `exclusionReason = none`. -/
private theorem exclusionReason_none_of_eligible {asOf : Int} {r : Resolved}
    (h : eligible asOf r = true) : exclusionReason asOf r = none := by
  unfold eligible at h
  cases hx : exclusionReason asOf r with
  | none => rfl
  | some _ => simp [hx] at h

/-- 1. Unapproved observations (`review_status != approved`) can never enter the Youth Score. -/
theorem score_inputs_approved {req : ScoreRequest} {r : Resolved}
    (h : r ∈ (score req).picked) : r.obs.reviewStatus = .approved := by
  have hx := exclusionReason_none_of_eligible (eligible_of_mem_picked h)
  unfold exclusionReason at hx
  by_cases ha : r.obs.reviewStatus = .approved
  · exact ha
  · simp [ha] at hx

/-- 2. `diagnostic_only` biomarkers never enter the Youth Score. -/
theorem diagnostic_only_never_scored {req : ScoreRequest} {r : Resolved}
    (h : r ∈ (score req).picked) : r.spec.diagnosticOnly = false := by
  have hx := exclusionReason_none_of_eligible (eligible_of_mem_picked h)
  unfold exclusionReason at hx
  split at hx
  · cases hx
  · cases ht : r.obs.effectiveAt with
    | none => simp [ht] at hx
    | some t =>
      simp only [ht] at hx
      split at hx
      · cases hx
      · split at hx
        · cases hx
        · split at hx
          · cases hx
          · rename_i hd
            cases hdiag : r.spec.diagnosticOnly with
            | false => rfl
            | true => simp [hdiag] at hd

/-- 3. Every observation contributing to the score has a valid, non-expired timestamp. -/
theorem expired_excluded {req : ScoreRequest} {r : Resolved}
    (h : r ∈ (score req).picked) :
    ∃ t : Int, r.obs.effectiveAt = some t ∧
      t ≤ req.asOf + FUTURE_TOLERANCE ∧
      t + r.spec.validityDays * DAY ≥ req.asOf := by
  have hx := exclusionReason_none_of_eligible (eligible_of_mem_picked h)
  unfold exclusionReason at hx
  split at hx
  · cases hx
  · cases ht : r.obs.effectiveAt with
    | none => simp [ht] at hx
    | some t =>
      refine ⟨t, rfl, ?_, ?_⟩
      · simp only [ht] at hx
        split at hx
        · cases hx
        · omega
      · simp only [ht] at hx
        split at hx
        · cases hx
        · split at hx
          · cases hx
          · omega

/-- 4. Unit safety: every contributing observation resolved to a known metric with a convertible unit. -/
theorem unit_safety {req : ScoreRequest} {r : Resolved}
    (h : r ∈ (score req).picked) :
    findSpec req.catalog r.obs.metricId = some r.spec ∧
    ConvertibleUnit r.spec r.obs.unit ∧
    normalize r.spec r.obs.unit r.obs.value = some r.v := by
  have hs := mem_scoringSet_of_mem_picked h
  simp only [scoringSet, resolvedObs, List.mem_filter, List.mem_filterMap] at hs
  obtain ⟨⟨o, _, hres⟩, _⟩ := hs
  unfold resolveObs at hres
  cases hf : findSpec req.catalog o.metricId with
  | none => simp [hf] at hres
  | some s =>
    simp only [hf] at hres
    cases hn : normalize s o.unit o.value with
    | none => simp [hn] at hres
    | some v =>
      simp only [hn, Option.some.injEq] at hres
      subst hres
      exact ⟨hf, convertible_of_normalize_some hn, hn⟩

/-- Helper: `criticalSide` is `some` iff `CrossesCritical`. -/
theorem criticalSide_isSome_iff (s : MetricSpec) (v : Int) :
    (criticalSide s v).isSome ↔ CrossesCritical s v := by
  unfold criticalSide CrossesCritical belowLo aboveHi
  cases s.critical.lo with
  | none =>
    cases s.critical.hi with
    | none => simp
    | some hi => by_cases h2 : hi < v <;> simp [h2]
  | some lo =>
    cases s.critical.hi with
    | none => by_cases h1 : v < lo <;> simp [h1]
    | some hi => by_cases h1 : v < lo <;> by_cases h2 : hi < v <;> simp [h1, h2]

/-- 5. Guaranteed critical-value escalation: any resolved observation crossing a critical threshold
always emits a safety flag — regardless of review status or timestamp. -/
theorem critical_always_flagged {req : ScoreRequest} {r : Resolved}
    (hres : r ∈ resolvedObs req.catalog req.observations)
    (hcrit : CrossesCritical r.spec r.v) :
    ∃ f ∈ (score req).safetyFlags,
      f.observationId = r.obs.id ∧ f.metricId = r.spec.id ∧ f.normalizedValue = r.v := by
  have hsome : (criticalSide r.spec r.v).isSome = true :=
    (criticalSide_isSome_iff r.spec r.v).2 hcrit
  cases hc : criticalSide r.spec r.v with
  | none => simp [hc] at hsome
  | some side =>
    refine ⟨⟨r.obs.id, r.spec.id, r.v, side⟩, ?_, rfl, rfl, rfl⟩
    simp only [score, safetyFlags, List.mem_filterMap]
    exact ⟨r, hres, by simp [safetyFlag, hc]⟩

/-- 6. Critical values always classify as `critical` and score `0` points. -/
theorem critical_scores_zero (s : MetricSpec) (v : Int) :
    (classify s v = .critical ↔ CrossesCritical s v) ∧
    (CrossesCritical s v → points (classify s v) = 0) := by
  have hiff : classify s v = .critical ↔ CrossesCritical s v := by
    rw [← criticalSide_isSome_iff]
    unfold classify
    split
    · rename_i h; simp [h]
    · rename_i h; split <;> (try split) <;> simp_all
  exact ⟨hiff, fun hc => by rw [hiff.2 hc]; rfl⟩

/-- 7. Missing values are never imputed as zero (both at domain level and Youth Score level). -/
theorem missing_not_imputed (bios : List BiomarkerScore) (d : String)
    (ds : List DomainScore) :
    (domainScore bios d = none ↔ bios.filter (fun b => b.domain == d) = []) ∧
    (youthScore ds = none ↔ ds = []) := by
  constructor
  · unfold domainScore
    cases hf : bios.filter (fun b => b.domain == d) <;> simp
  · unfold youthScore
    cases ds <;> simp

end YouthCraft
