"""Import every module's models here so Alembic autogenerate sees them."""

# Plain module imports (not `from … import`): module models import app.models.base, so names
# would hit a half-initialised module on a circular import.
import app.modules.audit.models
import app.modules.consents.models
import app.modules.content.models
import app.modules.notes.models
import app.modules.profiles.models
import app.modules.sync.models
import app.modules.users.models  # noqa: F401
from app.models.base import Base

__all__ = ["Base"]
