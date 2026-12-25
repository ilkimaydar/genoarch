"""The reference-bundle builder of F6d, from publisher-file fixtures only (task SX2-14, the part R12 left out).

DEFAULT_ASSUMED SX2-D5(b) and OD-018. SX2-D5 asks who distributes the bundle; the recommended option (b) is "site-built from publisher files only", until
OD-018 and the class U terms are read. So by default every file of the manifest is ``site_fetches_from_publisher``, whatever its class. Option (a) ("platform
download of classes A and B plus site-built rest") is the value ``platform_ab`` of ``distribution``: only then do class A and B files become
``platform_mirror`` (SX2 section 4, F6d item 3: the platform mirrors A and B only). A class C, D or U file is never a platform mirror under either value.

LICENCE: the class letters are an input, never a guess. ``genoarch_runpolicy.build_manifest`` already refuses a file with no class. OD-018 (gnomAD terms)
holds the default ``C`` until a human reads the policies page and counsel agrees; ``DEFAULT_CLASSES`` carries that one entry under the resource id the
caller uses, and every other id the table lacks is ``U`` (unread), not ``A``. This builder reads bytes the caller already holds: it fetches nothing, reads no
provider terms and opens no network connection, so every licence reading stays UNVERIFIED.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Mapping, Sequence, Tuple

from genoarch_runpolicy import BundleManifest, build_manifest, check_bundle, mirror_violations
from genoarch_runpolicy.bundle import MIRRORED_CLASSES

from .decisions import label

DISTRIBUTIONS = ("site_built", "platform_ab")
DISTRIBUTION = "site_built"  # SX2-D5 option b (the default); "platform_ab" is option a
UNREAD_CLASS = "U"
DEFAULT_CLASSES: Mapping[str, str] = {"gnomad": "C"}  # OD-018: class C until read; redistribute no derived tables
PUBLISHER = "site_fetches_from_publisher"
MIRROR = "platform_mirror"


@dataclass(frozen=True)
class PublisherFile:
    """One file as the site holds it: its name, the resource it belongs to and its bytes (a test passes a SYNTHETIC stand-in)."""

    name: str
    resource_id: str
    content: bytes


@dataclass(frozen=True)
class BuiltBundle:
    """The manifest, the class and source of each file, the files whose class was not read, and the labels."""

    manifest: BundleManifest
    distribution: str
    classes: Mapping[str, str]
    unread: Tuple[str, ...]
    labels: Tuple[str, ...]

    def source_counts(self) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for entry in self.manifest.files:
            counts[entry.source] = counts.get(entry.source, 0) + 1
        return {k: counts[k] for k in sorted(counts)}


def build_site_bundle(
    files: Sequence[PublisherFile], bundle_asof: str, *, classes: Mapping[str, str] = DEFAULT_CLASSES, distribution: str = DISTRIBUTION, label_text: str = ""
) -> BuiltBundle:
    """Build the manifest for ``files``. Two files with one name, an unknown ``distribution`` or a class letter outside A to D and U raise ValueError."""
    if distribution not in DISTRIBUTIONS:
        raise ValueError("distribution must be one of %s" % (DISTRIBUTIONS,))
    names = [f.name for f in files]
    if len(set(names)) != len(names):
        raise ValueError("two files have one name")
    held: Dict[str, bytes] = {}
    meta: Dict[str, Tuple[str, str]] = {}
    letters: Dict[str, str] = {}
    unread = []
    for f in files:
        letter = classes.get(f.resource_id, UNREAD_CLASS)
        if letter not in ("A", "B", "C", "D", "U"):
            raise ValueError("a licence class is one of A, B, C, D, U")
        if f.resource_id not in classes:
            unread.append(f.name)
        source = MIRROR if distribution == "platform_ab" and letter in MIRRORED_CLASSES else PUBLISHER
        held[f.name] = f.content
        meta[f.name] = (letter, source)
        letters[f.name] = letter
    manifest = build_manifest(held, meta, bundle_asof, label_text or None)
    if mirror_violations(manifest.model_dump()):
        raise ValueError("a file of class C, D or U was marked as a platform mirror")
    marks = (label("SX2-D5"), label("OD-018"))
    return BuiltBundle(manifest, distribution, dict(sorted(letters.items())), tuple(sorted(unread)), marks)


def verify_built(bundle: BuiltBundle, files: Sequence[PublisherFile]) -> bool:
    """True when the bytes held match the manifest (the start-time check of ``genoarch_runpolicy``, run on the builder's own output)."""
    return check_bundle(bundle.manifest, {f.name: f.content for f in files}).start
