# Security policy

Genoarch is research software, for research use only. It is not a medical device. The website analyzes Human Phenotype Ontology
(HPO) terms inside your browser and loads nothing from other hosts; the optional API does not store the terms it receives (see the
Legal page of the website). There are no user accounts.

## Supported versions

Fixes go to the latest commit on `main`, which is the website, and to the newest tagged release once one exists. No tag exists yet.

## Reporting a vulnerability

Please do not open a public issue for a security problem, and do not post exploit details in public.

Private reporting route: open the Security tab of this repository and choose "Report a vulnerability". Do not open a public
issue for it. This route is the one the public `main` branch already names; it exists only while GitHub private vulnerability
reporting is switched on in the repository settings. **[PLACEHOLDER: the owner confirms that private vulnerability reporting is
on; whether it is on was not verified when this text was merged.]** This file deliberately contains no e-mail address.

If the "Report a vulnerability" button is not shown, open a public issue titled "Security contact request" that contains no
technical details, and the owner will arrange a private channel.

A useful report names the affected file or page, the steps to reproduce with synthetic data only, the version or commit, and the
impact you expect. Never send real patient data.

Maintenance is on a best-effort basis. No response time is promised.

## Scope

In scope: the code in this repository, its build and deployment workflows, and the website built from it.

Out of scope: third-party data sources and services (the HPO project, GitHub, Hugging Face), and any clinical use of the output,
which is not permitted. A wrong or overstated research claim is not a security problem; use the "Data, claim or literature report"
issue form for it.

## If a secret has reached the repository

Treat it as leaked from the moment it was pushed. Deleting the line in a later commit does not remove it from the history.

1. Revoke or rotate it at the service that issued it. Do this first.
2. Tell the owner through the private route above, not in a public issue, and say which file and commit.
3. Only the owner decides whether the history is rewritten; a rewrite breaks every clone, so it is the last step, not the first.

## What the repository does to protect itself

* Tests in `tests/guards/` fail on a credential-shaped string, an e-mail address or an institutional proxy address in any tracked
  file, on any remote resource in the website, and on any import in `core/` other than the standard library and numpy.
* Python packages are pinned with hashes in `requirements.lock` and `requirements-dev.lock`, and workflow drafts install them with
  `--require-hashes`.
* Workflow drafts in `infra/drafts/` use a read-only token by default, give write access to one job at a time, pin third-party
  actions by commit, and never use `pull_request_target`. A draft has no effect until the owner copies it into
  `.github/workflows/`.
* Settings that only the owner can switch on (two-factor sign-in, secret push protection, Dependabot, the branch ruleset, private
  vulnerability reporting) are listed by `python scripts/owner_settings_checklist.py`. Whether each one is on is not recorded in
  this repository.
