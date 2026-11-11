/-
SPDX-License-Identifier: AGPL-3.0-only
BTWAVE-P0: Formal Proofs & Load-Bearing Negative Controls
(evidence/BTWAVE-P0/lean/BtWaveProofs.lean).

Machine-checked theorems matching native/btwave/{trit.om,ledger.om}:
  1. Balanced-ternary M=6 codec on [-364, 364] (3^6 = 729 states):
     disjoint bitplane validity, two-sided bijection, 1-op ROR negation
     symmetry, Dark Zero (active carrier count = 0 <-> u = 0), and
     constructive M=3 (3^3 = 27 > 16) 16/16 hypercube corner reconstruction.
  2. SWAR (pos, neg) bitplane algebra isomorphism (negation, zero-multiply
     wave product, popcount-difference inner product) and Sylvester H16
     biorthogonal wave code minimum Hamming distance 8 -> unique nearest
     decoding for all <= 3 carrier corruptions.
  3. Inductive Give-Before-Take reciprocal ledger safety invariant
     (extracted <= contributed across every arbitrary event trace, zero
     parasitic extraction prior to verified contribution, refusal preservation
     of (epoch, contributed, extracted) in the numeric admission-bit model)
     plus signed 64-bit wave_eval overflow safety under |scale| <= VMAX = 65536.
  4. Load-bearing negative controls:
     (a) Any 4 central hyperplanes in R^3 realize at most 14 < 16 strict
         sign orthants (binary NL1 obstruction resolved by M=3 trits);
     (b) 4 carrier flips in H16 create an exact distance-4 tie between
         distinct codewords (justifying fail-closed refusal);
     (c) Dropping the reciprocity guard violates extracted <= contributed;
     (d) Scale 2^62 at wave sum 120 overflows signed 64-bit arithmetic.
-/
import Mathlib.Tactic
import Mathlib.LinearAlgebra.Dimension.Finrank

namespace BtWaveP0

/-! ## Section 1: Balanced-Ternary M=6 Bijection, Negation, Dark Zero & M=3 16/16 Hypercube -/

/-- Valuation of a single balanced-ternary SWAR lane (pos, neg) in {-1, 0, +1}. -/
def laneVal (p : Bool × Bool) : ℤ :=
  (if p.1 then 1 else 0) - (if p.2 then 1 else 0)

/-- Disjointness invariant matching Trit32mk postcondition (pos & neg) == 0. -/
def laneValid (p : Bool × Bool) : Prop :=
  ¬ (p.1 = true ∧ p.2 = true)

instance (p : Bool × Bool) : Decidable (laneValid p) := by
  unfold laneValid; infer_instance

/-- One digit of bt6enc from z = u + 364 at radix 3^k:
    r = (z / 3^k) % 3; pos = (r == 2), neg = (r == 0). -/
def btDigit (z : ℤ) (k : ℕ) : Bool × Bool :=
  let r := (z / (3 : ℤ) ^ k) % 3
  (decide (r = 2), decide (r = 0))

/-- M=6 balanced-ternary encoder on [-364, 364] matching bt6enc in trit.om. -/
def bt6Enc (u : ℤ) : Fin 6 → (Bool × Bool) :=
  fun k => btDigit (u + 364) k.val

/-- M=6 balanced-ternary decoder matching bt6dec in trit.om. -/
def bt6Dec (w : Fin 6 → (Bool × Bool)) : ℤ :=
  laneVal (w 0) * 1 +
  laneVal (w 1) * 3 +
  laneVal (w 2) * 9 +
  laneVal (w 3) * 27 +
  laneVal (w 4) * 81 +
  laneVal (w 5) * 243

