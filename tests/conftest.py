import os
import tempfile

# Oxide loads its settings on import; keep test runs away from /home/container.
os.environ.setdefault('OXIDE_CONFIG_DIR', tempfile.mkdtemp(prefix='oxide-tests-'))
