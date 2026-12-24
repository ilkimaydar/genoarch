"""Re-record fixtures and diff them against the committed ones. For the owner to run where the network is open (Colab, a laptop).

    GENOARCH_ALLOW_NETWORK=1 python packages/genoarch_connectors/scripts/refresh_fixtures.py --list
    GENOARCH_ALLOW_NETWORK=1 python packages/genoarch_connectors/scripts/refresh_fixtures.py --only ncbi_esearch_pubmed_fbn1_aortic
    GENOARCH_ALLOW_NETWORK=1 python packages/genoarch_connectors/scripts/refresh_fixtures.py --write

Without --write nothing is written. Without GENOARCH_ALLOW_NETWORK=1 nothing is sent (--list needs neither). The request budget defaults to two per entry.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from genoarch_connectors.refresh import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
