"""Key handling: the `CredentialSource` protocol and its three implementations (session-only user key, platform-held key, none).

The rule of this module is that a key leaves it in exactly one way: `authorise(headers)`, called by a transport at the moment it sends. A key is never
stored in a request or response envelope, never written to a log, never put in an exception message, and cannot be pickled, copied, serialised to JSON
or printed: `SecretValue` raises or shows `<redacted>` for each of those. tests/test_credentials.py runs a canary key through the whole adapter flow and
fails if it shows up anywhere but the header the injected transport receives.

What this does not do: it creates no key, signs in nowhere and reads no environment variable or file. A key arrives as an argument (a session key
typed by the user, SF2 section 4.4 option M1) or through a getter the caller injects (the platform's own key). This protects against accidents, not
against code that deliberately reaches into an object.
"""
from __future__ import annotations

import re
from typing import Any, Callable, List, MutableMapping, NoReturn, Optional, Protocol, Tuple, runtime_checkable

from ._base import StrictModel
from .errors import CredentialError
from .vocab import CredentialKind

REDACTED = "<redacted>"
_PROVIDER = re.compile(r"^[a-z][a-z0-9_]{1,31}$")


class SecretValue:
    """Holds one secret string. Printing, formatting, pickling, copying and JSON encoding all refuse or show `<redacted>`."""

    __slots__ = ("_secret",)

    def __init__(self, secret: str) -> None:
        if not isinstance(secret, str) or not secret.strip():
            raise CredentialError("a credential must be a non-empty string")
        object.__setattr__(self, "_secret", secret)

    def reveal(self) -> str:
        """The secret itself. Only a transport should call this, at send time."""
        return object.__getattribute__(self, "_secret")

    def __setattr__(self, name: str, value: Any) -> None:
        raise CredentialError("a credential is immutable")

    def __repr__(self) -> str:
        return f"SecretValue({REDACTED})"

    def __str__(self) -> str:
        return REDACTED

    def __format__(self, spec: str) -> str:
        return REDACTED

    def __reduce__(self) -> NoReturn:
        raise CredentialError("a credential cannot be pickled")

    def __reduce_ex__(self, protocol: int) -> NoReturn:
        raise CredentialError("a credential cannot be pickled")

    def __copy__(self) -> NoReturn:
        raise CredentialError("a credential cannot be copied")

    def __deepcopy__(self, memo: Any) -> NoReturn:
        raise CredentialError("a credential cannot be copied")

    def __eq__(self, other: object) -> bool:
        return self is other

    def __hash__(self) -> int:
        return id(self)

    def __bool__(self) -> bool:
        return True


class CredentialRef(StrictModel):
    """What an envelope may say about a credential: its kind and provider, and the id of the key event. Never the key, never a hash of it."""

    kind: CredentialKind
    provider: Optional[str] = None
    key_id: Optional[str] = None


class KeyEvent(StrictModel):
    """SF2 section 4.4: key.store, key.use, key.revoke and key.use_denied carry the provider, a key id and a purpose, and never the key."""

    event: str
    provider: Optional[str]
    key_id: str
    purpose: str


@runtime_checkable
class CredentialSource(Protocol):
    """Where a call's credential comes from. A source reports whether it has a key and writes it into request headers at send time, nowhere else."""

    @property
    def kind(self) -> CredentialKind: ...

    @property
    def provider(self) -> Optional[str]: ...

    def available(self) -> bool: ...

    def authorise(self, headers: MutableMapping[str, str], *, header: str = "Authorization", scheme: str = "Bearer", purpose: str = "model_call") -> None: ...

    def reference(self) -> CredentialRef: ...


def _check_provider(provider: Optional[str]) -> Optional[str]:
    if provider is not None and not _PROVIDER.match(provider):
        raise CredentialError("the provider name must be a lower-case token")
    return provider


def _write_header(headers: MutableMapping[str, str], header: str, scheme: str, secret: str) -> None:
    headers[header] = f"{scheme} {secret}" if scheme else secret


class NoCredential:
    """No key: for models that need none (a local table, open weights)."""

    kind = CredentialKind.NONE
    provider: Optional[str] = None

    def available(self) -> bool:
        return False

    def authorise(self, headers: MutableMapping[str, str], *, header: str = "Authorization", scheme: str = "Bearer", purpose: str = "model_call") -> None:
        return None

    def reference(self) -> CredentialRef:
        return CredentialRef(kind=CredentialKind.NONE)

    def __repr__(self) -> str:
        return "NoCredential()"


