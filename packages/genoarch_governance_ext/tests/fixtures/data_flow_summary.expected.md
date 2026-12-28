SYNTHETIC, not a real person

# Data flow summary (F1a, rendered from the record schema)

SYNTHETIC, not a real person. Research use only. This software records statements and checks rules; it gives no legal advice and decides nothing about a person's care.

A template for a researcher to adapt and take to their own board. It is not a board determination and not a statement about any real deployment. Statements about the platform describe the plan v1 design and must be confirmed against the deployed build before anything is submitted. Square brackets are for people to fill in.

## 1. Data classes of a case

Classes in the record schema: C0, C1, C2, C3. If unsure, choose the higher class; the platform never lowers a class.

| Class | Computed or stored on this deployment's servers? |
| --- | --- |
| C0 | yes |
| C1 | yes |
| C2 | no, stays in the browser or a local app |
| C3 | no, stays in the browser or a local app |

## 2. What the egress levels mean

- E0: nothing leaves the device; the default for every case
- E1: public region- or gene-level data are fetched and joined on the device; no case data are sent
- E2: variant-level queries go to named public services; each call is listed in a ledger the researcher can see; no genotype-level data are sent
- E3: case data go to a platform worker; for open-consent test data or institution-hosted deployments, and off in the public prototype
- On this deployment (public_prototype) level E3 is off.

## 3. What the retention classes mean

- R0: nothing is stored on a server; a sealed bundle stays with the researcher
- R1: stored at most 30 days, then deleted
- R2: stored at most 365 days; for C1 only with a retention determination
- R3: stored at most 1,095 days; public or synthetic cases only

Rules of the record schema that fix these caps:

| Rule | Statement |
| --- | --- |
| INV-06 | hosted prototype keeps C2 and C3 local: egress at most E1 and nothing retained |
| INV-07 | hosted prototype caps C1 at E2 |
| INV-08a | R0 means no server persistence |
| INV-08b | R1 is at most 30 days |
| INV-08c | R2 is at most 365 days |
| INV-08d | R3 is at most 1095 days |
| INV-09a | R2 is for C0 or C1 only |
| INV-09b | R3 is for C0 only |
| INV-09c | R2 on C1 needs a retention determination reference |
| INV-10 | controlled-access data: register entry, not hosted public, E0, R0, no hosted models, no processors, no sharing |
| INV-16 | hosted generative models count as E3 egress |

## 4. Where each kind of stored item ends up (platform store classes, DEFAULT_ASSUMED, owner decisions pending)

| Store class | Name | Kept | Ends by |
| --- | --- | --- | --- |
| C0 | never stored | none | sandbox discard |
| C1 | session only | session | tab close, 1 hour |
| C2 | case content | 30 days | purge function |
| C3 | derived caches | at most C2 | purge or TTL |
| C4 | governance | 3 years (my pick) | archive prefix after anchor |
| C5 | operations logs | 30 days (A9) | expiry |

## 5. Who can see case content

| Party | Can see case content? | Basis for the answer |
| --- | --- | --- |
| Study team | [yes or no] | [protocol section] |
| Platform operator | [confirm with the operator in writing] | [operator statement and date] |
| Third-party services | [confirm per service] | [terms read on date] |

## 6. Logging

The plan v1 design is that the audit log holds identifiers, hashes and decision codes and no case content. [Confirm against the deployed build.]

## 7. Deployment profile

- name: public_prototype
- retention model (D-SF1-2, DEFAULT_ASSUMED): option a
- operator use of submissions (D-SF1-3, DEFAULT_ASSUMED): never_until_protocol_approved
