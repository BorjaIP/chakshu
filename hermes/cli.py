"""Console entry point: `chakshu ask "…"`, installed from this package."""

from .recall import main

__all__ = ["main"]

if __name__ == "__main__":
    raise SystemExit(main())
