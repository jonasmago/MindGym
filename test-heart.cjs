// Run the exact self-contained page with DOM stubs for offline checks.
const assert = require('node:assert/strict')
const source = require('node:fs').readFileSync(__dirname+'/heart.html','utf8').split('<script>')[1].split('</script>')[0]
const fields = {}
const document = { getElementById: id => fields[id] ??= {click(){}}, querySelector:()=>({getContext:()=>new Proxy({}, {get:()=>()=>{}})}) }
const {parseRR,decode,show} = require('node:vm').runInNewContext(source+'\n;({parseRR,decode,show})',
  {document, devicePixelRatio:1, addEventListener(){}, clearTimeout})
const rows=parseRR('Example Session 1 at 11:32 am 3 points\r\n800\r\n850\r\n800')
show(rows,'Test')
assert.equal(fields.rmssd.textContent,'50.0')
assert.equal(fields.rate.textContent,73)
assert.deepEqual([...parseRR('RR (s)\n0.8\n0.75')],[800,750])
for(const invalid of ['Sampled IBI\n800\n900','800,900\n900,1000','800\n0','700']) assert.throws(()=>parseRR(invalid))
const read = bytes => decode(new DataView(Uint8Array.from(bytes).buffer))
assert.deepEqual([...read([25,44,1,0,0,0,4,0,2]).rr],[1000,500])
assert.equal(read([1,44,1]).bpm,300)
assert.equal(read([4,80]).contact,false)
assert.equal(read([0,72]).rr.length,0)
assert.throws(()=>read([16,75,10]))
