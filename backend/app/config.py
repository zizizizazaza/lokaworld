"""
配置管理
统一从项目根目录的 .env 文件加载配置
"""

import os
from typing import Any, Dict, Optional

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
    
    # Flask配置 — default False (fail-safe in production; set FLASK_DEBUG=True for local dev)
    SECRET_KEY = os.environ.get('SECRET_KEY', 'mirofish-secret-key')
    DEBUG = os.environ.get('FLASK_DEBUG', 'False').lower() == 'true'
    
    # JSON配置 - 禁用ASCII转义，让中文直接显示（而不是 \uXXXX 格式）
    JSON_AS_ASCII = False
    
    # LLM配置（统一使用OpenAI格式）
    LLM_API_KEY = os.environ.get('LLM_API_KEY')
    LLM_BASE_URL = os.environ.get('LLM_BASE_URL', 'https://api.deepseek.com')
    LLM_MODEL_NAME = os.environ.get('LLM_MODEL_NAME', 'deepseek-v4-flash')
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

    # Reasoning ("thinking") mode. DeepSeek V4 runs its chain-of-thought pass
    # BY DEFAULT, and in that mode it (a) silently ignores temperature/top_p
    # and (b) spends the max_tokens budget on reasoning before writing any
    # answer. Both break this codebase: temperature carries real meaning here
    # (0.0 for the max_tokens=8 YES/NO classifier in zep_tools, 0.8 for
    # persona diversity), and most calls run on a 400-4096 token budget that
    # a high-effort CoT would eat entirely — leaving truncated or empty JSON.
    # So we send thinking=disabled explicitly rather than inherit the default.
    #   auto (default) — send `disabled` to endpoints that know the flag
    #   enabled / disabled — force it on every endpoint
    #   off — never send the flag at all
    LLM_THINKING = os.environ.get('LLM_THINKING', 'auto').strip().lower()
    # low | high | max — only read when thinking is enabled.
    LLM_REASONING_EFFORT = os.environ.get('LLM_REASONING_EFFORT', '').strip().lower()


    # Zep配置
    ZEP_API_KEY = os.environ.get('ZEP_API_KEY')
    
    # 文件上传配置
    MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 50MB
    UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), '../uploads')
    ALLOWED_EXTENSIONS = {'pdf', 'md', 'txt', 'markdown'}
    
    # 文本处理配置
    DEFAULT_CHUNK_SIZE = 500  # 默认切块大小
    DEFAULT_CHUNK_OVERLAP = 50  # 默认重叠大小

    # How many outcome paths the Scenario Analysis chapter narrates when the
    # reader does not choose. Measured over 81 shipped reports: 'dual' was
    # honoured in 11 of 80 runs — the model wrote Bull/Base/Bear regardless,
    # while the one 'triple' run complied. The instruction was not being
    # ignored so much as fought: a base case is what a decision-maker anchors
    # on, and dropping it to satisfy a count made the chapter worse. The single
    # 'triple' request was obeyed exactly, so the model follows the setting it
    # agrees with. Defaulting to what the work actually wants ends a
    # spec-violation that was never a quality problem.
    SCENARIO_MODES = ("single", "dual", "triple")
    DEFAULT_SCENARIO_MODE = "triple"

    # P3 — reject a chapter whose first line is neither a heading nor a bold
    # lead sentence. It turns "is this opening narration?" from a semantic
    # judgement (three regex answers to it were each walked around) into a
    # syntactic one the model satisfies trivially.
    #
    # Behind a switch because it is the one part of the plan whose cost depends
    # on prompt compliance: measured on 695 pre-change responses, 34.7% opened
    # with ordinary prose and would each cost a regeneration. The prompt now
    # asks for the shape, so compliance should be high — but this session has
    # watched prompt compliance fail often enough that the escape hatch is
    # worth the two lines. Turning it off leaves P1/P2/P4 fully in force; only
    # the shape half of the trigger stops firing.
    REPORT_REQUIRE_CHAPTER_OPENER = (
        os.environ.get('REPORT_REQUIRE_CHAPTER_OPENER', 'true')
        .strip().lower() not in ('0', 'false', 'no', 'off'))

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
        if not cls.ZEP_API_KEY:
            errors.append("ZEP_API_KEY 未配置")
        return errors


# Providers whose chat-completions body understands `thinking`. The flag can't
# be sent unconditionally: OpenAI rejects unknown body fields with a 400, so a
# blanket extra_body would break every non-DeepSeek endpoint.
_THINKING_PROVIDERS = ('deepseek',)


def llm_extra_body(base_url: Optional[str] = None) -> Dict[str, Any]:
    """`extra_body` to send with a chat completion against `base_url`.

    Carries the thinking/CoT flag (see Config.LLM_THINKING for why we disable
    it). `thinking` is not an OpenAI SDK keyword — passing it as a kwarg raises
    TypeError — so extra_body is the only route to it. Returns {} when the
    endpoint wouldn't understand the flag, which keeps call sites provider-
    agnostic: an empty extra_body is a no-op for the SDK.

    Pass the endpoint's own base_url when using LLMPool — endpoints may point
    at different providers, so the decision is per-endpoint, not global.
    """
    mode = Config.LLM_THINKING
    if mode == 'off':
        return {}
    if mode == 'auto':
        url = (base_url if base_url is not None else Config.LLM_BASE_URL) or ''
        if not any(p in url.lower() for p in _THINKING_PROVIDERS):
            return {}
        mode = 'disabled'
    if mode not in ('enabled', 'disabled'):
        return {}
    thinking: Dict[str, Any] = {"type": mode}
    if mode == 'enabled' and Config.LLM_REASONING_EFFORT in ('low', 'high', 'max'):
        thinking["reasoning_effort"] = Config.LLM_REASONING_EFFORT
    return {"thinking": thinking}

