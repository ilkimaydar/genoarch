# Lexical rules of 1a (what the proposer does, exactly)

Status: draft written by the implementing agent for IMP05. Lexical and rule-based. No clinical accuracy claim: the only measurements are on a
synthetic corpus (last section) and say nothing about real clinical text. Every number below that is a weight, a window or a threshold is a choice
of this package, not a fitted or specified value, unless it is marked SPEC (the specification, S01, gives it).

## 1. Text layer (`text.py`)

* **Word.** A run of ASCII letters and digits and the Latin-1 and Latin Extended-A/B letters U+00C0 to U+024F (without the multiplication and
  division signs), optionally joined by an apostrophe (U+0027 or U+2019) between letters. Everything else separates words. Text in other scripts
  yields no words. Offsets are Python string indices, that is code points.
* **Spelling.** A word is lower-cased, its apostrophes are removed, and these rewrites are applied in order: haem to hem, aemi to emi, oedem to edem,
  oesoph to esoph, foet to fet, paed to ped, gynaec to gynec, diarrhoe to diarrhe, anaesth to anesth, caec to cec, oestr to estr, coeliac to celiac,
  tumour to tumor, colour to color, centre to center; then a word longer than six letters ending in `ised` ends in `ized`, and one longer than
  eight ending in `isation` ends in `ization`. The same rewrites are applied to the dictionary and to the text. Other British spellings (for
  example "behaviour") are not covered and are missed.
* **Stem.** A word of fewer than four letters, or only digits, is kept; `ies` becomes `y` (not after a or e); `sses`, `ches`, `shes`, `xes` and
  `zes` lose `es`; a word ending in `ss`, `us`, `is` or `ous` is kept; any other final `s` is dropped; `feet`, `teeth` and `children` become
  `foot`, `tooth` and `child`. There is no other morphology: "jaundiced" does not reach "jaundice".
* **Sentences.** A sentence ends after a line break or a semicolon; after `!` or `?` when whitespace or the end follows; after a full stop when
  whitespace or the end follows and the word before it is not one of `dr mr mrs ms vs approx fig st yr yrs mo mos wk wks hx dx tx pt cf e.g i.e`.
  A full stop inside a number or glued to the next word never ends a sentence. Cue scopes never cross a sentence end.

## 2. Dictionary (`lexicon.py`)

The dictionary is built from the HPO-derived data the repository ships: `web/data/index.json.gz` stores, for each term of the Phenotypic
abnormality subtree, its label and its synonyms (exact and related synonyms are merged, so the synonym type is not known). Synonyms are present.
Terms outside that subtree (inheritance, onset, modifier, clinical course) have no synonyms in the index and are not in the dictionary: 1a does not
read onset or inheritance from text. For the shipped index (ontology 2026-09-01): 19,178 terms, 44,980 phrases, 42,318 distinct keys, 103
abbreviation keys, 18 keys shared by more than one term, no phrase skipped (`MAX_PHRASE_TOKENS` 24; the longest phrase has 17 words).

A phrase becomes a key, the tuple of its word stems. A key can belong to several terms; the choice among them is: label before synonym, then the
lower information content (the more general term), then the lower term index. An abbreviation key is a single all-upper-case word of two to six
letters (a phrase such as "GDD"); it matches only the same upper-case word in the text. "ASD" is an abbreviation of two terms in this index and the
proposer takes one of them (see the errors in section 8).

## 3. Matching (`proposer.py`)

Within a sentence every dictionary key is looked up at every word position. Candidates are ordered by length in words (longest first), then by
start position, then ordinary keys before abbreviations; a candidate is kept when none of its words is already taken. The kept matches are the
mentions. Their character range runs from the start of the first word to the end of the last word. There is no fuzzy matching, no spelling
correction beyond section 1, and no use of context to choose between meanings.

A mention is **exact** when its words (lower-cased, spelled) equal the words of the chosen phrase without stemming, and **stemmed** otherwise.

## 4. Negation, uncertainty, hypothetical and family cues (`assertion.py`, `data/assertion_rules.json`)

The design family is the trigger-phrase-with-scope idea of NegEx (Chapman et al., J Biomed Inform 2001;34(5):301-310, doi 10.1006/jbin.2001.1029;
the reference was checked against Crossref on 2026-12-23, the description of its method was not checked against the paper). The trigger lists
here were written for this package from the S01 description; no list or code was taken from another tool. The lists are data
(`assertion_rules.json`, version 2) so that a port loads the same file. Counts and windows (`window` is the largest number of words allowed
between the cue and the mention):

