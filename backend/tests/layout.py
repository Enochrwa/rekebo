"""Where shared files live: inside the monorepo, or in the exported backend repository."""

from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND if (BACKEND / "infra").is_dir() else BACKEND.parent
_vendored = BACKEND / "contract" / "fixtures"
FIXTURES = _vendored if _vendored.is_dir() else BACKEND.parent / "packages/validators/fixtures"
