import os

from hypothesis import settings

# `HYPOTHESIS_PROFILE=thorough` runs 50 times as many generated cases.
settings.register_profile("default", max_examples=100)
settings.register_profile("thorough", max_examples=5000, deadline=None)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "default"))
