"""
API路由模块
"""

from flask import Blueprint

graph_bp = Blueprint('graph', __name__)
simulation_bp = Blueprint('simulation', __name__)
report_bp = Blueprint('report', __name__)
chat_bp = Blueprint('chat', __name__)
project_bp = Blueprint('project', __name__)
workflow_bp = Blueprint('workflow', __name__)

from . import graph  # noqa: E402, F401
from . import simulation  # noqa: E402, F401
from . import report  # noqa: E402, F401
from . import chat  # noqa: E402, F401
from . import project  # noqa: E402, F401
from . import workflow  # noqa: E402, F401

# Account-system endpoints (Privy-based). Imported here so
# create_app() can register them without changing its blueprint list.
from .auth import auth_bp  # noqa: E402, F401
from .dashboard import dashboard_bp  # noqa: E402, F401

# Population / survey simulation endpoints (Aaru-style subsystem).
from .panel import panel_bp  # noqa: E402, F401

# Read-only admin analytics console (users / runs / reports).
from .admin import admin_bp  # noqa: E402, F401

# Public Plaza feed & publishing (Loka World 2.0).
from .plaza import plaza_bp  # noqa: E402, F401
