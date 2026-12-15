import sys

from .cli import main

# The guard matters: worker processes may re-import this module.
if __name__ == "__main__":
    sys.exit(main())
