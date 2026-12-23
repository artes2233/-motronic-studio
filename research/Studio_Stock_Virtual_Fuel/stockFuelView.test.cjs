const {createStockFuelView:create}=require('./stockFuelView.cjs');
function run(create){
const v=create();let n=0;
const ok=x=>{if(!x)throw Error('fail '+n);n++};
const x=(slot=0,run='a'.repeat(32),epoch=1)=>({run,epoch,slot,start:100+100*slot,end:200+100*slot,source:'STOCK_B25_NATIVE'});
const w=(x,raw=564)=>({...x,kind:'GUEST_W16',address:17624,tick:x.start+1,raw});
const b=x=>({...x,kind:'GUEST_OPERAND_U8',address:17993,tick:x.start+3,raw:55});
const f=x=>({...x,kind:'BOARD_WORKING_5',address:24640,tick:x.start+10,ackTick:x.start+20,complete:true,ackVerified:true,bytes:[1,2,3,52,2]});
let a=x();ok(v.snapshot().status==='OFF'); ok(v.start(a).status==='PENDING');
ok(v.observe('word44D8',w(a)));ok(v.observe('byte4649',b(a)));ok(v.observe('receiver6040',f(a)));let z=v.finish(a);
ok(z.word44D8.value===564&&z.byte4649.value===55&&z.receiver6040.wordMatch==='SAME_WINDOW_VALUE_MATCH');
z.receiver6040.bytes[0]=9;ok(v.snapshot().receiver6040.bytes[0]===1);
a=x(1);ok(v.start(a).word44D8.value===null);ok(!v.observe('word44D8',w(x(0))));ok(!v.observe('word44D8',w({...a,run:'b'.repeat(32)})));ok(!v.observe('word44D8',w({...a,epoch:2})));
ok(v.observe('word44D8',w(a)));ok(!v.observe('receiver6040',{...f(a),ackVerified:false}));z=v.finish(a);ok(z.word44D8.value===564&&z.byte4649.status==='NO_FRESH_BYTE'&&z.receiver6040.status==='NO_FRESH_ACK');
a=x(2);v.start(a);ok(v.observe('word44D8',w(a,500)));ok(v.observe('receiver6040',f(a)));z=v.finish(a);ok(z.receiver6040.wordMatch==='DIFFERENT_VALUE'&&z.word44D8.value===500&&z.receiver6040.value===564);
a=x(3);v.start(a);ok(!v.observe('byte4649',{...b(a),source:'ARCHIVE'}));ok(!v.observe('byte4649',{...b(a),tick:a.end}));ok(v.observe('byte4649',b(a)));ok(!v.observe('byte4649',b(a)));ok(v.finish(a).byte4649.value===null);
a=x(4);v.start(a);ok(!v.observe('receiver6040',{...f(a),ackTick:a.end}));ok(v.off().word44D8.value===null);ok(!v.observe('word44D8',w(a)));ok(v.start(a).status==='OFF');
a=x(5);v.start(a);ok(v.finish({...a,slot:4}).status==='OFF');
a=x(6);v.start(a);ok(!v.observe('receiver6040',{...f(a),bytes:Array(5)}));ok(v.finish(a).receiver6040.status==='NO_FRESH_ACK');
a=x(0,'b'.repeat(32));ok(v.start(a).status==='PENDING');ok(v.observe('word44D8',{...w(a),tick:a.start+19}));ok(v.observe('receiver6040',f(a)));ok(v.finish(a).receiver6040.wordMatch==='NO_ORDERED_WORD');
ok(v.start(x(7)).status==='OFF');a=x(0,'b'.repeat(32),2);ok(v.start(a).status==='PENDING');ok(!v.observe('receiver6040',{...f(a),kind:'STARTUP_PACKET'}));ok(!v.observe('receiver6040',f(a)));ok(v.finish(a).receiver6040.status==='NO_FRESH_ACK');
return n;
}
console.log(run(create)+' fixture assertions passed');
