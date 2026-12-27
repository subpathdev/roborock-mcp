import os

# The release is the git tag (CI); the image build passes it in.
__version__ = os.environ.get("VERSION", "dev")