<!-- cues -->
```text
neg_pre    window  8  phrases  53
neg_post   window  6  phrases  36
unc_pre    window  6  phrases  45
unc_post   window  6  phrases  27
hyp_pre    window  6  phrases  26
family_pre window 10  phrases  32
pseudo     phrases  40
terminators phrases  24
family_terminators phrases  11
```

* **neg_pre** ("no", "denies", "without", "negative for", "no evidence of", "does not have" ...) acts forward on a mention that starts after
  the cue. **neg_post** ("is absent", "not seen", "ruled out", "negative" ...) acts backward on a mention that ends before the cue.
* **unc_pre / unc_post**: "possible", "suspected", "cannot exclude", "rule out", "likely", "may be" ... and "is possible", "not excluded" ...
* **hyp_pre**: "risk of", "if", "monitor for", "to prevent", "screen for", "look for" ...
* **family_pre**: "family history of", "mother", "father", "sibling", "maternal" ... The window is ten words.
* **pseudo** phrases ("no change", "no longer", "mother reports", "per mother" ...) only block a shorter cue they overlap; they are not cues.
* **terminators** ("but", "however", "although", "which", "and has" ...) end every scope: a cue does not act on a mention when a terminator lies
  between them. **family_terminators** ("he", "she", "patient", "child", "infant" ...) also end a family cue.
* A cue is found among the words that no mention uses, longest phrase first, left to right, never overlapping another cue.
* A question mark glued to the end of a mention, or to the word before it, makes the mention uncertain.

A mention can have several reasons at once: negation (the term becomes `excluded`), uncertain, hypothetical, family. A mention with family as a
reason is about a relative: it is grouped apart (section 6) and flagged `family_history` by 1b, and it is never ranked.

Known limits: clinical text contains many constructions the cue lists do not cover (a list scope that a comma should end, "not only A but B",
"uncertain whether ...", negation by implication). Scope ends at the first terminator only; there is no parse.

## 5. Confidence (`confidence.py`)

S01 section 4 defines a calibrated, learned confidence over several features. Only two of them exist on this path (term information content and
span length) and nothing could be calibrated, so the value here is a bounded sum of fixed contributions in integer thousandths:

    conf = clamp( base[kind] + length[content words] + ic_bonus + ambiguity + sum(assertion reasons), floor, cap ) / 1000

* `kind` is label or synonym, exact or stemmed, or abbreviation; `content words` are the words that are not stop words (`a an and are as at be by
  for from in is of on or the to was were with without`), counted as 1, 2 or 3 or more; `ic_bonus` depends on the term's information content (unit:
  the natural-log unit of the shipped index, `ic6` is millionths); `ambiguity` is charged per extra term sharing the key.
* It is not a probability and it is not calibrated. Replacing it with the isotonic calibrator of S01-10 (ENG-164) is an owner step.
* The best value a text-derived term can reach is 0.96; a text-derived term never reaches 1.0 (user-typed terms have 1.0 in S01 section 2).

Constants (printed from `constants.py`; a test checks that this block is what the code has):

<!-- constants -->
```text
TAU_TERM_MILLI = 700
TAU_REVIEW_FLOOR_MILLI = 500
CONF_BASE_MILLI = {'label_exact': 900, 'label_stem': 860, 'synonym_exact': 820, 'synonym_stem': 780, 'abbreviation': 640}
CONF_LEN_MILLI = {1: -60, 2: 0, 3: 30}
CONF_IC_HIGH_IC6 = 3000000
CONF_IC_HIGH_MILLI = 30
CONF_IC_MID_IC6 = 1500000
CONF_IC_MID_MILLI = 10
CONF_AMBIGUITY_MILLI = -80
CONF_AMBIGUITY_CAP_MILLI = -160
CONF_ASSERTION_MILLI = {'negation': -40, 'uncertain': -200, 'hypothetical': -200, 'family': 0}
CONF_FLOOR_MILLI = 100
CONF_CAP_MILLI = 990
REVIEW_ON_NEGATION = True
MIN_TERMS_FOR_1A = 2
OVER_GENERAL_IC6 = 2000000
MAX_REPLACED_BY_HOPS = 5
MIN_STRATUM_CAL = 100
DEFAULT_K_MAX = 10
```

