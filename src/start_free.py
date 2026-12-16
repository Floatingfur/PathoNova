"""Offline-only Windows entry point. Never select an atlas from the host."""
import sys

if __name__ == '__main__':
    from study_app import main
    sys.exit(main(free=True))
