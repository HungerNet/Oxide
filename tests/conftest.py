import os
import tempfile

# Keep test runs away from /home/container.
os.environ.setdefault('OXIDE_CONFIG_DIR', tempfile.mkdtemp(prefix='oxide-tests-'))

from oxide.settings import settings

settings.load()
