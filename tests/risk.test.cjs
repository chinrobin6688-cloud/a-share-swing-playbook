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
 assert.deepEqual(fields,['equity','cash','price','stop','target','fee','used','sector','budget','gap']);
 const vals={equity:100000,cash:100000,price:50,stop:48,target:56,fee:0.3,used:0,sector:0,budget:1,gap:10,...changes};
 const rows={};
 const nodes={status:{},reason:{},inputs:{querySelectorAll:()=>fields.map(k=>({value:vals[k]})),addEventListener(){},checkValidity:()=>valid},
 details:{replaceChildren(){},append(row){rows[row.children[0].textContent]=row.children[1].textContent}}};
 const document={getElementById:k=>nodes[k],createElement:()=>({children:[],append(el){this.children.push(el)}})};
 vm.runInNewContext(source,{document});
 return [nodes.status.textContent,nodes.reason.textContent,...Object.values(rows)].join('|');
}
const cases=[
 [{price:50,stop:47,target:60},['放弃','1.54R','3.13R','低于 2R','49.24']],
 [{price:50,stop:47,target:90},['放弃','3.13R','低于 2R']],
 [{price:49.24,stop:47,target:60},['400 股']],
 [{price:49.25,stop:47,target:60},['放弃','低于 2R']],
 [{price:100,stop:95.45,target:120},['2.00R','1.00R','200 股']],
 [{},['400 股','50.13','2.72','2.26','860.00','2,060.00']],
 [{price:51},['放弃','1.54','不足 10%']],
 [{stop:46},['放弃','超过 8%','1.41']],
 [{price:50.13},['300 股']],
 [{price:50.14},['放弃']],
 [{budget:0.5},['200 股']],
 [{budget:0},['不开仓','放弃']],
 [{cash:70000,sector:30000},['不足一手']],
 [{used:2999},['不足一手']],
 [{cash:5000},['不足一手']],
 [{gap:20},['4,060.00']],
 [{stop:51},['检查输入']],
 [{target:45},['检查输入']],
 [{price:50,stop:46.15,target:61},['放弃','8.00%','低于 2R']],
 [{price:50,stop:46.14,target:61},['超过 8%']]
];
for(const [args,words] of cases)test(JSON.stringify(args),()=>{
 const result=run(args);
 for(const word of words)assert.ok(result.includes(word),result);
});
test('missing value',()=>assert.match(run({},false),/检查输入/));
