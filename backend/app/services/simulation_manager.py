"""
OASIS模拟管理器
管理Twitter和Reddit双平台并行模拟
使用预设脚本 + LLM智能生成配置参数
"""

import os
import json
import shutil
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from ..config import Config
from ..utils.logger import get_logger
from .zep_entity_reader import ZepEntityReader, FilteredEntities
from .oasis_profile_generator import OasisProfileGenerator, OasisAgentProfile
from .simulation_config_generator import SimulationConfigGenerator, SimulationParameters
from ..utils.locale import t

logger = get_logger('mirofish.simulation')


def _load_world_model(project_id: Optional[str]):
    """Load 00_world.json for a run, crash-proof. Returns (world_dict|None, source).

    Tries the exact project dir FIRST (in its own guard so a later failure can't
    stop it), then falls back to the newest _run_*/00_world.json. EVERY os call
    (stat/exists/read/parse) is individually guarded — a stale or concurrently
    renamed _run_* dir must never abort the whole load (that bug is exactly why
    generator.world came up empty and agents fell back to the legacy path)."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[2] / "uploads" / "projects"

    def _read(p):
        try:
            if p.exists():
                return json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return None
        return None

    # 1) exact project dir
    if project_id:
        w = _read(root / str(project_id) / "00_world.json")
        if w:
            return w, str(project_id)

    # 2) newest run world — guard stat() per-file so a vanished dir can't crash us
    cands = []
    try:
        for p in root.glob("_run_*/00_world.json"):
            try:
                cands.append((p.stat().st_mtime, p))
            except OSError:
                continue
    except Exception:  # noqa: BLE001
        cands = []
    for _mt, p in sorted(cands, key=lambda x: x[0], reverse=True):
        w = _read(p)
        if w:
            return w, p.parent.name

    return None, "none"


class SimulationStatus(str, Enum):
    """模拟状态"""
    CREATED = "created"
    PREPARING = "preparing"
    READY = "ready"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"      # 模拟被手动停止
    COMPLETED = "completed"  # 模拟自然完成
    FAILED = "failed"


class PlatformType(str, Enum):
    """平台类型"""
    TWITTER = "twitter"
    REDDIT = "reddit"


@dataclass
class SimulationState:
    """模拟状态"""
    simulation_id: str
    project_id: str
    graph_id: str
    
    # 平台启用状态
    enable_twitter: bool = True
    enable_reddit: bool = True
    
    # 状态
    status: SimulationStatus = SimulationStatus.CREATED
    
    # 准备阶段数据
    entities_count: int = 0
    profiles_count: int = 0
    entity_types: List[str] = field(default_factory=list)
    
    # 配置生成信息
    config_generated: bool = False
    config_reasoning: str = ""
    
    # 运行时数据
    current_round: int = 0
    twitter_status: str = "not_started"
    reddit_status: str = "not_started"
    
    # 时间戳
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    
    # 错误信息
    error: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """完整状态字典（内部使用）"""
        return {
            "simulation_id": self.simulation_id,
            "project_id": self.project_id,
            "graph_id": self.graph_id,
            "enable_twitter": self.enable_twitter,
            "enable_reddit": self.enable_reddit,
            "status": self.status.value,
            "entities_count": self.entities_count,
            "profiles_count": self.profiles_count,
            "entity_types": self.entity_types,
            "config_generated": self.config_generated,
            "config_reasoning": self.config_reasoning,
            "current_round": self.current_round,
            "twitter_status": self.twitter_status,
            "reddit_status": self.reddit_status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "error": self.error,
        }
    
    def to_simple_dict(self) -> Dict[str, Any]:
        """简化状态字典（API返回使用）"""
        return {
            "simulation_id": self.simulation_id,
            "project_id": self.project_id,
            "graph_id": self.graph_id,
            "status": self.status.value,
            "entities_count": self.entities_count,
            "profiles_count": self.profiles_count,
            "entity_types": self.entity_types,
            "config_generated": self.config_generated,
            "error": self.error,
        }


class SimulationManager:
    """
    模拟管理器
    
    核心功能：
    1. 从Zep图谱读取实体并过滤
    2. 生成OASIS Agent Profile
    3. 使用LLM智能生成模拟配置参数
    4. 准备预设脚本所需的所有文件
    """
    
    # 模拟数据存储目录
    SIMULATION_DATA_DIR = os.path.join(
        os.path.dirname(__file__), 
        '../../uploads/simulations'
    )
    
    def __init__(self):
        # 确保目录存在
        os.makedirs(self.SIMULATION_DATA_DIR, exist_ok=True)
        
        # 内存中的模拟状态缓存
        self._simulations: Dict[str, SimulationState] = {}
    
    def _get_simulation_dir(self, simulation_id: str) -> str:
        """获取模拟数据目录"""
        sid = (simulation_id or "").strip()
        if not sid or "/" in sid or "\\" in sid or ".." in sid or sid in (".", ".."):
            raise ValueError(f"invalid simulation_id: {simulation_id!r}")
        base = os.path.abspath(self.SIMULATION_DATA_DIR)
        sim_dir = os.path.abspath(os.path.join(base, sid))
        if os.path.dirname(sim_dir) != base:
            raise ValueError(f"invalid simulation_id: {simulation_id!r}")
        os.makedirs(sim_dir, exist_ok=True)
        return sim_dir

    def _generate_seed_bios(
        self,
        seed_specs: List[tuple],
        scenario_context: str,
    ) -> Dict[str, Dict[str, str]]:
        """Path-B: give lite-path seed entities a DIFFERENTIATED display name +
        bio via one LLM call, instead of the identical "{Type} #{N}" name and
        "Seed instance of X (lite path)." stub summary.

        Returns {seed_key -> {"name": <role-style display name>, "bio": <role
        description>}}, keyed by the ORIGINAL stub name so the caller can match.
        On any failure (no LLM key, timeout, malformed JSON) returns {} so the
        caller falls back to the stub — enrichment is nice-to-have, never blocks.

        Why generate the NAME here too: the LLM already reasons out what each
        instance *is* (e.g. "#1 is a ride-hailing operator, #2 is public
        transit") when writing the bio. Previously that insight only landed in
        the bio, leaving the name as the generic "{Type} #{N}". Emitting a
        role-style name alongside the bio uses that same reasoning, so the
        display name becomes "Ride-hailing operator" instead of "Retail #1".

        One batched call for ALL seeds keeps it cheap.
        """
        if not seed_specs:
            return {}
        try:
            from ..utils.llm_client import LLMClient
        except Exception as e:
            logger.warning(f"seed-enrich: LLMClient import failed: {e}")
            return {}

        # Compact the roster the LLM must annotate: "name (type)" per line.
        roster = "\n".join(f"- {name} ({type_name})"
                           for name, type_name in seed_specs)
        ctx = (scenario_context or "").strip()[:1200]
        prompt = (
            "You are seeding agents for a multi-agent economic simulation.\n"
            f"Scenario:\n{ctx or '(general economic scenario)'}\n\n"
            "For EACH agent below produce TWO things:\n"
            '  1. "name": a short, human-readable ROLE name (<=40 chars) that '
            "says what this agent IS in this scenario — e.g. "
            '"Ride-hailing operator", "Public transit operator", '
            '"F&B retail chain". Use a descriptive role, NOT a made-up real '
            "brand/person name. Agents of the SAME type MUST get DIFFERENT "
            "role names (distinct sub-roles), never an identical label.\n"
            '  2. "bio": ONE concise, scenario-specific line (<=160 chars) on '
            "its role/stake in THIS scenario.\n\n"
            "Return STRICT JSON: an object mapping each EXACT agent name above "
            'to an object {"name": ..., "bio": ...}. No prose, no markdown.\n\n'
            f"Agents:\n{roster}"
        )
        try:
            llm = LLMClient()
            raw = llm.chat_json(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.8,   # higher → more variation across same-type agents
                max_tokens=4096,
            )
            if not isinstance(raw, dict):
                return {}
            valid_names = {name for name, _ in seed_specs}
            out: Dict[str, Dict[str, str]] = {}
            for k, v in raw.items():
                if k not in valid_names or not isinstance(v, dict):
                    continue
                name = str(v.get("name", "")).strip()[:60]
                bio = str(v.get("bio", "")).strip()[:200]
                if name or bio:
                    out[k] = {"name": name, "bio": bio}
            logger.info(
                f"seed-enrich: LLM generated {len(out)}/{len(seed_specs)} "
                f"name+bio pairs"
            )
            return out
        except Exception as e:
            logger.warning(f"seed-enrich: LLM generation failed, using stubs: {e}")
            return {}

    def _stub_entities_from_ontology(
        self,
        state: 'SimulationState',
        defined_entity_types: Optional[List[str]] = None,
        target_agent_count: Optional[int] = None,
        scenario_context: str = "",
    ) -> 'FilteredEntities':
        """Lite-path fallback: build a stub FilteredEntities from the
        project's ontology (00_ontology.json) so the LLM-only profile
        generator has seed entity types to expand from. No Zep call.

        Stub count scales with `target_agent_count` so a user request
        for 5 agents doesn't get inflated to 50 (= 5 stubs × 10 types).
        Distribution: at least 1 stub per type, then fill up to target.
        """
        from .zep_entity_reader import EntityNode, FilteredEntities
        from pathlib import Path

        types_seen = set()
        seed_specs = []  # list of (name, type)

        # Try to read the project's ontology JSON for entity type names.
        # Workflow runs write 00_ontology.json into both the per-run tmp
        # dir (uploads/projects/_run_<id>/) and the final project dir
        # (uploads/projects/<project_id>/) — check both.
        try:
            uploads_root = Path(__file__).resolve().parents[2] / "uploads" / "projects"
            candidates = [
                uploads_root / state.project_id / "00_ontology.json",
            ]
            # Scan _run_* dirs in case the workflow hasn't promoted the
            # ontology into the project dir yet. NEWEST FIRST: glob returns
            # filesystem order, so taking the first hit used to inherit an
            # arbitrary months-old run — a minimum-wage topic silently got a
            # tourism ontology (Celebrity / TouristSegment / AirlineOperator),
            # and every agent in the simulation was built from it. Sorting by
            # mtime picks the run that is actually in flight. (_load_world_model
            # already does this; this path was the one that didn't.)
            _runs = []
            for d in uploads_root.glob("_run_*"):
                try:
                    _runs.append((d.stat().st_mtime, d))
                except OSError:
                    continue
            for _mt, d in sorted(_runs, key=lambda x: x[0], reverse=True):
                candidates.append(d / "00_ontology.json")

            onto = None
            for cand in candidates:
                if cand.exists():
                    onto = json.loads(cand.read_text(encoding='utf-8'))
                    break

            if onto:
                # The saved ontology JSON has shape:
                #   {ontology: {entity_types: [], edge_types: []}, ...}
                # Peel into the nested 'ontology' key; fallback to top
                # level for legacy format.
                onto_root = (onto.get("ontology")
                             if isinstance(onto.get("ontology"), dict)
                             else onto)
                onto_entities = (onto_root.get("entity_types")
                                 or onto_root.get("entities") or [])
                # First pass: collect type names. Cap at 10 so we don't
                # blow up on overly chatty LLM ontologies.
                ordered_types = []
                for ent in onto_entities[:10]:
                    if not isinstance(ent, dict):
                        continue
                    type_name = ent.get("name") or ent.get("type")
                    if not type_name:
                        continue
                    types_seen.add(type_name)
                    ordered_types.append(type_name)

                # Distribute stubs: each type gets at least 1, remainder
                # spread round-robin until we hit target_agent_count.
                # Cap at 5 per type to preserve diversity (matches old
                # behavior when target is unset or large).
                num_types = len(ordered_types) or 1
                if target_agent_count and target_agent_count > 0:
                    target = max(num_types, int(target_agent_count))
                    base = max(1, target // num_types)
                    remainder = max(0, target - base * num_types)
                else:
                    base = 5
                    remainder = 0

                base = min(base, 5)  # diversity cap
                per_type_count = [base] * num_types
                # Spread the remainder across the first few types.
                for i in range(min(remainder, num_types)):
                    if per_type_count[i] < 5:
                        per_type_count[i] += 1

                for i, type_name in enumerate(ordered_types):
                    for k in range(per_type_count[i]):
                        seed_specs.append((
                            f"{type_name} #{k + 1}",
                            type_name,
                        ))
        except Exception as e:
            logger.warning(f"_stub_entities_from_ontology: ontology read failed: {e}")

        # Honor any explicit defined_entity_types filter from the caller
        if defined_entity_types:
            allowed = set(defined_entity_types)
            seed_specs = [s for s in seed_specs if s[1] in allowed]
            types_seen &= allowed

        # Final fallback: a single Person seed
        if not seed_specs:
            seed_specs = [("Persona Seed", "Person")]
            types_seen = {"Person"}

        # Path-B: generate a differentiated role-style NAME + bio per seed via
        # one LLM call. Falls back to the original "{Type} #{N}" name and the
        # stub summary whenever the map lacks an entry (LLM failure, or an
        # entity the LLM didn't return).
        seed_enrich = self._generate_seed_bios(seed_specs, scenario_context)

        entities = []
        for i, (name, type_name) in enumerate(seed_specs):
            enrich = seed_enrich.get(name) or {}
            # Display name: prefer the LLM role name ("Ride-hailing operator"),
            # else keep the original stub name ("RetailAndTransportCompany #1").
            display_name = enrich.get("name") or name
            summary = enrich.get("bio") or f"Seed instance of {type_name} (lite path)."
            entities.append(EntityNode(
                uuid=f"stub_{i}",
                name=display_name,
                labels=[type_name, "Entity"],
                summary=summary,
                attributes={},
            ))

        return FilteredEntities(
            entities=entities,
            entity_types=types_seen,
            total_count=len(entities),
            filtered_count=len(entities),
        )
    
    def _save_simulation_state(self, state: SimulationState):
        """保存模拟状态到文件"""
        sim_dir = self._get_simulation_dir(state.simulation_id)
        state_file = os.path.join(sim_dir, "state.json")
        
        state.updated_at = datetime.now().isoformat()
        
        with open(state_file, 'w', encoding='utf-8') as f:
            json.dump(state.to_dict(), f, ensure_ascii=False, indent=2)
        
        self._simulations[state.simulation_id] = state
    
    def _load_simulation_state(self, simulation_id: str) -> Optional[SimulationState]:
        """从文件加载模拟状态"""
        if simulation_id in self._simulations:
            return self._simulations[simulation_id]
        
        sim_dir = self._get_simulation_dir(simulation_id)
        state_file = os.path.join(sim_dir, "state.json")
        
        if not os.path.exists(state_file):
            return None
        
        with open(state_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        state = SimulationState(
            simulation_id=simulation_id,
            project_id=data.get("project_id", ""),
            graph_id=data.get("graph_id", ""),
            enable_twitter=data.get("enable_twitter", True),
            enable_reddit=data.get("enable_reddit", True),
            status=SimulationStatus(data.get("status", "created")),
            entities_count=data.get("entities_count", 0),
            profiles_count=data.get("profiles_count", 0),
            entity_types=data.get("entity_types", []),
            config_generated=data.get("config_generated", False),
            config_reasoning=data.get("config_reasoning", ""),
            current_round=data.get("current_round", 0),
            twitter_status=data.get("twitter_status", "not_started"),
            reddit_status=data.get("reddit_status", "not_started"),
            created_at=data.get("created_at", datetime.now().isoformat()),
            updated_at=data.get("updated_at", datetime.now().isoformat()),
            error=data.get("error"),
        )
        
        self._simulations[simulation_id] = state
        return state
    
    def create_simulation(
        self,
        project_id: str,
        graph_id: str,
        enable_twitter: bool = True,
        enable_reddit: bool = True,
    ) -> SimulationState:
        """
        创建新的模拟
        
        Args:
            project_id: 项目ID
            graph_id: Zep图谱ID
            enable_twitter: 是否启用Twitter模拟
            enable_reddit: 是否启用Reddit模拟
            
        Returns:
            SimulationState
        """
        import uuid
        simulation_id = f"sim_{uuid.uuid4().hex[:12]}"
        
        state = SimulationState(
            simulation_id=simulation_id,
            project_id=project_id,
            graph_id=graph_id,
            enable_twitter=enable_twitter,
            enable_reddit=enable_reddit,
            status=SimulationStatus.CREATED,
        )
        
        self._save_simulation_state(state)
        logger.info(f"创建模拟: {simulation_id}, project={project_id}, graph={graph_id}")
        
        return state
    
    def prepare_simulation(
        self,
        simulation_id: str,
        simulation_requirement: str,
        document_text: str,
        defined_entity_types: Optional[List[str]] = None,
        use_llm_for_profiles: bool = True,
        progress_callback: Optional[callable] = None,
        parallel_profile_count: int = 3,
        target_agent_count: Optional[int] = None,
        topic_analysis: Optional[dict] = None,
    ) -> SimulationState:
        """
        准备模拟环境（全程自动化）
        
        步骤：
        1. 从Zep图谱读取并过滤实体
        2. 为每个实体生成OASIS Agent Profile（可选LLM增强，支持并行）
        3. 使用LLM智能生成模拟配置参数（时间、活跃度、发言频率等）
        4. 保存配置文件和Profile文件
        5. 复制预设脚本到模拟目录
        
        Args:
            simulation_id: 模拟ID
            simulation_requirement: 模拟需求描述（用于LLM生成配置）
            document_text: 原始文档内容（用于LLM理解背景）
            defined_entity_types: 预定义的实体类型（可选）
            use_llm_for_profiles: 是否使用LLM生成详细人设
            progress_callback: 进度回调函数 (stage, progress, message)
            parallel_profile_count: 并行生成人设的数量，默认3
            
        Returns:
            SimulationState
        """
        state = self._load_simulation_state(simulation_id)
        if not state:
            raise ValueError(f"模拟不存在: {simulation_id}")
        
        try:
            state.status = SimulationStatus.PREPARING
            self._save_simulation_state(state)
            
            sim_dir = self._get_simulation_dir(simulation_id)
            
            # ========== 阶段1: 读取并过滤实体 ==========
            # Lite path: when state.graph_id is empty (workflow skipped
            # graph_construction + entity_extraction to avoid Zep usage),
            # synthesize a stub FilteredEntities from the ontology entity
            # types so the LLM-only profile generator has a seed list to
            # expand from. The real Zep read is only attempted when a
            # graph_id is available.
            if state.graph_id:
                if progress_callback:
                    progress_callback("reading", 0, t('progress.connectingZepGraph'))

                reader = ZepEntityReader()

                if progress_callback:
                    progress_callback("reading", 30, t('progress.readingNodeData'))

                try:
                    filtered = reader.filter_defined_entities(
                        graph_id=state.graph_id,
                        defined_entity_types=defined_entity_types,
                        enrich_with_edges=True
                    )
                except Exception as zep_err:
                    logger.warning(
                        f"Zep entity read failed for graph {state.graph_id} "
                        f"({zep_err}); falling back to lite-path stub entities"
                    )
                    filtered = self._stub_entities_from_ontology(
                        state, defined_entity_types,
                        target_agent_count=target_agent_count,
                        scenario_context=simulation_requirement,
                    )
            else:
                logger.info(
                    f"prepare_simulation: graph_id empty for sim "
                    f"{simulation_id}; using lite-path stub entities "
                    f"from ontology (target_agent_count={target_agent_count})"
                )
                filtered = self._stub_entities_from_ontology(
                    state, defined_entity_types,
                    target_agent_count=target_agent_count,
                    scenario_context=simulation_requirement,
                )

            state.entities_count = filtered.filtered_count
            state.entity_types = list(filtered.entity_types)

            if progress_callback:
                progress_callback(
                    "reading", 100,
                    t('progress.readingComplete', count=filtered.filtered_count),
                    current=filtered.filtered_count,
                    total=filtered.filtered_count
                )

            if filtered.filtered_count == 0:
                # Even on lite path we should have seed entities. If we
                # don't, let the LLM expansion do all the work — pass
                # one synthetic seed so the generator doesn't divide by
                # zero downstream.
                from .zep_entity_reader import EntityNode as _EN
                filtered.entities = [_EN(
                    uuid="seed_0", name="Seed Persona",
                    labels=["Person"], summary="", attributes={},
                )]
                filtered.entity_types = {"Person"}
                filtered.filtered_count = 1
                filtered.total_count = 1
            
            # ========== 阶段2: 生成Agent Profile ==========
            total_entities = len(filtered.entities)
            
            if progress_callback:
                progress_callback(
                    "generating_profiles", 0,
                    t('progress.startGenerating'),
                    current=0,
                    total=total_entities
                )
            
            # 传入graph_id以启用Zep检索功能，获取更丰富的上下文
            generator = OasisProfileGenerator(graph_id=state.graph_id)

            # Attach the world model (if this run's build_world node produced one)
            # so matched agents get their information boundary + upstream listeners
            # prepended to their persona. Guarded: not found → no-op.
            _w, _src = _load_world_model(state.project_id)
            if _w and _w.get("nodes"):
                generator.world = _w
                logger.info(
                    f"profile generator: ATTACHED world model from {_src} "
                    f"({len(_w.get('nodes', []))} nodes)")
            else:
                logger.warning(
                    f"profile generator: NO world model found for project "
                    f"{state.project_id} — agents fall back to the legacy "
                    f"amplification path (this is why the KG won't connect)")

            def profile_progress(current, total, msg):
                if progress_callback:
                    progress_callback(
                        "generating_profiles", 
                        int(current / total * 100), 
                        msg,
                        current=current,
                        total=total,
                        item_name=msg
                    )
            
            # 设置实时保存的文件路径（优先使用 Reddit JSON 格式）
            realtime_output_path = None
            realtime_platform = "reddit"
            if state.enable_reddit:
                realtime_output_path = os.path.join(sim_dir, "reddit_profiles.json")
                realtime_platform = "reddit"
            elif state.enable_twitter:
                realtime_output_path = os.path.join(sim_dir, "twitter_profiles.csv")
                realtime_platform = "twitter"
            
            profiles = generator.generate_profiles_from_entities(
                entities=filtered.entities,
                use_llm=use_llm_for_profiles,
                progress_callback=profile_progress,
                graph_id=state.graph_id,  # 传入graph_id用于Zep检索
                parallel_count=parallel_profile_count,  # 并行生成数量
                realtime_output_path=realtime_output_path,  # 实时保存路径
                output_platform=realtime_platform,  # 输出格式
                target_agent_count=target_agent_count,  # 目标agent数量（扩增）
                analysis=topic_analysis,  # 第0步分类：决定放大维度与职责边界
            )
            
            state.profiles_count = len(profiles)
            
            # 保存Profile文件（注意：Twitter使用CSV格式，Reddit使用JSON格式）
            # Reddit 已经在生成过程中实时保存了，这里再保存一次确保完整性
            if progress_callback:
                progress_callback(
                    "generating_profiles", 95,
                    t('progress.savingProfiles'),
                    current=total_entities,
                    total=total_entities
                )
            
            if state.enable_reddit:
                generator.save_profiles(
                    profiles=profiles,
                    file_path=os.path.join(sim_dir, "reddit_profiles.json"),
                    platform="reddit"
                )
            
            if state.enable_twitter:
                # Twitter使用CSV格式！这是OASIS的要求
                generator.save_profiles(
                    profiles=profiles,
                    file_path=os.path.join(sim_dir, "twitter_profiles.csv"),
                    platform="twitter"
                )
            
            if progress_callback:
                progress_callback(
                    "generating_profiles", 100,
                    t('progress.profilesComplete', count=len(profiles)),
                    current=len(profiles),
                    total=len(profiles)
                )
            
            # ========== 阶段3: LLM智能生成模拟配置 ==========
            if progress_callback:
                progress_callback(
                    "generating_config", 0,
                    t('progress.analyzingRequirements'),
                    current=0,
                    total=3
                )
            
            config_generator = SimulationConfigGenerator()

            # Attach the world model (if this run's build_world node produced one)
            # so the influence graph reweights agent activity_level — the decision
            # core then dominates the discourse. Guarded: not found → no-op, the
            # run is byte-identical to before.
            _cw, _csrc = _load_world_model(state.project_id)
            if _cw and _cw.get("nodes"):
                config_generator.world = _cw
                logger.info(f"config generator: attached world model ({_csrc})")

            if progress_callback:
                progress_callback(
                    "generating_config", 30,
                    t('progress.callingLLMConfig'),
                    current=1,
                    total=3
                )
            
            sim_params = config_generator.generate_config(
                simulation_id=simulation_id,
                project_id=state.project_id,
                graph_id=state.graph_id,
                simulation_requirement=simulation_requirement,
                document_text=document_text,
                entities=filtered.entities,
                enable_twitter=state.enable_twitter,
                enable_reddit=state.enable_reddit,
                # The world-model population the simulation actually runs, kept
                # by the profile generator (profiles[i] is population[i]). The
                # entity-derived configs describe a different, shorter list, so
                # without this the activation loop drives agents with another
                # population's parameters and never reaches index >= len(entities).
                population=getattr(generator, "population_seeds", None),
            )
            
            if progress_callback:
                progress_callback(
                    "generating_config", 70,
                    t('progress.savingConfigFiles'),
                    current=2,
                    total=3
                )
            
            # 保存配置文件
            config_path = os.path.join(sim_dir, "simulation_config.json")
            with open(config_path, 'w', encoding='utf-8') as f:
                f.write(sim_params.to_json())
            
            state.config_generated = True
            state.config_reasoning = sim_params.generation_reasoning
            
            if progress_callback:
                progress_callback(
                    "generating_config", 100,
                    t('progress.configComplete'),
                    current=3,
                    total=3
                )
            
            # 注意：运行脚本保留在 backend/scripts/ 目录，不再复制到模拟目录
            # 启动模拟时，simulation_runner 会从 scripts/ 目录运行脚本
            
            # 更新状态
            state.status = SimulationStatus.READY
            self._save_simulation_state(state)
            
            logger.info(f"模拟准备完成: {simulation_id}, "
                       f"entities={state.entities_count}, profiles={state.profiles_count}")
            
            return state
            
        except Exception as e:
            logger.error(f"模拟准备失败: {simulation_id}, error={str(e)}")
            import traceback
            logger.error(traceback.format_exc())
            state.status = SimulationStatus.FAILED
            state.error = str(e)
            self._save_simulation_state(state)
            raise
    
    def get_simulation(self, simulation_id: str) -> Optional[SimulationState]:
        """获取模拟状态"""
        return self._load_simulation_state(simulation_id)
    
    def list_simulations(self, project_id: Optional[str] = None) -> List[SimulationState]:
        """列出所有模拟"""
        simulations = []
        
        if os.path.exists(self.SIMULATION_DATA_DIR):
            for sim_id in os.listdir(self.SIMULATION_DATA_DIR):
                # 跳过隐藏文件（如 .DS_Store）和非目录文件
                sim_path = os.path.join(self.SIMULATION_DATA_DIR, sim_id)
                if sim_id.startswith('.') or not os.path.isdir(sim_path):
                    continue
                
                state = self._load_simulation_state(sim_id)
                if state:
                    if project_id is None or state.project_id == project_id:
                        simulations.append(state)
        
        return simulations
    
    def get_profiles(self, simulation_id: str, platform: str = "reddit") -> List[Dict[str, Any]]:
        """获取模拟的Agent Profile"""
        state = self._load_simulation_state(simulation_id)
        if not state:
            raise ValueError(f"模拟不存在: {simulation_id}")
        
        sim_dir = self._get_simulation_dir(simulation_id)
        profile_path = os.path.join(sim_dir, f"{platform}_profiles.json")
        
        if not os.path.exists(profile_path):
            return []
        
        with open(profile_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def get_simulation_config(self, simulation_id: str) -> Optional[Dict[str, Any]]:
        """获取模拟配置"""
        sim_dir = self._get_simulation_dir(simulation_id)
        config_path = os.path.join(sim_dir, "simulation_config.json")
        
        if not os.path.exists(config_path):
            return None
        
        with open(config_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def get_run_instructions(self, simulation_id: str) -> Dict[str, str]:
        """获取运行说明"""
        sim_dir = self._get_simulation_dir(simulation_id)
        config_path = os.path.join(sim_dir, "simulation_config.json")
        scripts_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../scripts'))
        
        return {
            "simulation_dir": sim_dir,
            "scripts_dir": scripts_dir,
            "config_file": config_path,
            "commands": {
                "twitter": f"python {scripts_dir}/run_twitter_simulation.py --config {config_path}",
                "reddit": f"python {scripts_dir}/run_reddit_simulation.py --config {config_path}",
                "parallel": f"python {scripts_dir}/run_parallel_simulation.py --config {config_path}",
            },
            "instructions": (
                f"1. 激活conda环境: conda activate MiroFish\n"
                f"2. 运行模拟 (脚本位于 {scripts_dir}):\n"
                f"   - 单独运行Twitter: python {scripts_dir}/run_twitter_simulation.py --config {config_path}\n"
                f"   - 单独运行Reddit: python {scripts_dir}/run_reddit_simulation.py --config {config_path}\n"
                f"   - 并行运行双平台: python {scripts_dir}/run_parallel_simulation.py --config {config_path}"
            )
        }
