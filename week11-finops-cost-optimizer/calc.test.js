const test = require('node:test');
const assert = require('node:assert');
const { calculate } = require('./calc.js');
const all = { rightsize:true, savingsPlan:true, cache:true, cdn:true, endpoint:true, lifecycle:true };
const near = (a, b) => assert.ok(Math.abs(a - b) < 0.01, `${a} != ${b}`);

test('baseline total', () => near(calculate().total, 1331.89));
test('total equals sum of lines', () => {
  const r = calculate({}, all);
  near(r.total, Object.values(r.lines).reduce((a, b) => a + b, 0));
});
test('optimizing everything saves money', () => assert.ok(calculate({}, all).total < calculate().total));
test('discount compounds on the right-sized price', () =>
  near(calculate({}, { rightsize:true, savingsPlan:true }).lines['Compute (EC2)'], 4 * 730 * 0.0832 * 0.72));
for (const dau of [0, -5, 10000000, '', 'abc', Infinity]) {
  test(`edge input ${String(dau) || 'empty'}`, () => {
    const r = calculate({ dau, s3TB: dau, s3NatShare: dau }, all);
    assert.ok(Number.isFinite(r.total) && r.total >= 0);
    assert.ok(r.vms >= 2);
  });
}
