"""
配置管理
统一从项目根目录的 .env 文件加载配置
"""

import os
from dotenv import load_dotenv

# 加载项目根目录的 .env 文件
# 路径: MiroFish/.env (相对于 backend/app/config.py)
project_root_env = os.path.join(os.path.dirname(__file__), '../../.env')

if os.path.exists(project_root_env):
    load_dotenv(project_root_env, override=True)
else:
    # 如果根目录没有 .env，尝试加载环境变量（用于生产环境）
    load_dotenv(override=True)


class Config:
    """Flask配置类"""
    
    # Flask配置
    SECRET_KEY = os.environ.get('SECRET_KEY', 'mirofish-secret-key')
    DEBUG = os.environ.get('FLASK_DEBUG', 'True').lower() == 'true'
    
    # JSON配置 - 禁用ASCII转义，让中文直接显示（而不是 \uXXXX 格式）
    JSON_AS_ASCII = False
    
    # LLM配置（统一使用OpenAI格式）
    LLM_API_KEY = os.environ.get('LLM_API_KEY')
    LLM_BASE_URL = os.environ.get('LLM_BASE_URL', 'https://api.openai.com/v1')
    LLM_MODEL_NAME = os.environ.get('LLM_MODEL_NAME', 'gpt-4o-mini')
    # Per-request timeout (seconds) for LLM calls. The OpenAI SDK default is
    # 600s (10 min) — far too long: a single slow/hung request stalls the whole
    # report_generation node until it finally errors. 120s fails fast enough to
    # let max_retries kick in while still allowing long report sections.
    LLM_TIMEOUT = float(os.environ.get('LLM_TIMEOUT', '120'))
    # How many times the SDK retries a timed-out / transient request before
    # giving up. Each retry uses a fresh timeout window.
    LLM_MAX_RETRIES = int(os.environ.get('LLM_MAX_RETRIES', '3'))
    # Application-level LONG-BACKOFF retries on top of the SDK's. The SDK's
    # retries all fire within ~10s — useless against a gateway outage that
    # Cloudflare says needs "back off at least 60 seconds" (origin 502s).
    # After the SDK gives up on a retryable error (429/5xx/timeout), we wait
    # retry-after (or LLM_TRANSIENT_BACKOFF * attempt) and try again, up to
    # LLM_TRANSIENT_RETRIES extra attempts. 0 disables the extra layer.
    LLM_TRANSIENT_RETRIES = int(os.environ.get('LLM_TRANSIENT_RETRIES', '2'))
    LLM_TRANSIENT_BACKOFF = float(os.environ.get('LLM_TRANSIENT_BACKOFF', '60'))
    
    # Zep配置
    ZEP_API_KEY = os.environ.get('ZEP_API_KEY')
    
    # 文件上传配置
    MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 50MB
    UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), '../uploads')
    ALLOWED_EXTENSIONS = {'pdf', 'md', 'txt', 'markdown'}
    
    # 文本处理配置
    DEFAULT_CHUNK_SIZE = 500  # 默认切块大小
    DEFAULT_CHUNK_OVERLAP = 50  # 默认重叠大小
    
    # Multi-LLM pool (see utils/llm_pool.py for details)
    # Comma-separated endpoint names; per-endpoint vars: LLM_POOL_<NAME>_{KEY,URL,MODEL}
    LLM_POOL_ENDPOINTS = os.environ.get('LLM_POOL_ENDPOINTS', '')

    # Target agent count — how many OASIS agents to generate from the entity list.
    # Entities are amplified (group entities spawn multiple agents) to reach this target.
    TARGET_AGENT_COUNT = int(os.environ.get('TARGET_AGENT_COUNT', '2000'))

    # OASIS模拟配置
    OASIS_DEFAULT_MAX_ROUNDS = int(os.environ.get('OASIS_DEFAULT_MAX_ROUNDS', '10'))
    OASIS_SIMULATION_DATA_DIR = os.path.join(os.path.dirname(__file__), '../uploads/simulations')
    
    # OASIS平台可用动作配置
    OASIS_TWITTER_ACTIONS = [
        'CREATE_POST', 'LIKE_POST', 'REPOST', 'FOLLOW', 'DO_NOTHING', 'QUOTE_POST'
    ]
    OASIS_REDDIT_ACTIONS = [
        'LIKE_POST', 'DISLIKE_POST', 'CREATE_POST', 'CREATE_COMMENT',
        'LIKE_COMMENT', 'DISLIKE_COMMENT', 'SEARCH_POSTS', 'SEARCH_USER',
        'TREND', 'REFRESH', 'DO_NOTHING', 'FOLLOW', 'MUTE'
    ]
    
    # Report Agent配置
    REPORT_AGENT_MAX_TOOL_CALLS = int(os.environ.get('REPORT_AGENT_MAX_TOOL_CALLS', '5'))
    REPORT_AGENT_MAX_REFLECTION_ROUNDS = int(os.environ.get('REPORT_AGENT_MAX_REFLECTION_ROUNDS', '2'))
    REPORT_AGENT_TEMPERATURE = float(os.environ.get('REPORT_AGENT_TEMPERATURE', '0.5'))
    
    @classmethod
    def validate(cls):
        """验证必要配置"""
        errors = []
        if not cls.LLM_API_KEY:
            errors.append("LLM_API_KEY 未配置")
        # ZEP is OPTIONAL: without a key the run enters "lite mode" — the
        # planner strips graph nodes and graph_construction skips cleanly
        # (see handle_graph_construction). A non-empty but INVALID key is worse
        # than none (it makes graph_construction actually call Zep and fail), so
        # leave ZEP_API_KEY empty for local runs rather than using a placeholder.
        if not cls.ZEP_API_KEY:
            import logging
            logging.getLogger(__name__).warning(
                "ZEP_API_KEY not set — running in lite mode (no knowledge graph).")
        return errors

