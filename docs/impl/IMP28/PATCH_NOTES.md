# IMP28 patch notes: changes proposed to files outside the IMP28 package

IMP28 added only `packages/genoarch_mechanism/` and this note. Nothing below is needed for a green branch: every test runs on replay fixtures. The items are
what a live run, or CI over the new package, would need. They are proposals, edited nowhere, unverified.

1. **Live host allow-list** (`packages/genoarch_connectors/genoarch_connectors/hosts.py`, `HOST_INTERVALS_S`, which `default_live_transport` also uses as the
   allow-list). The Step 6 adapters send to hosts the table does not hold: `gtexportal.org`, `www.proteinatlas.org` and the release hosts `v24.proteinatlas.org`
   to `v26.proteinatlas.org` (exact names; the release host names are UNVERIFIED, see the HPA policy), `string-db.org`, `www.alliancegenome.org`,
   `api.genome.ucsc.edu`. A gap of 1.0 second per host is this package's pick (its policies say "limits UNVERIFIED"). Without the entries a live transport
   refuses these hosts; with them it still refuses unless `GENOARCH_ALLOW_NETWORK=1`. The terms of GTEx are not read (the official pages are robots-disallowed),
   so a human reads them before GTEx is added (specification section 3, backlog task 2).
2. **CI and Makefile.** Add `packages/genoarch_mechanism` to the package test targets, beside the other packages, if CI runs packages by path. The suite needs
   Python 3.10 or newer, `pydantic`, and (for the property tests) `hypothesis`, which it skips when absent.
3. **Shared adapter registry.** The seven adapters live in `genoarch_mechanism.sources` and are not entered in the `genoarch_connectors` registry, so
   `genoarch_connectors.registry.all_policies()` does not list them. Entering them there is a change to a shared package.
