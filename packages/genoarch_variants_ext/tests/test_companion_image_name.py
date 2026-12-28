"""VER20-19, the image part: an image name that starts with a dash would be read by `docker run` as a flag, so it is refused.

The other half of the finding, an allow list of flags in place of the deny list, is not built (see the README). Every input is SYNTHETIC.
"""

import pytest
from genoarch_variants_ext import IngestError, docker_run_argv


@pytest.mark.parametrize("image", ["--network=host", "-p", "-v", "--privileged", "-"])
def test_an_image_name_that_starts_with_a_dash_is_refused_because_docker_would_read_it_as_a_flag(image):
    with pytest.raises(IngestError) as caught:
        docker_run_argv(image, "IN", "OUT")
    assert caught.value.code == "DOCKER_IMAGE_INVALID" and image not in str(caught.value)


@pytest.mark.parametrize("image", ["img", "my-img", "registry.example/team/my-img:1.0"])
def test_an_image_name_with_a_dash_inside_still_passes(image):
    assert docker_run_argv(image, "IN", "OUT")[-1] == image
