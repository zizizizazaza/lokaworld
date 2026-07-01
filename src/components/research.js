// Research — a landing module for the lab's research library (advaita.xyz).
// Card layout mirrors Abel's research page: a status pill + venue, a big
// "finding" headline, the paper's real abstract, then a hairline footer with
// the title + arrow. Titles, venues, findings and abstracts are taken from the
// actual papers (arXiv / USENIX / OSDI / SIGCOMM) — nothing is invented.

const PAPERS = [
  {
    status: 'published', venue: 'OSDI ’16', url: 'https://www.comp.nus.edu.sg/~lijl/papers/nopaxos-osdi16.pdf',
    finding: 'Fault-tolerant replication within 2% throughput and 16 µs of an unreplicated system.',
    abstract: 'Co-designs state-machine replication with the datacenter network. A new Ordered Unreliable Multicast primitive lets the network order requests, so the protocol reaches strong consistency without any replica coordination.',
    title: 'NOPaxos: Replacing Consensus with Network Ordering',
  },
  {
    status: 'published', venue: 'SIGCOMM ’23', url: 'https://dl.acm.org/doi/pdf/10.1145/3603269.3604874',
    finding: 'Byzantine fault tolerance with cross-replica coordination eliminated in the common case.',
    abstract: 'An authenticated ordered multicast primitive on programmable switches provides transferable authentication and non-equivocation, so correct replicas always deliver messages in the same order — even under Byzantine faults.',
    title: 'NeoBFT: Authenticated In-Network Ordering',
  },
  {
    status: 'published', venue: 'USENIX ATC ’25', url: 'https://www.usenix.org/system/files/atc25-he-yongjun.pdf',
    finding: '1.38×–14.77× the throughput of prior systems by sharing one GPU across LLM tuning and inference.',
    abstract: 'LLMStation spatially and temporally multiplexes concurrent fine-tuning and inference through iteration-level scheduling and a suspendable Autograd pipeline, reclaiming idle GPU capacity while holding inference latency SLOs.',
    title: 'Resource Multiplexing in Tuning & Serving LLMs',
  },
  {
    status: 'preprint', venue: 'arXiv', url: 'https://arxiv.org/pdf/2310.08373',
    finding: 'Verifiable causal ordering in an open, permissionless network with Byzantine participants.',
    abstract: 'The Decaying Onion Bloom Clock scales independently of network size; incrementally verifiable computation proves and verifies each clock’s construction, powering weakly-consistent storage and an anti-censorship social network.',
    title: 'Chrono: A P2P Network with Verifiable Causality',
  },
  {
    status: 'preprint', venue: 'arXiv', url: 'https://arxiv.org/pdf/2405.13349',
    finding: 'Byzantine-tolerant logical clocks that outperform state-of-the-art BFT total-order protocols.',
    abstract: 'Redefines causality under the Byzantine failure model and introduces a customizable validator abstraction with multiple backends — each a different security/performance trade-off — at marginal overhead over non-Byzantine systems.',
    title: 'Building a Verifiable Logical Clock for P2P Networks',
  },
  {
    status: 'preprint', venue: 'Preprint', url: 'https://yao.lu/ai_native.pdf',
    finding: 'From cloud-native to AI-native: re-architecting the systems stack for AI workloads.',
    abstract: 'A forward-looking piece on how infrastructure, scheduling, and data systems must evolve as AI models — not web services — become the datacenter’s primary tenant.',
    title: 'Cloud-Native to AI-Native',
  },
];

function _card(p) {
  const label = p.status === 'published' ? 'Published' : 'Preprint';
  return `
    <a class="lv3-paper" href="${p.url}" target="_blank" rel="noopener noreferrer" aria-label="Read paper: ${p.title}">
      <div class="lv3-paper__meta">
        <span class="lv3-paper__status lv3-paper__status--${p.status}">${label}</span>
        <span class="lv3-paper__venue">${p.venue}</span>
      </div>
      <p class="lv3-paper__finding">${p.finding}</p>
      <p class="lv3-paper__abstract">${p.abstract}</p>
      <div class="lv3-paper__foot">
        <span class="lv3-paper__title">${p.title}</span>
        <span class="lv3-paper__arrow" aria-hidden="true">→</span>
      </div>
    </a>`;
}

export function createResearch() {
  const el = document.createElement('section');
  el.className = 'lv3-section lv3-section--research';
  el.id = 'research';
  el.innerHTML = `
    <div class="lv3-research-head">
      <div>
        <span class="lv3-section__label">Research</span>
        <h2 class="lv3-section__title">The science of consensus.</h2>
      </div>
      <p class="lv3-research-head__desc">Peer-reviewed and preprint work from the lab on verifiable causality, in-network ordering, and AI-native systems — the foundations the platform is built on.</p>
    </div>
    <div class="lv3-research-grid">
      ${PAPERS.map(_card).join('')}
    </div>
  `;
  return el;
}