/-- 1-op balanced-ternary negation (swapping pos and neg bitplanes via ROR #32). -/
def bt6Neg (w : Fin 6 → (Bool × Bool)) : Fin 6 → (Bool × Bool) :=
  fun k => ((w k).2, (w k).1)

/-- Active non-zero carrier count matching t32pow in trit.om. -/
def bt6Pow (w : Fin 6 → (Bool × Bool)) : ℕ :=
  (if (w 0).1 || (w 0).2 then 1 else 0) +
  (if (w 1).1 || (w 1).2 then 1 else 0) +
  (if (w 2).1 || (w 2).2 then 1 else 0) +
  (if (w 3).1 || (w 3).2 then 1 else 0) +
  (if (w 4).1 || (w 4).2 then 1 else 0) +
  (if (w 5).1 || (w 5).2 then 1 else 0)

lemma btDigit_valid_and_val (z : ℤ) (k : ℕ) (hz : 0 ≤ z) :
    laneValid (btDigit z k) ∧ laneVal (btDigit z k) = (z / (3 : ℤ) ^ k) % 3 - 1 := by
  unfold btDigit laneValid laneVal
  have hp : (0 : ℤ) < (3 : ℤ) ^ k := by positivity
  have hdn : 0 ≤ z / (3 : ℤ) ^ k := Int.ediv_nonneg hz (le_of_lt hp)
  have hr0 : 0 ≤ (z / (3 : ℤ) ^ k) % 3 := Int.emod_nonneg _ (by norm_num)
  have hr3 : (z / (3 : ℤ) ^ k) % 3 < 3 := Int.emod_lt_of_pos _ (by norm_num)
  set r := (z / (3 : ℤ) ^ k) % 3
  have hrc : r = 0 ∨ r = 1 ∨ r = 2 := by omega
  rcases hrc with h | h | h <;> simp [h]

lemma laneVal_bounds {p : Bool × Bool} (hv : laneValid p) :
    p = (false, false) ∧ laneVal p = 0 ∨
    p = (true, false) ∧ laneVal p = 1 ∨
    p = (false, true) ∧ laneVal p = -1 := by
  rcases p with ⟨b1, b2⟩
  unfold laneValid laneVal at *
  cases b1 <;> cases b2 <;> simp at hv ⊢

lemma laneVal_le {p : Bool × Bool} (hv : laneValid p) :
    -1 ≤ laneVal p ∧ laneVal p ≤ 1 := by
  rcases laneVal_bounds hv with ⟨_, e⟩ | ⟨_, e⟩ | ⟨_, e⟩ <;> omega

/-- Theorem 1a: bt6Enc produces disjoint (pos, neg) bitplanes and bt6Dec is its exact left inverse
    on all 729 integers in [-364, 364]. -/
theorem bt6_valid_and_left_inv (u : ℤ) (hu1 : -364 ≤ u) (hu2 : u ≤ 364) :
    (∀ k : Fin 6, laneValid (bt6Enc u k)) ∧ bt6Dec (bt6Enc u) = u := by
  have hz0 : 0 ≤ u + 364 := by omega
  have hz1 : u + 364 < 729 := by omega
  refine ⟨fun k => (btDigit_valid_and_val (u + 364) k.val hz0).1, ?_⟩
  change laneVal (btDigit (u + 364) 0) * 1 +
         laneVal (btDigit (u + 364) 1) * 3 +
         laneVal (btDigit (u + 364) 2) * 9 +
         laneVal (btDigit (u + 364) 3) * 27 +
         laneVal (btDigit (u + 364) 4) * 81 +
         laneVal (btDigit (u + 364) 5) * 243 = u
  rw [(btDigit_valid_and_val (u + 364) 0 hz0).2,
      (btDigit_valid_and_val (u + 364) 1 hz0).2,
      (btDigit_valid_and_val (u + 364) 2 hz0).2,
      (btDigit_valid_and_val (u + 364) 3 hz0).2,
      (btDigit_valid_and_val (u + 364) 4 hz0).2,
      (btDigit_valid_and_val (u + 364) 5 hz0).2]
  norm_num
  omega

/-- Theorem 1b: bt6Enc is also the exact right inverse of bt6Dec on all valid 6-trit words,
    establishing a two-sided bijection between valid 6-trit bitplanes and [-364, 364]. -/
theorem bt6_right_inv (w : Fin 6 → (Bool × Bool)) (hw : ∀ k : Fin 6, laneValid (w k)) :
    (-364 ≤ bt6Dec w ∧ bt6Dec w ≤ 364) ∧ bt6Enc (bt6Dec w) = w := by
  have wd0 := laneVal_le (hw 0)
  have wd1 := laneVal_le (hw 1)
  have wd2 := laneVal_le (hw 2)
  have wd3 := laneVal_le (hw 3)
  have wd4 := laneVal_le (hw 4)
  have wd5 := laneVal_le (hw 5)
  have hbnd : -364 ≤ bt6Dec w ∧ bt6Dec w ≤ 364 := by
    unfold bt6Dec; omega
  refine ⟨hbnd, ?_⟩
  funext k
  have hdec_eq : bt6Dec (bt6Enc (bt6Dec w)) = bt6Dec w :=
    (bt6_valid_and_left_inv (bt6Dec w) hbnd.1 hbnd.2).2
  have henc_val : ∀ j : Fin 6, laneValid (bt6Enc (bt6Dec w) j) :=
    (bt6_valid_and_left_inv (bt6Dec w) hbnd.1 hbnd.2).1
  set v := bt6Enc (bt6Dec w)
  have hd0 := laneVal_le (henc_val 0)
  have hd1 := laneVal_le (henc_val 1)
  have hd2 := laneVal_le (henc_val 2)
  have hd3 := laneVal_le (henc_val 3)
  have hd4 := laneVal_le (henc_val 4)
  have hd5 := laneVal_le (henc_val 5)
  unfold bt6Dec at hdec_eq
  have eq_vals : laneVal (v k) = laneVal (w k) := by
    fin_cases k <;> simp <;> omega
  have vk_b := laneVal_bounds (henc_val k)
  have wk_b := laneVal_bounds (hw k)
  rcases vk_b with ⟨ev, lv⟩ | ⟨ev, lv⟩ | ⟨ev, lv⟩ <;>
  rcases wk_b with ⟨ew, lw⟩ | ⟨ew, lw⟩ | ⟨ew, lw⟩ <;>
  simp_all

/-- Theorem 1c: 1-op ROR bitplane swap negates every balanced-ternary codeword on [-364, 364]. -/
theorem bt6_neg_sym (u : ℤ) (hu1 : -364 ≤ u) (hu2 : u ≤ 364) :
    bt6Enc (-u) = bt6Neg (bt6Enc u) ∧ bt6Dec (bt6Neg (bt6Enc u)) = -u := by
  have hvalid : ∀ k : Fin 6, laneValid (bt6Neg (bt6Enc u) k) := by
    intro k
    have hk := (bt6_valid_and_left_inv u hu1 hu2).1 k
    unfold bt6Neg laneValid at *
    tauto
  have hdec : bt6Dec (bt6Neg (bt6Enc u)) = -u := by
    have hlinv := (bt6_valid_and_left_inv u hu1 hu2).2
    have hneg_lane : ∀ p : Bool × Bool, laneVal (p.2, p.1) = -laneVal p := by
      intro ⟨b1, b2⟩; unfold laneVal; ring
    unfold bt6Dec bt6Neg at *
    simp only [hneg_lane]
    linarith
  refine ⟨?_, hdec⟩
  have hrinv := (bt6_right_inv (bt6Neg (bt6Enc u)) hvalid).2
  rw [hdec] at hrinv
  exact hrinv

/-- Theorem 1d (Dark Consensus): Active carrier power is 0 if and only if u = 0. -/
theorem bt6_dark_zero (u : ℤ) (hu1 : -364 ≤ u) (hu2 : u ≤ 364) :
    bt6Pow (bt6Enc u) = 0 ↔ u = 0 := by
  constructor
  · intro hp
    unfold bt6Pow at hp
    have z0 : (bt6Enc u 0).1 = false ∧ (bt6Enc u 0).2 = false := by
      cases h1 : (bt6Enc u 0).1 <;> cases h2 : (bt6Enc u 0).2 <;> simp [h1, h2] at hp ⊢
    have z1 : (bt6Enc u 1).1 = false ∧ (bt6Enc u 1).2 = false := by
      cases h1 : (bt6Enc u 1).1 <;> cases h2 : (bt6Enc u 1).2 <;> simp [h1, h2] at hp ⊢
    have z2 : (bt6Enc u 2).1 = false ∧ (bt6Enc u 2).2 = false := by
      cases h1 : (bt6Enc u 2).1 <;> cases h2 : (bt6Enc u 2).2 <;> simp [h1, h2] at hp ⊢
    have z3 : (bt6Enc u 3).1 = false ∧ (bt6Enc u 3).2 = false := by
      cases h1 : (bt6Enc u 3).1 <;> cases h2 : (bt6Enc u 3).2 <;> simp [h1, h2] at hp ⊢
    have z4 : (bt6Enc u 4).1 = false ∧ (bt6Enc u 4).2 = false := by
      cases h1 : (bt6Enc u 4).1 <;> cases h2 : (bt6Enc u 4).2 <;> simp [h1, h2] at hp ⊢
    have z5 : (bt6Enc u 5).1 = false ∧ (bt6Enc u 5).2 = false := by
      cases h1 : (bt6Enc u 5).1 <;> cases h2 : (bt6Enc u 5).2 <;> simp [h1, h2] at hp ⊢
    have hlinv := (bt6_valid_and_left_inv u hu1 hu2).2
    unfold bt6Dec laneVal at hlinv
    simp [z0.1, z0.2, z1.1, z1.2, z2.1, z2.2, z3.1, z3.2, z4.1, z4.2, z5.1, z5.2] at hlinv
    omega
  · rintro rfl
    decide

/-- M=3 balanced-ternary hypercube encoder & decoder matching hc3enc / hc3dec in trit.om. -/
def hc3Enc (m : Fin 16) : Fin 3 → (Bool × Bool) :=
  fun k => btDigit ((m.val : ℤ) + 6) k.val

def hc3Dec (w : Fin 3 → (Bool × Bool)) : ℕ :=
  let u := laneVal (w 0) + 3 * laneVal (w 1) + 9 * laneVal (w 2)
  if u < -7 ∨ 8 < u then 99 else Int.toNat (u + 7)

/-- Theorem 1e: Constructive 3-trit (3^3 = 27 > 16) channel reconstructs all 16/16 4-bit corners. -/
theorem hc3_reconstructs_16_of_16 :
    ∀ m : Fin 16, (∀ k : Fin 3, laneValid (hc3Enc m k)) ∧ hc3Dec (hc3Enc m) = m.val := by
  decide

/-! ## Section 2: SWAR Bitplane Isomorphism & H16 Distance-8 Unique Decoding -/

/-- Single-lane SWAR zero-multiply wave product matching t32mul in trit.om:
    pos' = (pa && pb) || (na && nb), neg' = (pa && nb) || (na && pb). -/
def swarMulLane (a b : Bool × Bool) : Bool × Bool :=
  ((a.1 && b.1) || (a.2 && b.2), (a.1 && b.2) || (a.2 && b.1))

/-- Theorem 2a: SWAR bitplane product preserves disjointness and equals exact integer
    multiplication in {-1, 0, +1}, and SWAR popcount difference equals the exact inner product. -/
theorem swar_lane_mul_iso (a b : Bool × Bool) (ha : laneValid a) (hb : laneValid b) :
    laneValid (swarMulLane a b) ∧ laneVal (swarMulLane a b) = laneVal a * laneVal b := by
  rcases a with ⟨pa, na⟩
  rcases b with ⟨pb, nb⟩
  unfold laneValid laneVal swarMulLane at *
  cases pa <;> cases na <;> cases pb <;> cases nb <;> simp at ha hb ⊢

theorem swar_popcount_dot_iso {n : ℕ} (a b : Fin n → (Bool × Bool))
    (ha : ∀ i, laneValid (a i)) (hb : ∀ i, laneValid (b i)) :
    (∑ i : Fin n, (if (swarMulLane (a i) (b i)).1 then (1 : ℤ) else 0)) -
    (∑ i : Fin n, (if (swarMulLane (a i) (b i)).2 then (1 : ℤ) else 0)) =
    ∑ i : Fin n, laneVal (a i) * laneVal (b i) := by
  rw [← Finset.sum_sub_distrib]
  apply Finset.sum_congr rfl
  intro i _
  exact (swar_lane_mul_iso (a i) (b i) (ha i) (hb i)).2

/-- Bitwise 4-bit dot product mod 2 for Sylvester Walsh-Hadamard H16 codewords. -/
def par4 (r c : Fin 16) : Bool :=
  let m := r.val &&& c.val
  xor (xor (decide (m &&& 1 ≠ 0)) (decide (m &&& 2 ≠ 0)))
      (xor (decide (m &&& 4 ≠ 0)) (decide (m &&& 8 ≠ 0)))

/-- Sylvester H16 biorthogonal codeword s in 0..31 across 16 carriers (false = +1, true = -1),
    matching h16enc in trit.om. -/
def h16Cw (s : Fin 32) (c : Fin 16) : Bool :=
  let r : Fin 16 := ⟨s.val % 16, Nat.mod_lt _ (by decide)⟩
  let pol : Bool := decide (16 ≤ s.val)
  xor (par4 r c) pol

/-- Hamming distance across the 16 Walsh-Hadamard carriers. -/
def hamming16 (u v : Fin 16 → Bool) : ℕ :=
  ∑ c : Fin 16, if u c != v c then 1 else 0

lemma hamming16_triangle (u v w : Fin 16 → Bool) :
    hamming16 u w ≤ hamming16 u v + hamming16 v w := by
  unfold hamming16
  rw [← Finset.sum_add_distrib]
  apply Finset.sum_le_sum
  intro c _
  cases u c <;> cases v c <;> cases w c <;> decide

/-- Theorem 2b: Every pair of distinct H16 codewords has Hamming distance at least 8. -/
theorem h16_min_dist_eight :
    ∀ s1 s2 : Fin 32, s1 ≠ s2 → 8 ≤ hamming16 (h16Cw s1) (h16Cw s2) := by
  decide

/-- Theorem 2c: Any received wave within <= 3 carrier corruptions of h16Cw s1 is at distance
    >= 5 from every other codeword s2 != s1, guaranteeing unique nearest-neighbor decoding. -/
theorem h16_unique_decode_le_three (rx : Fin 16 → Bool) (s1 s2 : Fin 32)
    (hne : s1 ≠ s2) (herr : hamming16 rx (h16Cw s1) ≤ 3) :
    5 ≤ hamming16 rx (h16Cw s2) ∧ hamming16 rx (h16Cw s1) < hamming16 rx (h16Cw s2) := by
  have hd : 8 ≤ hamming16 (h16Cw s1) (h16Cw s2) := h16_min_dist_eight s1 s2 hne
  have hsym : hamming16 (h16Cw s1) rx = hamming16 rx (h16Cw s1) := by
    unfold hamming16
    apply Finset.sum_congr rfl
    intro c _; cases h16Cw s1 c <;> cases rx c <;> rfl
  have htri : hamming16 (h16Cw s1) (h16Cw s2) ≤
      hamming16 (h16Cw s1) rx + hamming16 rx (h16Cw s2) :=
    hamming16_triangle (h16Cw s1) rx (h16Cw s2)
  omega

/-! ## Section 3: Give-Before-Take Reciprocal Ledger Invariant & Signed-64 Safety -/

structure LedgerState where
  epoch : ℕ
  contributed : ℕ
  extracted : ℕ
  deriving DecidableEq, Repr

inductive LedgerEvent where
  | give (reqEpoch work : ℕ) (admitted : Bool)
  | take (reqEpoch grant : ℕ) (admitted : Bool)
  | invalid

def initLedger : LedgerState := ⟨0, 0, 0⟩

/-- Numeric model of epoch, contributed, and extracted. The admission bit abstracts codec, scale, and receipt checks. It does not model Lresp. -/
def ledgerStep (st : LedgerState) (ev : LedgerEvent) : LedgerState :=
  match ev with
  | .give reqEp work adm =>
      if reqEp = st.epoch + 1 ∧ 0 < work ∧ work ≤ 1000 ∧ adm = true then
        ⟨reqEp, st.contributed + work, st.extracted⟩
      else
        st
  | .take reqEp grant adm =>
      if reqEp = st.epoch + 1 ∧ 0 < grant ∧ grant ≤ 1000 ∧
         0 < st.contributed ∧ st.extracted + grant ≤ st.contributed ∧ adm = true then
        ⟨reqEp, st.contributed, st.extracted + grant⟩
      else
        st
  | .invalid => st

def ledgerRun (evs : List LedgerEvent) : LedgerState :=
  evs.foldl ledgerStep initLedger

lemma ledgerStep_preserves (st : LedgerState) (ev : LedgerEvent)
    (hinv : st.extracted ≤ st.contributed) :
    (ledgerStep st ev).extracted ≤ (ledgerStep st ev).contributed := by
  cases ev with
  | give reqEp work adm =>
      simp only [ledgerStep]
      split_ifs with h
      · simp; omega
      · exact hinv
  | take reqEp grant adm =>
      simp only [ledgerStep]
      split_ifs with h
      · simp; omega
      · exact hinv
  | invalid =>
      exact hinv

lemma ledgerFold_preserves (evs : List LedgerEvent) (st : LedgerState)
    (hinv : st.extracted ≤ st.contributed) :
    (evs.foldl ledgerStep st).extracted ≤ (evs.foldl ledgerStep st).contributed := by
  induction evs generalizing st with
  | nil => exact hinv
  | cons e tail ih =>
      exact ih (ledgerStep st e) (ledgerStep_preserves st e hinv)

/-- Theorem 3a: Across EVERY finite trace of events from initLedger, extracted <= contributed,
    and positive extraction strictly requires prior positive verified contribution. -/
theorem ledger_give_before_take_invariant (evs : List LedgerEvent) :
    (ledgerRun evs).extracted ≤ (ledgerRun evs).contributed ∧
    (0 < (ledgerRun evs).extracted → 0 < (ledgerRun evs).contributed) := by
  have h : (ledgerRun evs).extracted ≤ (ledgerRun evs).contributed :=
    ledgerFold_preserves evs initLedger (by decide)
  exact ⟨h, fun hpos => by omega⟩

/-- Signed 64-bit range matching OM-2 checked long arithmetic. -/
def fits64 (v : ℤ) : Prop := -(2 : ℤ) ^ 63 ≤ v ∧ v ≤ (2 : ℤ) ^ 63 - 1

/-- Theorem 3b: Under scale_bad guard (|sc| <= VMAX = 65536) and 32-trit inner products in
    [-32, 32], every intermediate of wave_sum and wave_eval fits inside signed 64-bit range. -/
theorem wave_eval_fits_signed64 (d0 d1 d2 d3 sc : ℤ)
    (hd0 : |d0| ≤ 32) (hd1 : |d1| ≤ 32) (hd2 : |d2| ≤ 32) (hd3 : |d3| ≤ 32)
    (hsc : |sc| ≤ 65536) :
    |d0 + 3 * d1 + 9 * d2 + 27 * d3| ≤ 1280 ∧
    |sc * (d0 + 3 * d1 + 9 * d2 + 27 * d3)| ≤ 83886080 ∧
    fits64 (sc * (d0 + 3 * d1 + 9 * d2 + 27 * d3)) := by
  rw [abs_le] at hd0 hd1 hd2 hd3 hsc
  have hws : -1280 ≤ d0 + 3 * d1 + 9 * d2 + 27 * d3 ∧ d0 + 3 * d1 + 9 * d2 + 27 * d3 ≤ 1280 := by
    omega
  have hprod : |sc * (d0 + 3 * d1 + 9 * d2 + 27 * d3)| ≤ 65536 * 1280 := by
    rw [abs_mul]
    exact mul_le_mul (abs_le.mpr hsc) (abs_le.mpr hws) (abs_nonneg _) (by norm_num)
  refine ⟨abs_le.mpr hws, ?_, ?_⟩
  · linarith
  · rw [abs_le] at hprod
    unfold fits64
    constructor <;> norm_num <;> linarith

/-! ## Section 4: Load-Bearing Negative Controls -/

/-- Dot product in R^3. -/
def dotR3 (u v : Fin 3 → ℝ) : ℝ :=
  u 0 * v 0 + u 1 * v 1 + u 2 * v 2

/-- Point x in R^3 strictly realizes Boolean sign pattern sigma against 4 central hyperplanes n. -/
def StrictlyRealizes (n : Fin 4 → Fin 3 → ℝ) (x : Fin 3 → ℝ) (sigma : Fin 4 → Bool) : Prop :=
  ∀ k : Fin 4, if sigma k then 0 < dotR3 (n k) x else dotR3 (n k) x < 0

/-- Negative Control 4a (Binary NL1 Obstruction):
    Any 4 central hyperplanes in R^3 can strictly realize at most 14 < 16 sign patterns in
    Fin 4 -> Bool (whereas M=3 balanced trits above realize all 16/16 corners). -/
theorem nl1_four_central_hyperplanes_r3_at_most_14
    (n : Fin 4 → Fin 3 → ℝ)
    (S : Finset (Fin 4 → Bool))
    (hS : ∀ sigma ∈ S, ∃ x : Fin 3 → ℝ, StrictlyRealizes n x sigma) :
    S.card ≤ 14 := by
  have hdep : ¬ LinearIndependent ℝ n := by
    intro hli
    have hcard := hli.fintype_card_le_finrank
    rw [Fintype.card_fin, Module.finrank_fin_fun] at hcard
    omega
  rw [Fintype.not_linearIndependent_iff] at hdep
  obtain ⟨c, hsum, k0, hk0⟩ := hdep
  have hlin : ∀ x : Fin 3 → ℝ, ∑ k : Fin 4, c k * dotR3 (n k) x = 0 := by
    intro x
    have hj : ∀ j : Fin 3, ∑ k : Fin 4, c k * n k j = 0 := by
      intro j
      have := congr_fun hsum j
      simpa [Finset.sum_apply, Pi.smul_apply, smul_eq_mul] using this
    calc
      ∑ k : Fin 4, c k * dotR3 (n k) x
          = (∑ k : Fin 4, c k * n k 0) * x 0 +
            (∑ k : Fin 4, c k * n k 1) * x 1 +
            (∑ k : Fin 4, c k * n k 2) * x 2 := by
              simp [Fin.sum_univ_four, dotR3]; ring
      _ = 0 := by rw [hj 0, hj 1, hj 2]; ring
  let sigPos : Fin 4 → Bool := fun k => decide (0 ≤ c k)
  let sigNeg : Fin 4 → Bool := fun k => !decide (0 ≤ c k)
  have hne : sigPos ≠ sigNeg := by
    intro heq
    have h0 := congr_fun heq 0
    simp [sigPos, sigNeg] at h0
  have hnotPos : sigPos ∉ S := by
    intro hin
    obtain ⟨x, hx⟩ := hS sigPos hin
    have hterm_nonneg : ∀ k : Fin 4, 0 ≤ c k * dotR3 (n k) x := by
      intro k
      have hxk := hx k
      by_cases hck : 0 ≤ c k
      · simp [sigPos, hck] at hxk
        exact mul_nonneg hck (le_of_lt hxk)
      · simp [sigPos, hck] at hxk
        have hck' : c k < 0 := lt_of_not_ge hck
        exact le_of_lt (mul_pos_of_neg_of_neg hck' hxk)
    have hterm_pos : 0 < c k0 * dotR3 (n k0) x := by
      have hxk0 := hx k0
      rcases lt_trichotomy (c k0) 0 with hlt | heq0 | hgt
      · have hck : ¬ (0 ≤ c k0) := not_le_of_gt hlt
        simp [sigPos, hck] at hxk0
        exact mul_pos_of_neg_of_neg hlt hxk0
      · exact absurd heq0 hk0
      · have hck : 0 ≤ c k0 := le_of_lt hgt
        simp [sigPos, hck] at hxk0
        exact mul_pos hgt hxk0
    have hsum_pos : 0 < ∑ k : Fin 4, c k * dotR3 (n k) x :=
      Finset.sum_pos' (fun k _ => hterm_nonneg k) ⟨k0, Finset.mem_univ k0, hterm_pos⟩
    linarith [hlin x]
  have hnotNeg : sigNeg ∉ S := by
    intro hin
    obtain ⟨x, hx⟩ := hS sigNeg hin
    have hterm_nonpos : ∀ k : Fin 4, c k * dotR3 (n k) x ≤ 0 := by
      intro k
      have hxk := hx k
      by_cases hck : 0 ≤ c k
      · simp [sigNeg, hck] at hxk
        exact mul_nonpos_of_nonneg_of_nonpos hck (le_of_lt hxk)
      · simp [sigNeg, hck] at hxk
        exact le_of_lt (mul_neg_of_neg_of_pos (lt_of_not_ge hck) hxk)
    have hterm_neg : c k0 * dotR3 (n k0) x < 0 := by
      have hxk0 := hx k0
      rcases lt_trichotomy (c k0) 0 with hlt | heq0 | hgt
      · have hck : ¬ (0 ≤ c k0) := not_le_of_gt hlt
        simp [sigNeg, hck] at hxk0
        exact mul_neg_of_neg_of_pos hlt hxk0
      · exact absurd heq0 hk0
      · have hck : 0 ≤ c k0 := le_of_lt hgt
        simp [sigNeg, hck] at hxk0
        exact mul_neg_of_pos_of_neg hgt hxk0
    have hsum_neg : ∑ k : Fin 4, c k * dotR3 (n k) x < 0 :=
      Finset.sum_neg' (fun k _ => hterm_nonpos k) ⟨k0, Finset.mem_univ k0, hterm_neg⟩
    linarith [hlin x]
  have hsub : S ⊆ (Finset.univ \ {sigPos, sigNeg}) := by
    intro s hs
    simp only [Finset.mem_sdiff, Finset.mem_univ, true_and, Finset.mem_insert, Finset.mem_singleton]
    rintro (rfl | rfl)
    · exact hnotPos hs
    · exact hnotNeg hs
  have hcard_le := Finset.card_le_card hsub
  have huniv : (Finset.univ : Finset (Fin 4 → Bool)).card = 16 := by simp
  have hpair : ({sigPos, sigNeg} : Finset (Fin 4 → Bool)).card = 2 := Finset.card_pair hne
  have hsdiff : (Finset.univ \ ({sigPos, sigNeg} : Finset (Fin 4 → Bool))).card = 14 := by
    rw [Finset.card_sdiff, Finset.inter_univ, huniv, hpair]
  omega

/-- Received word formed by flipping 4 odd carriers (1, 3, 5, 7) of h16Cw 0. -/
def rxFourFlipTie (c : Fin 16) : Bool :=
  if c.val = 1 ∨ c.val = 3 ∨ c.val = 5 ∨ c.val = 7 then !(h16Cw 0 c) else h16Cw 0 c

/-- Negative Control 4b: 4 carrier corruptions in H16 produce an exact distance-4 tie between
    distinct symbols 0 and 1, proving <= 3 unique decoding is tight. -/
theorem h16_four_flip_tie_witness :
    (0 : Fin 32) ≠ 1 ∧
    hamming16 rxFourFlipTie (h16Cw 0) = 4 ∧
    hamming16 rxFourFlipTie (h16Cw 1) = 4 := by
  decide

/-- Buggy ledger transition dropping the extracted + grant <= contributed guard (mutant m10). -/
def buggyLedgerStep (st : LedgerState) (ev : LedgerEvent) : LedgerState :=
  match ev with
  | .give reqEp work adm =>
      if reqEp = st.epoch + 1 ∧ 0 < work ∧ work ≤ 1000 ∧ adm = true then
        ⟨reqEp, st.contributed + work, st.extracted⟩
      else st
  | .take reqEp grant adm =>
      if reqEp = st.epoch + 1 ∧ 0 < grant ∧ grant ≤ 1000 ∧
         0 < st.contributed ∧ adm = true then
        ⟨reqEp, st.contributed, st.extracted + grant⟩
      else st
  | .invalid => st

/-- Negative Control 4c: Dropping the reciprocity guard violates extracted <= contributed. -/
theorem dropping_reciprocity_guard_violates_invariant :
    let trace := [LedgerEvent.give 1 50 true, LedgerEvent.take 2 60 true]
    let final := trace.foldl buggyLedgerStep initLedger
    ¬ (final.extracted ≤ final.contributed) := by
  decide

/-- Negative Control 4d: Scale 2^62 times wave sum 120 overflows signed 64-bit range
    (matching mutant m21-vmax-ceiling-blowup trapping exit 101 on ovf-probe). -/
theorem ovf_probe_without_scale_guard_overflows64 :
    ¬ fits64 ((2 : ℤ) ^ 62 * 120) := by
  unfold fits64
  norm_num

end BtWaveP0

#print axioms BtWaveP0.bt6_valid_and_left_inv
#print axioms BtWaveP0.bt6_right_inv
#print axioms BtWaveP0.bt6_neg_sym
#print axioms BtWaveP0.bt6_dark_zero
#print axioms BtWaveP0.hc3_reconstructs_16_of_16
#print axioms BtWaveP0.swar_lane_mul_iso
#print axioms BtWaveP0.swar_popcount_dot_iso
#print axioms BtWaveP0.h16_min_dist_eight
#print axioms BtWaveP0.h16_unique_decode_le_three
#print axioms BtWaveP0.ledger_give_before_take_invariant
#print axioms BtWaveP0.wave_eval_fits_signed64
#print axioms BtWaveP0.nl1_four_central_hyperplanes_r3_at_most_14
#print axioms BtWaveP0.h16_four_flip_tie_witness
#print axioms BtWaveP0.dropping_reciprocity_guard_violates_invariant
#print axioms BtWaveP0.ovf_probe_without_scale_guard_overflows64
