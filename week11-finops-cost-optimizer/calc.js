// Monthly cost model. us-east-1, 730 hours per month, 1 TB = 1024 GB.
const PRICES = {
  t3xlarge: 0.1664, t3large: 0.0832,   // $/hour
  savingsPlanDiscount: 0.28,           // assumed 1-year rate, verify
  dbM5Large: 0.356, dbT4gLarge: 0.258, // $/hour, PostgreSQL Multi-AZ
  dbStorage: 0.23,                     // $/GB-month, gp3 Multi-AZ
  natHour: 0.045, natGB: 0.045, ipv4Hour: 0.005,
  cdnFreeGB: 1024, cdnGB: 0.085,
  s3Std: 0.023, s3IA: 0.0125, s3Glacier: 0.004,
  s3Put1k: 0.005, s3Get1k: 0.0004,
  cacheNode: 0.032                     // cache.t4g.small, $/hour
};
const HOURS = 730, BASE_DAU = 50000;
const DEFAULTS = { dau: 50000, s3TB: 5, s3NatShare: 67 };

function clean(value, fallback, max) {
  const n = Number(value);
  if (value === '' || value === null || !Number.isFinite(n)) return fallback;
  return Math.min(Math.max(n, 0), max);
}

function egressCost(gb) {
  let left = Math.max(gb - 100, 0), cost = 0;
  for (const [size, price] of [[10240, 0.09], [40960, 0.085], [102400, 0.07], [Infinity, 0.05]]) {
    const used = Math.min(left, size);
    cost += used * price;
    left -= used;
  }
  return cost;
}

function calculate(input = {}, levers = {}) {
  const P = PRICES;
  const dau = clean(input.dau, DEFAULTS.dau, 1e7);
  const s3GB = clean(input.s3TB, DEFAULTS.s3TB, 10000) * 1024;
  const share = clean(input.s3NatShare, DEFAULTS.s3NatShare, 100) / 100;
  const scale = dau / BASE_DAU;
  const vms = Math.max(2, Math.ceil(dau / 12500)); // never below 2 for availability
  const natGB = 3 * 1024 * scale, egressGB = 2 * 1024 * scale;

  let compute = vms * HOURS * (levers.rightsize ? P.t3large : P.t3xlarge);
  if (levers.savingsPlan) compute *= 1 - P.savingsPlanDiscount;

  const lines = {
    'Compute (EC2)': compute,
    'Database instance': HOURS * (levers.cache ? P.dbT4gLarge : P.dbM5Large),
    'Database storage': 500 * P.dbStorage,
    'Redis cache': levers.cache ? 2 * HOURS * P.cacheNode : 0,
    'NAT gateway hours': HOURS * P.natHour,
    'NAT data processing': natGB * (levers.endpoint ? 1 - share : 1) * P.natGB,
    'Public IPv4': HOURS * P.ipv4Hour,
    'Internet egress': levers.cdn ? Math.max(egressGB - P.cdnFreeGB, 0) * P.cdnGB : egressCost(egressGB),
    'S3 storage': s3GB * (levers.lifecycle ? 0.3 * P.s3Std + 0.4 * P.s3IA + 0.3 * P.s3Glacier : P.s3Std),
    'S3 requests': (500000 * scale / 1000) * P.s3Put1k + (2000000 * scale / 1000) * P.s3Get1k
  };
  const total = Object.values(lines).reduce((a, b) => a + b, 0);
  const requests = 15e6 * scale;
  return {
    lines, total, vms,
    perUser: dau > 0 ? total / dau : null,
    per10k: requests > 0 ? total / requests * 10000 : null
  };
}

if (typeof module !== 'undefined') module.exports = { calculate, egressCost, clean, DEFAULTS, PRICES };
