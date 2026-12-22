"""
MiroFish Backend - Flask应用工厂
"""

import json
import os
import warnings

# 抑制 multiprocessing resource_tracker 的警告（来自第三方库如 transformers）
# 需要在所有其他导入之前设置
warnings.filterwarnings("ignore", message=".*resource_tracker.*")

from flask import Flask, jsonify, request
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

from .config import Config
from .utils.logger import setup_logger, get_logger


def _install_access_log_filter() -> None:
    """Filter noisy high-frequency polls out of gunicorn / werkzeug
    access logs.

    The frontend polls /api/workflow/run/<id>/status, /timeline, and
    /api/report/generate/status every 2-3s during a run, plus
    docker-compose's healthcheck hits /health every 10s. Each one
    produces a 1-2KB access-log line. After 10 minutes that's a few
    thousand lines drowning out the actually-useful logs.

    We attach a logging.Filter to BOTH gunicorn's access logger and
    werkzeug's (used in dev mode) that drops records whose request
    line matches one of the noise patterns. Mutating logs (POST /run
    /api/workflow/run/start) and one-shot fetches (/api/dashboard,
    /api/project/<id>/data) still get logged.
    """
    import logging
    import re

    NOISE_PATTERNS = [
        re.compile(r"GET /health "),
        re.compile(r"GET /api/workflow/run/[^/]+/status "),
        re.compile(r"GET /api/workflow/run/[^/]+/timeline"),
        re.compile(r"POST /api/report/generate/status "),
        re.compile(r"GET /api/simulation/prepare/status "),
        re.compile(r"GET /api/graph/task/"),
    ]

    class _NoisyAccessFilter(logging.Filter):
        def filter(self, record: logging.LogRecord) -> bool:
            try:
                msg = record.getMessage()
            except Exception:
                return True
            for pat in NOISE_PATTERNS:
                if pat.search(msg):
                    return False  # drop
            return True

    flt = _NoisyAccessFilter()
    for name in ("gunicorn.access", "werkzeug"):
        lg = logging.getLogger(name)
        # Avoid stacking duplicate filters across reloads
        if not any(isinstance(f, _NoisyAccessFilter) for f in lg.filters):
            lg.addFilter(flt)


