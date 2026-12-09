# Evaluation numbers — what a detection, recall or accuracy claim must carry

Read this before a page quotes how well a detector, classifier, judge or rule
set works. Each rule below was learned from a number that had to be taken back.
`artifact-lint.py` checks the first one (`eval-claim`, FAIL); the rest are
yours to check, and the page states each one in its method or limits section.

1. **TPR with its FPR, at the deployed decision logic.** Every recall, TPR,
   detection rate or "caught N of M" sits in the same sentence or table row as
   its false-positive side: FPR, specificity, or "N of M reals flagged".
   Measure both at the verdict the shipped code returns (its threshold, rules
   and abstentions), not at the model's raw score or a threshold picked
   afterwards. Precision is not the false side; it moves with the base rate.
   A measure with no negative class says "no negative class" in that place.
2. **The negatives include the benign process that makes the same trace.** A
   detector of edited files is tested on genuine files that went through the
   same export, scan, resave or compression. "0 of N genuine flagged" on
   negatives that lack that process is not evidence.
3. **n is counted distinct, per stratum.** Count samples by content hash, and
   give n for each stratum the page compares. One benchmark of 192 items held
   16 distinct ones, so every "12/12" was one case repeated.
4. **Held-out inspections are counted; in-sample results are labelled.** Say
   how many times the held-out set was looked at. A number read before a model,
   rule or threshold was chosen is in-sample, and the page says so beside it.
5. **Operating points start from the owner's FPR target, with the whole
   curve.** Show the ROC or score distributions first, mark the target FPR,
   then the point picked. Never raise FPR to catch more without the owner's
   decision.
6. **Labels are presumptions.** Before quoting an FP rate, read what fired on
   a sample of the "negatives": some are true positives, mislabelled.
7. **Match conditions before blaming the model.** A gap between two sets, or
   live and offline, first gets the same capture path, preprocessing and
   setting on both sides. Score parity on identical inputs comes before any
   theory about the model.
8. **Say where the data came from.** Production capture path or synthetic, and
   which one the operating point was calibrated on.
