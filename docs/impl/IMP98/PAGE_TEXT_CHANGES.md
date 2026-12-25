# IMP98: visible sentences, labels and status words that changed on the pages

Every row is a change made by a commit of this wave. "Before" is the text on the base branch (fix-r13-2026-12-25). No page was opened in a real browser here (UNVERIFIED for all rows):
the texts below were read from the scripts and from the DOM tests, not from a screen.

## Changed words

| Page | Where | Before | After | Finding |
| --- | --- | --- | --- | --- |
| pedigree.html | refusal E_PED_MULTIPLE_FAMILIES, in the list under the paste box | the rows name more than one family; send one family per case | the rows name more than one family; give one family per case | VER24-IMP77-004 |
| pedigree.html | every refusal of the code E_ID_SHAPE, after the row or column place | (nothing after the place) | one fixed sentence is added: Rename each person to P, F, M or S1 to S99, and the family to a short code such as FAM1. | VER24-IMP77-002 |
| pedigree.html | message under the paste box after a successful read | Read N people. Choose the proband to finish. | Read N people. [notes, only when there are any] Choose the proband to finish. The notes are counts and never values: "N sex value(s) was/were not recognised and is/are read as not stated.", "N phenotype value(s) was/were not recognised and is/are read as status unknown.", "N row(s) had more than six columns; the extra columns were ignored." | VER24-IMP77-003 |
| pedigree.html | new refusal E_PED_TOO_LONG, same list | (no such refusal; any length was read) | the text is longer than this page reads (at most 20000 characters). The number is this page's own limit, not a value of the specification (UNVERIFIED) | VER24-IMP77-003 |
| limits.html | line "wording" of the page checks, state pass | Stand-in wording check: no line was flagged. The production check is the shared lint of F2b, not this page. | Stand-in wording check: no line was flagged. It lets a flagged word through when a negator such as not or no stands within 60 characters, and it has no check for instructions to stop a medicine. The production check is the shared lint of F2b, not this page. | VER24-IMP78-005 |
| limits.html | refusal of a line that fails the stand-in wording check: "A line fails the stand-in wording check (families); the line is not shown." | the list of families could not hold safety_claim | the family safety_claim (the words safe and safely) can now appear in the list of families; the sentence itself is unchanged | VER24-IMP78-005 |
| board.html | name (aria-label, read by a screen reader, not shown) of the scroll region of the roadmap table | Steps and roadmap status | Steps and roadmap status, table | V17-IMP35-003 |

## Changed where a sentence is shown, with no change of words

- board.html, V17-IMP35-001: when the data script is missing, does not parse or leaves no data, the page now shows the sentence it already had for data that failed its own check: "This page
  could not start: its embedded data failed its own check. Nothing was loaded. Research use only." Before, the page showed nothing in that case. No new words.
- board.html, V17-IMP35-002: data that lacks a table the page looks up (a message field, a state, a status, a part label, the run controls, the roadmap, the summary, the cards) now shows
  the same could-not-start sentence instead of failing later. No new words.
- board.html, V17-IMP35-005: the four table captions keep their words (Parts of the SI1 design and their state in this preview. / Eight card states. Every state has a text label and a
  border style. / Every step of the roadmap, its status there and whether this page connects to it. Source: web/data/roadmap.json, as of the date in the data. / Messages of the SI1
  register: id, where it comes from, code, text, status today and the register's note.). Each is now a paragraph above its scroll region and names the table through aria-labelledby;
  before, it was the caption element inside the region.

## Changed behaviour with no visible word

- limits.html, VER24-IMP78-002: a file with an extra top-level key that starts with an underscore (other than _label) is now refused as an extra field, like any other extra key; a key
  named __proto__ is counted in the output hash. The refusal sentences are the ones that already existed.
- pedigree.css, VER24-IMP77-006: the selects of the people table keep at least 6rem of width at 320 px (UNVERIFIED in a browser).
- tests of the curation and limits pages, VER24-IMP78-004 and SEC03-014: the opt-in print tests start Chrome with name lookups refused except loopback and no proxy, and the jsdom search
  no longer looks in a temporary folder. No page word.
