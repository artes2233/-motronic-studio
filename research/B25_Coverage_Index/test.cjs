'use strict';
const a=require('node:assert/strict');
const {build,parseCsv,receipt,inputs}=require('./coverage.cjs');
const dir=process.argv[2];
if(!dir)throw Error('usage: node test.cjs /path/to/docs/verification');
const [maps,constants]=inputs(dir);
const x=build(maps,constants,receipt);
a.deepEqual(x.staticCounts,{maps:99,constants:51});
a.equal(x.includedIndividualReadCount,1);
a.equal(x.maps[76].individualRead.raw,16);
a.equal(x.constants.filter(r=>r.individualRead).length,0);
a.ok([...x.maps,...x.constants].every(r=>r.physicalEffect===null));
a.equal(build(maps,constants).includedIndividualReadCount,0);
a.equal(x.reportOnlyAggregate.qualification,'REPORTED_UNION_NOT_RECONSTRUCTED');
a.deepEqual(parseCsv('a;b\r\n"c;d";"e""f\ng"'),[{a:'c;d',b:'e"f\ng'}]);
for(const v of [{rom:'foreign'},{mask:'foreign'},{id:78},{descriptor:0xf748},{address:0xf74c},{tick:1},{sourceCommit:'forged'},{physicalEffect:'invented'}]) {
  a.throws(()=>build(maps,constants,{...receipt,...v}),/pinned report/);
}
a.throws(()=>build(maps.replace('77;F742','76;F742'),constants,receipt),/pinned B25/);
a.throws(()=>build(maps.replace('F748;F74C','F748;F74D'),constants,receipt),/pinned B25/);
a.throws(()=>build(maps,constants.replace('d6a9;2;little','d6a;2;little'),receipt),/pinned B25/);
a.throws(()=>parseCsv('a;b\n"c;d'),/unclosed/);
console.log('PASS 99/51 exact catalogs; 1 report row; 12 negative cases; union not replayed');
