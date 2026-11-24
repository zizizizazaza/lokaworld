// 一局 = one person's play of one 剧本 (docs/LokaWorld-经济沙盘与帖子-完整逻辑-v0.1.md §一).
// The shared record every page reads: 模拟 writes it when a game ends, 我的 lists it,
// 帖子 shows it as a reply. Nothing writes it yet — the sandbox engine is still to come.
//
//   { id, scenario, title, mode: 'rescue' | 'break', ending: '衰退' | '滞胀' | '扛住' | '繁荣',
//     weeks, seed, actions: [...], org: ontology_id | null, orgSurvived: boolean, at }
//
// seed + actions replay the game exactly (复刻 depends on it).

export const RUNS_KEY = 'loka.lite.runs.v1';
export const MODE = { rescue: '救市', break: '破坏' };

export function loadRuns() {
  try {
    const v = JSON.parse(localStorage.getItem(RUNS_KEY) || '[]');
    return Array.isArray(v) ? v : [];
  } catch (e) {
    return [];
  }
}

/** Did this game go the player's way? 救市 wins when the world holds up, 破坏 when it breaks. */
export const won = (r) => (r.mode === 'break' ? r.ending === '衰退' || r.ending === '滞胀' : r.ending === '扛住' || r.ending === '繁荣');