class SessionUserKey:
    """The end user's own key, held in memory for one session (SF2 section 4.4, option M1) and revoked when the session ends."""

    kind = CredentialKind.SESSION_USER_KEY

    def __init__(self, provider: str, secret: str, *, key_id: str = "k1") -> None:
        self._provider = _check_provider(provider)
        self._secret: Optional[SecretValue] = SecretValue(secret)
        self._key_id = key_id if re.match(r"^[A-Za-z0-9_-]{1,32}$", key_id) else "k1"
        self._events: List[KeyEvent] = [KeyEvent(event="key.store", provider=self._provider, key_id=self._key_id, purpose="session")]

    @property
    def provider(self) -> Optional[str]:
        return self._provider

    def available(self) -> bool:
        return self._secret is not None

    def authorise(self, headers: MutableMapping[str, str], *, header: str = "Authorization", scheme: str = "Bearer", purpose: str = "model_call") -> None:
        if self._secret is None:
            self._events.append(KeyEvent(event="key.use_denied", provider=self._provider, key_id=self._key_id, purpose=purpose))
            raise CredentialError("the session key has been revoked")
        self._events.append(KeyEvent(event="key.use", provider=self._provider, key_id=self._key_id, purpose=purpose))
        _write_header(headers, header, scheme, self._secret.reveal())

    def revoke(self) -> None:
        """Drop the key. A revoked source never authorises again."""
        if self._secret is not None:
            self._secret = None
            self._events.append(KeyEvent(event="key.revoke", provider=self._provider, key_id=self._key_id, purpose="session"))

    def events(self) -> Tuple[KeyEvent, ...]:
        return tuple(self._events)

    def reference(self) -> CredentialRef:
        return CredentialRef(kind=self.kind, provider=self._provider, key_id=self._key_id)

    def __repr__(self) -> str:
        return f"SessionUserKey(provider={self._provider!r}, key={REDACTED})"

    __str__ = __repr__

    def __reduce__(self) -> NoReturn:
        raise CredentialError("a credential source cannot be pickled")

    def __copy__(self) -> NoReturn:
        raise CredentialError("a credential source cannot be copied")

    def __deepcopy__(self, memo: Any) -> NoReturn:
        raise CredentialError("a credential source cannot be copied")


class PlatformHeldKey:
    """A key the platform owns (for example its paid Gemini project). It is fetched through an injected getter at send time and never kept here."""

    kind = CredentialKind.PLATFORM_HELD

    def __init__(self, provider: str, getter: Callable[[], str], *, key_id: str = "p1") -> None:
        self._provider = _check_provider(provider)
        self._getter = getter
        self._key_id = key_id if re.match(r"^[A-Za-z0-9_-]{1,32}$", key_id) else "p1"

    @property
    def provider(self) -> Optional[str]:
        return self._provider

    def available(self) -> bool:
        try:
            value = self._getter()
        except Exception:  # noqa: BLE001 - a failing getter means no key; the failure text is never kept
            return False
        return isinstance(value, str) and bool(value.strip())  # the same test as SecretValue, so available() and authorise() agree

    def authorise(self, headers: MutableMapping[str, str], *, header: str = "Authorization", scheme: str = "Bearer", purpose: str = "model_call") -> None:
        try:
            secret = self._getter()
        except Exception:  # noqa: BLE001 - the getter's own message could contain the key; it is dropped
            raise CredentialError("the platform key getter failed") from None
        value = SecretValue(secret)
        _write_header(headers, header, scheme, value.reveal())

    def reference(self) -> CredentialRef:
        return CredentialRef(kind=self.kind, provider=self._provider, key_id=self._key_id)

    def __repr__(self) -> str:
        return f"PlatformHeldKey(provider={self._provider!r}, key={REDACTED})"

    __str__ = __repr__

    def __reduce__(self) -> NoReturn:
        raise CredentialError("a credential source cannot be pickled")

    def __copy__(self) -> NoReturn:
        raise CredentialError("a credential source cannot be copied")

    def __deepcopy__(self, memo: Any) -> NoReturn:
        raise CredentialError("a credential source cannot be copied")
