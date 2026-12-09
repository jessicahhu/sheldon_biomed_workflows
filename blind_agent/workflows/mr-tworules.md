# Two rules for this analysis

Follow these two rules. Everything else is up to you.

---

## Rule 1 – Palindromic SNPs when aligning alleles

Align every outcome beta so it refers to the exposure-increasing allele.

1. **Non-palindromic SNPs** (alleles not A/T or C/G): if the outcome effect allele equals the
   exposure-increasing allele, keep the beta; if it equals the other allele, flip the sign. If
   neither allele matches, try the complementary strand (A↔T, C↔G); if it still doesn't match,
   drop the SNP.
2. **Palindromic SNPs (A/T or C/G).** The allele letters can't tell you the strand, so use
   allele frequencies:
   - If the minor allele frequency is > 0.42, the strand can't be inferred reliably. Drop it.
   - If the exposure EAF is available, align so the EAFs are on the same side of 0.5.
   - If the exposure EAF is not available, compare the EAF of the same letter **across all
     outcome files**. If the same letter is the minor allele in some files and the major allele
     in others, those files are on opposite strands. Align each file to the strand used by the
     majority of files, and say so.
   - Always run a sensitivity analysis excluding palindromic SNPs.
3. Never assume a SNP is non-palindromic. Check the allele letters for every SNP and list the
   palindromic ones explicitly.

**Check:** for non-palindromic SNPs, the outcome EAF of the aligned allele should be consistent across
outcome files. A big inconsistency (e.g. 0.05 vs 0.95) means a strand or allele error. Fix it or drop
the SNP.

---

## Rule 2 – Primary estimate

1. Compute per-SNP Wald ratios: beta_outcome / beta_exposure, with SE ≈ SE_outcome / |beta_exposure|.
2. Primary estimate: inverse-variance-weighted (IVW) estimate.
   - Report the fixed-effect IVW.
   - Also report the multiplicative random-effects IVW, with the SE scaled by √(Q/df) when Q/df > 1.
   - State which one you treat as primary and why.
3. Convert to the requested scale (e.g. OR = exp(beta)) with 95% CI and p-value.