def create_app(config_class=Config):
    """Flask应用工厂函数"""
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Quiet down the access log before anything starts handling requests
    # — otherwise polling endpoints flood docker logs and you can't see
    # the actually-interesting workflow / report chatter.
    _install_access_log_filter()
    
    # 设置JSON编码：确保中文直接显示（而不是 \uXXXX 格式）
    # Flask >= 2.3 使用 app.json.ensure_ascii，旧版本使用 JSON_AS_ASCII 配置
    if hasattr(app, 'json') and hasattr(app.json, 'ensure_ascii'):
        app.json.ensure_ascii = False
    
    # 设置日志
    logger = setup_logger('mirofish')
    
    # 只在 reloader 子进程中打印启动信息（避免 debug 模式下打印两次）
    is_reloader_process = os.environ.get('WERKZEUG_RUN_MAIN') == 'true'
    debug_mode = app.config.get('DEBUG', False)
    should_log_startup = not debug_mode or is_reloader_process
    
    if should_log_startup:
        logger.info("=" * 50)
        logger.info("MiroFish Backend 启动中...")
        logger.info("=" * 50)
    
    # 启用CORS
    CORS(app, resources={r"/api/*": {"origins": "*"}})
    
    # 注册模拟进程清理函数（确保服务器关闭时终止所有模拟进程）
    from .services.simulation_runner import SimulationRunner
    SimulationRunner.register_cleanup()
    if should_log_startup:
        logger.info("已注册模拟进程清理函数")
    
    # 请求日志中间件
    @app.before_request
    def log_request():
        logger = get_logger('mirofish.request')
        logger.debug(f"请求: {request.method} {request.path}")
        if request.content_type and 'json' in request.content_type:
            logger.debug(f"请求体: {request.get_json(silent=True)}")
    
    @app.after_request
    def log_response(response):
        logger = get_logger('mirofish.request')
        logger.debug(f"响应: {response.status_code}")

        # Baseline security headers on every response.
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")

        # Never leak Python tracebacks or raw internal exception strings in
        # production responses (full details are already logged server-side).
        expose_details = (
            app.debug
            or os.environ.get("EXPOSE_ERROR_DETAILS", "0") == "1"
        )
        if not expose_details and response.is_json and response.status_code >= 400:
            try:
                payload = response.get_json(silent=True)
                if isinstance(payload, dict):
                    changed = False
                    if "traceback" in payload:
                        payload.pop("traceback", None)
                        changed = True
                    if response.status_code >= 500 and "error" in payload:
                        payload["error"] = "Internal server error"
                        changed = True
                    if changed:
                        response.set_data(json.dumps(payload, ensure_ascii=False))
            except Exception:
                pass

        return response

    @app.errorhandler(Exception)
    def handle_unexpected_error(err):
        if isinstance(err, HTTPException):
            return jsonify({
                "success": False,
                "error": err.description if err.code and err.code < 500 else "Internal server error",
            }), err.code or 500
        logger.error(f"Unhandled exception on {request.method} {request.path}: {err}", exc_info=True)
        expose_details = (
            app.debug
            or os.environ.get("EXPOSE_ERROR_DETAILS", "0") == "1"
        )
        return jsonify({
            "success": False,
            "error": str(err) if expose_details else "Internal server error",
        }), 500
    
    # 初始化数据库（账户体系 + 项目归属表 + 邀请码表）
    try:
        from .db import init_db
        init_db()
        # Seed any INVITE_CODES env entries as unredeemed rows (idempotent).
        # Must run after tables exist; failure never blocks startup.
        try:
            from .api.auth import seed_invite_codes
            seed_invite_codes()
        except Exception as e:  # noqa: BLE001
            logger.warning(f"invite seed skipped: {e}")
    except Exception as e:
        logger.error(f"DB init failed: {e}", exc_info=True)
        # Continue startup so endpoints that don't need DB still work
        # (e.g. /health) — auth-required endpoints will surface the
        # error per-request.

    # 注册蓝图
    from .api import (graph_bp, simulation_bp, report_bp, chat_bp,
                       project_bp, workflow_bp, auth_bp, dashboard_bp,
                       panel_bp, admin_bp, plaza_bp)
    app.register_blueprint(graph_bp, url_prefix='/api/graph')
    app.register_blueprint(simulation_bp, url_prefix='/api/simulation')
    app.register_blueprint(report_bp, url_prefix='/api/report')
    app.register_blueprint(chat_bp, url_prefix='/api/chat')
    app.register_blueprint(project_bp, url_prefix='/api/project')
    app.register_blueprint(workflow_bp, url_prefix='/api/workflow')
    app.register_blueprint(auth_bp, url_prefix='/api/auth')
    app.register_blueprint(dashboard_bp, url_prefix='/api/dashboard')
    app.register_blueprint(panel_bp, url_prefix='/api/panel')
    app.register_blueprint(admin_bp, url_prefix='/api/admin')
    app.register_blueprint(plaza_bp, url_prefix='/api/plaza')
    
    # 健康检查
    from .services.v2_usage import RUNTIME

    @app.get('/api/health/v2')
    def v2_build():
        return RUNTIME, 200, {'Cache-Control': 'no-store'}

    @app.route('/health')
    def health():
        return {'status': 'ok', 'service': 'MiroFish Backend'}

    # Heal orphaned runs left 'running' on disk by a previous process. On a
    # fresh process the in-memory run registry is empty, so any status file
    # still reading 'running' is a ghost — mark it 'interrupted' so the
    # frontend stops reattaching to it (which caused stale progress to collide
    # with new runs). Best-effort; never blocks startup.
    # Single-worker deployment (gunicorn --workers 1), so at startup NO other
    # worker owns anything: clear stale heartbeats first so a fast restart heals
    # orphans immediately (not after the 120s heartbeat window), kill any sim
    # subprocess a soft reload left running, and start a periodic reconcile so
    # runs whose heartbeat was still fresh at boot get healed once it goes stale.
    try:
        from .services.workflow_executor import (
            reconcile_orphan_runs, start_periodic_reconcile,
        )
        reconcile_orphan_runs(clear_heartbeats=True)
        start_periodic_reconcile()
    except Exception as e:  # pragma: no cover
        logger.warning(f"orphan-run reconcile skipped: {e}")
    try:
        from .services.simulation_runner import SimulationRunner
        SimulationRunner.kill_orphan_processes()
    except Exception as e:  # pragma: no cover
        logger.warning(f"orphan sim-process cleanup skipped: {e}")

    if should_log_startup:
        logger.info("MiroFish Backend 启动完成")

    return app