## 6. Review and grouping

* A mention **needs review** when any of these holds: negation (`REVIEW_ON_NEGATION`), uncertain, hypothetical, family, confidence below
  `TAU_REVIEW_FLOOR_MILLI` (`low_confidence`), or more than one term shares the key (`ambiguous`). The reasons are listed in this order in
  `review_reasons`. A term that needs review is shown to the person and is held back from ranking by 1b until its id is passed in `accepted`.
* Mentions are grouped into one s1a term by (id, excluded, about-a-relative). A group needs review only when every mention in it does; its
  confidence is the highest among the mentions that need no review (or among all when none is clean); its spans are all the mentions' ranges.
* **1a abstains** (`TOO_LITTLE_TEXT`) when the number of present terms that need no review and have confidence of at least `TAU_TERM_MILLI`, plus the
  number of terms the person typed directly (`n_user_terms`), is below `MIN_TERMS_FOR_1A`. S01 section 5 says "fewer than 2 terms with conf at
  least tau_term"; this reading (and the value of `tau_term`, which S01 does not give) are owner decisions.

## 7. What was and was not decided from data

Nothing in this package was tuned on real clinical text, on a calibration run or on a benchmark, because none was available. The weights, windows
and trigger lists were written before the synthetic corpus was run. After the first run on it there was one change to the rules and two
corrections of annotations (section 8). Any number from this corpus therefore overstates what a new text would give.

## 8. The synthetic corpus and its numbers

`tests/data/corpus.synthetic.txt`: 60 invented texts (76 sentences; 1 to 4 per text), 110 annotated mentions (73 present, 23 negated, 6 uncertain,
5 about a relative, 3 hypothetical), written by the implementing agent, not a clinician. Each annotation names the concept the author meant by an exact label looked up in the shipped index (or an HP id), with a class: present,
negated, uncertain, hypothetical, relative. Surfaces the dictionary cannot reach (paraphrases such as "floppy", unlisted spellings, word forms) are
included on purpose and count as misses; surfaces it can reach were annotated with the dictionary's own label, so recall on them is optimistic by
construction. There are no real notes, names or dates in it (a test scans for email addresses, and the texts say they are synthetic).

Scores are micro-averaged over the corpus. "Term" compares sets of HPO ids per text; "term and class" also requires the class (present, negated,
uncertain, hypothetical, relative); "span exact" is the share of correctly found (id, class) pairs whose gold span is among the predicted spans.

| | First run, before any change | Final (after one rule change and two annotation corrections) |
| --- | --- | --- |
| term precision / recall / F1 | 0.943 / 0.908 / 0.925 (tp 99, fp 6, fn 10) | 0.962 / 0.927 / 0.944 (tp 101, fp 4, fn 8) |
| term and class precision / recall | 0.914 / 0.881 (tp 96, fp 9, fn 13) | 0.943 / 0.908 (tp 99, fp 6, fn 10) |
| negated terms found | 22 of 23 | 23 of 23 |
| terms predicted negated that are not | 1 of 23 | 1 of 24 |
| span exact | 1.000 | 1.000 |

What changed after the first run: (1) trigger phrases "was/is/were/are negative for", "has/have been negative for" and "tested/test negative for"
were added to `neg_pre`, because the shorter cue "was negative" (a `neg_post` cue) took the words of "was negative for proteinuria" and the term
was not negated (rules version 1 to 2); (2) two annotations were corrected, C13 and C29, because a label that exists in the index ("Unsteady gait",
"Mild intellectual disability") had been overlooked and a more general one written. The final numbers are optimistic for that reason: the rule fix
was found by looking at the errors on this corpus.

The 16 remaining differences (`python tools/corpus.py evaluate` prints them): word forms ("jaundiced", "blind in the right eye"); a British spelling
not in the list ("aggressive behaviour"); paraphrases ("floppy", "has fits", "abnormally small" head); an abbreviation with two meanings ("ASD" read
as Autistic behavior, not atrial septal defect); a hyphenated compound matched partly ("tonic-clonic" read as Clonic seizure); a cue not in the
lists ("Uncertain whether nystagmus is present" found as present); a list scope ("no ataxia, and dysarthria" reports dysarthria as negated); and
two false hits from context ("after the fall" read as Falls, "eyelid fluttering" read as Eyelid fasciculation).
