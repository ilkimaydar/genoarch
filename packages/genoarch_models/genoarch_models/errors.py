"""Error types of the model adapter layer.

Every message here is built from identifiers and field paths only. None of them ever echoes a request payload, a response body or a
credential, so a message is safe to log (the canary-key test in tests/test_credentials.py holds this to account).
"""


class ModelsError(Exception):
    """Base class of every error this package raises on purpose."""


class RegistryError(ModelsError):
    """The model registry data is malformed or inconsistent. The message names fields, never values."""


class UnknownModelError(ModelsError):
    """A model id is not in the registry."""


class AdapterInputError(ModelsError):
    """An adapter refused its input. The message lists field paths and rule names, never the offending values."""


class ResponseParseError(ModelsError):
    """A provider response did not have the shape the adapter reads. The message lists key names, never values."""


class CredentialError(ModelsError):
    """A credential was misused (empty, serialised, copied). The message never contains the credential."""


class TransportError(ModelsError):
    """Base class of transport-level refusals and failures."""


class NetworkDisabledError(TransportError):
    """The guarded transport refused because GENOARCH_ALLOW_NETWORK=1 is not set."""


class NoLiveTransportError(TransportError):
    """Network use was allowed but no transport was injected. This package contains no network code of its own."""


class ReplayMissError(TransportError):
    """The replay transport has no recorded response for the request it was given."""


class EstimateError(ModelsError):
    """The cost estimator was asked for something it has no row for (an unknown flavor, step or tier). The message names the kind of thing, never a value."""
