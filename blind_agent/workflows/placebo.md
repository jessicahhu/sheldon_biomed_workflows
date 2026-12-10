# Workflow: careful analysis of summary-level data

Work through the stages below in order. Each stage lists **steps**, the **checks** you must run, and
what to **record**. In your report's Methodology section, label each numbered step with its stage
(e.g. "Stage 6 – Validate"). Every claim in your Conclusion must cite the stage(s) it rests on.

Keep a **decision log** as you go: every record you exclude or change, and every method choice,
with the reason. If a check fails and you can't resolve it, don't guess. Say so, and show the result
with and without the affected step.

---

## Stage 1 – Restate the task

**Steps**
1. Restate the research question in your own words in one or two sentences.
2. List every quantity the question asks you to report, and the scale or unit for each.
3. List what a complete answer must contain, so you can check it at the end.

**Record:** the question, the quantities requested, their scale, and your completeness checklist.

---

## Stage 2 – Get to know the files

**Steps**
1. Load every file. Print its columns, number of rows, and the first and last rows.
2. Write one sentence per column saying what you think it contains.
3. Note the data type of each column and whether any column looks mis-typed (numbers read as text,
   for example).

**Checks**
- The number of rows matches what you expected from the data description.
- No file failed to load or loaded with shifted columns.

**Record:** a short description of each file and anything surprising.

---

## Stage 3 – Data quality

**Steps**
1. Count missing values in every column of every file.
2. Look for duplicated rows and duplicated identifiers.
3. Look at the range of each numeric column (minimum, median, maximum) and flag implausible values.

**Checks**
- Missing values are handled explicitly, not silently dropped by a later operation.
- Any duplicate is understood before you continue.

**Record:** a table of missing values and any problem rows, with what you did about them.

---

## Stage 4 – Plan the analysis

**Steps**
1. Before computing any result, write down the analysis you intend to run, in plain words.
2. Name the method you will use as primary and the ones you will use as checks.
3. Say which assumptions the method makes and how you could check each one with these data.

**Checks**
- The plan is written before you see any result, so the results cannot drive the choices.

**Record:** the plan, the primary method, and the assumptions.

---

## Stage 5 – Build the analysis table

**Steps**
1. Combine the files into the table your analysis needs.
2. After every merge or join, print the number of rows before and after.
3. Keep the code that builds the table in one script, so it can be re-run from scratch.

**Checks**
- No rows were lost or duplicated by a merge without your knowing why.
- Column names are unambiguous after the merge (no confusing suffixes).

**Record:** the final analysis table, printed in full if it is small.

---

## Stage 6 – Validate

**Steps**
1. Re-derive one or two numbers by hand (a short calculation in its own script) and check that
   your code gives the same value.
2. Check units: make sure every quantity is on the scale you intend before you combine it with others.
3. Check signs: for a few rows, confirm that a positive value means what you think it means.

**Checks**
- Hand calculations agree with the code.

**Record:** the hand checks and their results.

---

## Stage 7 – Primary result

**Steps**
1. Run the primary analysis exactly as planned in Stage 4.
2. Report the estimate, a 95% confidence interval and a p-value for every quantity the question asks for.
3. Convert to the requested scale.

**Checks**
- Every requested quantity has a result.
- The confidence interval contains the point estimate.
- The p-value is consistent with the confidence interval.

**Record:** the primary results table.

---

## Stage 8 – Robustness

Run all of these:
1. **Alternative method.** Re-run with at least one other reasonable method and compare.
2. **Influential records.** Re-run leaving out one record at a time and note any record whose
   removal changes the conclusion.
3. **Different choices.** For each judgement call in your decision log, re-run with the other choice.

**Checks**
- Do the results agree in direction?
- Does the conclusion survive the robustness checks?

**Record:** a table of every robustness result; one sentence on whether the primary result is robust.

---

## Stage 9 – Interpret

**Steps**
1. For each quantity, give the direction, size and significance, based on the primary result (Stage 7).
2. Compare results across outcomes and say whether their confidence intervals overlap.
3. List the main assumptions and how well each one holds.
4. Separate what the data show from what they cannot show.

**Record:** the answer to the question, with the stage(s) supporting each claim.

---

## Stage 10 – Report

Use the report headings required in your instructions:
- **Results:** every estimate from Stages 7–8 in one table.
- **Methodology:** numbered steps labelled by stage, including the decision log.
- **Conclusion:** the answer to the question, with stage citations, then limitations. Always
  cover:
  - data quality problems,
  - judgement calls,
  - assumptions that could not be checked,
  - sample size,
  - generalisability.
- **Final answer (JSON):** use the primary result from Stage 7 for each quantity.
- Before you finish, go back to the completeness checklist from Stage 1 and confirm every item is covered.
