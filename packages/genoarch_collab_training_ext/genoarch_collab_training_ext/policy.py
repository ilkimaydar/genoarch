"""Labelled defaults over `genoarch_review` for SL08 backlog tasks 3, 7 and 11 (owner decisions D-SL08-4, D-SL08-2, D-SL08-6).

The state machine, the four-eyes rule, the bound hash, the read-only grants and the exports were built in IMP48 and are used by import. This module holds the
choices that those tasks leave to the owner, built to the spec's recommended default and labelled `DEFAULT_ASSUMED` (R13 brief item 9):

* D-SL08-4: the owner locks (the permission matrix of SL08 2.3 already says so); single-reader sign-off is allowed only in a workspace of at most
  `ExtSettings.single_reader_up_to_members` members (default 1), and a single-reader sign-off is labelled as such by the review package.
* D-SL08-2: bearer-link sharing is off (`ExtSettings.link_sharing`, passed to the share registry).
* D-SL08-6 (RO-Crate version): the spec lists two options and no recommended default, so no default is assumed here; the export functions of the review
package take
  the version as a parameter.
"""

from __future__ import annotations

from typing import Optional

from genoarch_review import AuditChain, ReviewPolicy, ShareRegistry

from .settings import DefaultLabel, ExtSettings

__all__ = ["review_policy_for", "share_registry_for"]


def review_policy_for(workspace_members: int, settings: ExtSettings = ExtSettings()) -> tuple[ReviewPolicy, tuple[DefaultLabel, ...]]:
    """The review policy for a workspace of this size, with the `DEFAULT_ASSUMED` label of D-SL08-4 (`single_reader_ok` only up to the limit)."""
    if isinstance(workspace_members, bool) or not isinstance(workspace_members, int) or workspace_members < 1:
        raise ValueError("a workspace has at least one member")
    single = workspace_members <= settings.single_reader_up_to_members
    policy = ReviewPolicy(policy_id="policy_single_reader" if single else "policy_two_readers", single_reader_ok=single)
    return policy, settings.labels("D-SL08-4")


def share_registry_for(settings: ExtSettings = ExtSettings(), audit: Optional[AuditChain] = None) -> tuple[ShareRegistry, tuple[DefaultLabel, ...]]:
    """A share registry whose link-sharing flag follows the settings (default off), with the `DEFAULT_ASSUMED` label of D-SL08-2."""
    return ShareRegistry(audit=audit, link_sharing=settings.link_sharing), settings.labels("D-SL08-2")
