// Chromium 109, the last engine for Windows 7, needs the Playwright of its time, and that one cannot wait for a condition
// under the content policy of the page. The policy is switched off here, for this browser in tests only.
const pw=require(process.env.PLAYWRIGHT109)
exports.chromium={async launch(o={}){const b=await pw.chromium.launch({...o,executablePath:process.env.CHROMIUM109||undefined}),page=b.newPage.bind(b);b.newPage=x=>page({...x,bypassCSP:true});return b}}
