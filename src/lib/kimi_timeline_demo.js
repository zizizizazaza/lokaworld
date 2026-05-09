/**
 * Deterministic mock timeline for previewing the Kimi-style live panel
 * without a backend run. Driven purely via window CustomEvents.
 *
 * Open: #agents?demoTimeline=1
 */
import { delay } from '../utils/animation.js';

function emitRunStatus(status) {
  window.dispatchEvent(new CustomEvent('loka:run-status', {
    detail: { runId: 'demo-kimi', status },
  }));
}

function emitTimelineEvent(event) {
  window.dispatchEvent(new CustomEvent('loka:run-event', {
    detail: { event },
  }));
}

/**
 * @param {object} [opts]
 * @param {number} [opts.stepMs=400] delay between major beats
 */
export async function runKimiTimelineDemo({ stepMs = 400 } = {}) {
  const w = () => delay(stepMs);

  emitRunStatus({
    progress: 6,
    message: '**Stage 1 · Research** — extracting institutions, firms, and traveler archetypes.',
  });
  await w();

  emitTimelineEvent({
    type: 'node_started',
    node_id: 'stakeholder_expansion',
    data: { name: 'Stakeholder map', tool: 'Zep' },
  });
  await w();

  emitTimelineEvent({
    type: 'stakeholder_added',
    node_id: 'stakeholder_expansion',
    data: {
      name: 'Singapore Tourism Board',
      summary: 'National campaigns & mega-event hosting',
      role: 'Agency',
    },
  });
  await w();

  emitTimelineEvent({
    type: 'stakeholder_added',
    node_id: 'stakeholder_expansion',
    data: {
      name: 'Marina Bay Sands',
      summary: 'Integrated resort · rooms, MICE, retail',
      role: 'Operator',
    },
  });
  await w();

  emitTimelineEvent({
    type: 'stakeholder_added',
    node_id: 'stakeholder_expansion',
    data: {
      name: 'Changi Airport Group',
      summary: 'Hub capacity, passenger flows, airline coordination',
      role: 'Infrastructure',
    },
  });
  await w();

  emitTimelineEvent({
    type: 'node_completed',
    node_id: 'stakeholder_expansion',
    data: { name: 'Stakeholder map' },
  });
  await w();

  emitRunStatus({
    progress: 24,
    message: 'Building **ontology** — entity & relation types for the knowledge graph.',
  });
  await w();

  emitTimelineEvent({
    type: 'node_started',
    node_id: 'ontology_generation',
    data: { name: 'Ontology', tool: 'LLM' },
  });
  await w();

  emitTimelineEvent({
    type: 'ontology_entity_type',
    node_id: 'ontology_generation',
    data: { name: 'GovernmentAgency', color: '#E03E3E' },
  });
  await w();

  emitTimelineEvent({
    type: 'ontology_entity_type',
    node_id: 'ontology_generation',
    data: { name: 'HospitalityAsset', color: '#D9730D' },
  });
  await w();

  emitTimelineEvent({
    type: 'ontology_entity_type',
    node_id: 'ontology_generation',
    data: { name: 'TransportOperator', color: '#2383E2' },
  });
  await w();

  emitTimelineEvent({
    type: 'ontology_relation_type',
    node_id: 'ontology_generation',
    data: { from: 'GovernmentAgency', to: 'HospitalityAsset', label: 'REGULATES' },
  });
  await w();

  emitTimelineEvent({
    type: 'ontology_relation_type',
    node_id: 'ontology_generation',
    data: { from: 'HospitalityAsset', to: 'TransportOperator', label: 'PARTNERS_WITH' },
  });
  await w();

  emitTimelineEvent({
    type: 'node_completed',
    node_id: 'ontology_generation',
    data: { name: 'Ontology' },
  });
  await w();

  emitRunStatus({
    progress: 48,
    message: '**Agent swarm** — calibrating ~2k personas and spawning visible graph sample.',
  });
  await w();

  emitTimelineEvent({
    type: 'node_started',
    node_id: 'profile_generation',
    data: { name: 'Spawning agents', tool: 'OASIS' },
  });
  await w();

  emitTimelineEvent({
    type: 'agents_total',
    node_id: 'profile_generation',
    data: { target: 2000, actual: 2000, shown: 300 },
  });
  await w();

  const names = ['泰德', '普朗', '李斯特', '华拓', '艾默', '凯琳', '拉维', '米娅'];
  for (let i = 0; i < names.length; i++) {
    emitTimelineEvent({
      type: 'agent_spawned',
      node_id: 'profile_generation',
      data: {
        id: `demo-ag-${i + 1}`,
        name: names[i],
        type: i % 2 ? 'Tourist' : 'LocalFan',
        summary:
          `## Dimension 0${i + 1}: City nightlife · **Mission**: track spend & mobility during event week`,
      },
    });
    await delay(110);
  }
  await w();

  emitTimelineEvent({
    type: 'node_completed',
    node_id: 'profile_generation',
    data: { name: 'Spawning agents' },
  });
  await w();

  emitRunStatus({
    progress: 72,
    message: '**Simulation** — social feeds & rounds; sampling actions for the timeline.',
  });
  await w();

  emitTimelineEvent({
    type: 'node_started',
    node_id: 'simulation_run',
    data: { name: 'Multi-agent simulation', tool: 'OASIS' },
  });
  await w();

  emitTimelineEvent({
    type: 'round_progress',
    node_id: 'simulation_run',
    data: { round: 12, total: 120 },
  });
  await w();

  emitTimelineEvent({
    type: 'round_action',
    node_id: 'simulation_run',
    data: {
      agent_id: 101,
      agent_name: 'Sarah Chen',
      action_type: 'CREATE_POST',
      target_name: 'SwiftSG fan thread',
      content: 'Landed SIN — hotels near Stadium are wild. Sharing my 4-day itinerary.',
      round: 12,
    },
  });
  await w();

  emitTimelineEvent({
    type: 'round_progress',
    node_id: 'simulation_run',
    data: { round: 24, total: 120 },
  });
  await w();

  emitTimelineEvent({
    type: 'round_action',
    node_id: 'simulation_run',
    data: {
      agent_id: 204,
      agent_name: 'Marcus Yeo',
      action_type: 'LIKE_POST',
      target_name: 'Sarah Chen',
      content: '',
      round: 24,
    },
  });
  await w();

  emitTimelineEvent({
    type: 'round_action',
    node_id: 'simulation_run',
    data: {
      agent_id: 88,
      agent_name: 'Taylor Fan SG',
      action_type: 'CREATE_COMMENT',
      target_name: 'Sarah Chen',
      content: 'Day 2 food crawl map is 🔥',
      round: 24,
    },
  });
  await w();

  emitTimelineEvent({
    type: 'log',
    node_id: 'simulation_run',
    data: {
      message: 'Sampled batch for **round 12**; IO/CGE priors will update after full run.',
    },
  });
  await w();

  emitTimelineEvent({
    type: 'node_completed',
    node_id: 'simulation_run',
    data: { name: 'Multi-agent simulation' },
  });
  await w();

  emitRunStatus({ progress: 90, message: '**Report** — drafting sections for the deliverable.' });
  await w();

  emitTimelineEvent({
    type: 'node_started',
    node_id: 'report_generation',
    data: { name: 'Final report', tool: 'ReportAgent' },
  });
  await w();

  emitTimelineEvent({
    type: 'log',
    node_id: 'report_generation',
    data: { message: 'Writing **Executive summary** and methodology blocks…' },
  });
  await w();

  emitTimelineEvent({
    type: 'node_completed',
    node_id: 'report_generation',
    data: { name: 'Final report' },
  });
  await w();

  emitRunStatus({ progress: 100, message: 'Workflow complete (demo).' });
}
