// Vercel Serverless Function: GET /api/geo
// Reads Vercel's native `x-vercel-ip-country` edge header (zero external API cost)
// and returns the recommended default UI language:
//   - CN / HK / TW / MO -> 'zh'
//   - All other countries -> 'en'

const ZH_COUNTRIES = new Set(['CN', 'HK', 'TW', 'MO']);

export default function handler(req, res) {
  const raw = req.headers['x-vercel-ip-country'] || req.headers['cf-ipcountry'] || '';
  const country = String(raw).trim().toUpperCase();
  const lang = country ? (ZH_COUNTRIES.has(country) ? 'zh' : 'en') : null;

  res.setHeader('Cache-Control', 'no-store, no-cache, must-revalidate');
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.status(200).json({
    country: country || null,
    lang,
  });
}
