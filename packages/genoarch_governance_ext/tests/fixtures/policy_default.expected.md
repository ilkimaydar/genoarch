SYNTHETIC, not a real person

# Data classes and retention (policy text, plan v1 draft)

Research use only. This software records statements and checks rules; it gives no legal advice and decides nothing about a person's care.

Status: DEFAULT_ASSUMED under D-SF2-3 option C, D-SF2-4 option a and D-SF2-2 (3 years). The owner has not decided; a person reviews this text before use.

| Class | Name | Holds | Kept in release R1 | Ends by | Days |
| --- | --- | --- | --- | --- | --- |
| C0 | never stored | raw uploads; filenames; header text | none | sandbox discard | - |
| C1 | session only | variants; genotypes; M1 keys | session | tab close, 1 hour | - |
| C2 | case content | CaseSpec; outputs; prov_event; label; reports | 30 days | purge function | 30 |
| C3 | derived caches | api_cache entries built from case queries | at most C2 | purge or TTL | 30 |
| C4 | governance | audit chain; receipts; approvals | 3 years (my pick) | archive prefix after anchor | 1095 |
| C5 | operations logs | application and database logs, no bodies | 30 days (A9) | expiry | 30 |

## S02 data classes

| S02 class | Store class | S02 items | Basis | Status |
| --- | --- | --- | --- | --- |
| D0 | C0 | raw bytes, filename, header free text | SF2 4.3 row C0 names S02 D0 | SPEC_NAMED |
| D1 | C1 | variants, genotypes, ROH segments, sketches, chrY records | SF2 4.3 row C1 names S02 D1 (variants, genotypes); the other D1 items are S02 4.1 wording | SPEC_NAMED |
| D2 | C2 | S02Report aggregates | reading: SF2 4.3 row C2 holds outputs and reports; SF2 does not name D2 | READING_UNVERIFIED |
| D3 | C3 | public reference assets, cached | reading: SF2 4.3 row C3 is a cache; SF2 does not name D3, and D3 is public data that is not built from case queries | READING_UNVERIFIED |

## Notice (D-SF2-4 option a)

Do not enter information that identifies a person. The hosting terms read for this plan bar protected health information without a signed agreement, so identifiable data is kept to a minimum and raw uploads are discarded in the sandbox. Counsel has not reviewed this wording.
