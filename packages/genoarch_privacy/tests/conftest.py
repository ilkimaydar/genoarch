"""Session fixtures: the detectors over the repository's own label table are built once (a few seconds); most tests use the small synthetic table."""
import pytest

from genoarch_privacy import default_context, load_fixture_corpus, make_context, synthetic_label_table


@pytest.fixture(scope="session")
def real_ctx():
    """Detectors over the repository's HPO-derived label table. Skipped when this is not a source checkout."""
    from genoarch_privacy.labels import repository_index_path

    if repository_index_path() is None:
        pytest.skip("the repository index web/data/index.json.gz is not available")
    return default_context()


@pytest.fixture(scope="session")
def syn_ctx():
    return make_context(table=synthetic_label_table())


@pytest.fixture(scope="session")
def corpus():
    return load_fixture_corpus()
