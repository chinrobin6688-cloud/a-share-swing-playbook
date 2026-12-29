// Run with node --test tests/risk.test.cjs. No external dependencies.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const html = fs.readFileSync(path.join(__dirname,'../tools/risk.html'),'utf8');
const source = html.match(/<script>([\s\S]+?)<\/script>/)[1];
function run(changes={},valid=true){
 const fields = [...html.matchAll(/<(?:input|select) id="(\w+)"[^>]*(?:>|$)/g)].map(m=>m[1]);
 assert.deepEqual(fields,['equity','cash','price','stop','target','fee','used','held','sector','budget','board','gap']);
 const vals={equity:100000,cash:100000,price:50,stop:48,target:56,fee:0.3,used:0,held:0,sector:0,budget:1,board:10,gap:10,...changes};
 const rows={};
 const nodes={status:{},reason:{},inputs:{querySelectorAll:()=>fields.map(k=>({value:vals[k]})),addEventListener(){},checkValidity:()=>valid},
 details:{replaceChildren(){},append(row){rows[row.children[0].textContent]=row.children[1].textContent}}};
 const document={getElementById:k=>nodes[k],createElement:()=>({children:[],append(el){this.children.push(el)}})};
 vm.runInNewContext(source,{document});
 return [nodes.status.textContent,nodes.reason.textContent,...Object.values(rows)].join('|');
}
const cases=[
 // v1.1.0: 50/47/60 -> R=3.15 (6.30%), G=9.85 (3.13R), F=1.54R >= 1.5 -> PASS (previously wrongly rejected!)
 [{price:50,stop:47,target:60},['300 股','1.54R','3.13R']],
 // No +20% hard cap anymore! target=90 gives full 12.65R.
 [{price:50,stop:47,target:90},['300 股','12.65R']],
 // A-type breakout +4.0% overshoot (P=104, S=99, R=5.312, R/P=5.11%, F=1.90R) now PASSES (100 shares)!
 [{price:104,stop:99,target:120},['100 股','5.11%','1.90R']],
 // Tight stop can now deploy up to 25% single-stock cap (500 shares @ 50 = 25,000) instead of 20%!
 [{price:50,stop:49,target:60},['500 股','25,000.00']],
 // Default 50/48/56: R=2.15, B=1000 -> 465 shares, A=25000 -> 500 shares -> 400 shares!
 [{},['400 股','2.72R','2.26R','860.00','2,060.00']],
 [{price:51},['放弃','不足 10%']],
 // 10cm exceeds 6.5% cap
 [{price:50,stop:46.8,target:65},['放弃','超过 6.5%']],
 // 20cm board allows up to 8.0% risk
 [{board:20,price:50,stop:46.8,target:65},['200 股','6.70%']],
 [{board:20,price:50,stop:46.15,target:65},['200 股','8.00%']],
 [{board:20,price:50,stop:46.14,target:65},['超过 8.0%']],
 // E-class 120-day new high (target=0) bypasses resistance gate!
 [{price:50,stop:48,target:0},['400 股','新高']],
 [{price:50,stop:46,target:0},['超过 6.5%']],
 // Market tier budgets: yellow 0.6%, orange/limited-gray 0.25%, red/E/full-gray 0%
 [{budget:0.6,price:50,stop:48,target:56},['200 股','50.00%']],
 [{budget:0.25,price:50,stop:48,target:56},['100 股','25.00%']],
 [{budget:0},['不开仓','放弃']],
 [{cash:65000,sector:35000},['不足一手']],
 [{used:3999},['不足一手']],
 [{cash:5000},['不足一手']],
 [{gap:20},['4,060.00']],
 [{stop:51},['检查输入']],
 [{target:45},['检查输入']],
];
for(const [args,words] of cases)test(JSON.stringify(args),()=>{
 const result=run(args);
 for(const word of words)assert.ok(result.includes(word),result);
});
test('missing value',()=>assert.match(run({},false),/检查输入/));
test('yellow: total cap 50% binding at 5000',()=>assert.match(run({budget:.6,cash:55000,held:45000,stop:49,target:60}),/测算上限 100 股/));
test('yellow: exactly at cap',()=>assert.match(run({budget:.6,cash:50000,held:50000,stop:49,target:60}),/短线总仓剩余额度不足一手/));
test('green: total cap 80% binding at 5000',()=>assert.match(run({cash:25000,held:75000,stop:49,target:60}),/测算上限 100 股/));
test('green: total cap exhausted',()=>assert.match(run({cash:20000,held:80000,stop:49,target:60}),/短线总仓剩余额度不足一手/));
test('orange non-E: total cap 25% binding at 5000',()=>assert.match(run({budget:.25,cash:80000,held:20000,stop:49,target:60}),/测算上限 100 股/));
test('group exposure 35% cap',()=>assert.match(run({cash:70000,held:20000,sector:30000,stop:49,target:60}),/测算上限 100 股/));
test('cash plus short exposure cannot exceed equity',()=>assert.match(run({cash:80000,held:30000}),/检查输入/));
test('invalid risk tier',()=>assert.match(run({budget:2}),/检查输入/));
test('nonfinite value rejected',()=>assert.match(run({held:Infinity}),/检查输入/));
test('red/E/gray cannot open even with cash',()=>assert.match(run({budget:0,cash:60000,held:20000}),/当前市场档位不开仓/));
