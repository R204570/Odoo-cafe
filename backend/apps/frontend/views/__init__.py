"""Frontend views, split by domain.

Re-exports every view so ``from apps.frontend import views`` and
``views.SomeView`` keep working exactly as before the split.
"""
from .common import *  # noqa: F401,F403
from .auth import *  # noqa: F401,F403
from .dashboard import *  # noqa: F401,F403
from .orders import *  # noqa: F401,F403
from .products import *  # noqa: F401,F403
from .customers import *  # noqa: F401,F403
from .users import *  # noqa: F401,F403
from .analytics import *  # noqa: F401,F403
from .customer import *  # noqa: F401,F403
from .kitchen import *  # noqa: F401,F403
from .tables import *  # noqa: F401,F403
