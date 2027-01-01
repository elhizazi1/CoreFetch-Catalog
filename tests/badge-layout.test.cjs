const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const js=fs.readFileSync(new URL('../site/store.js','file://'+__filename),'utf8');
const css=fs.readFileSync(new URL('../site/store.css','file://'+__filename),'utf8');
function node(tag,cls='',text=''){
 const classes=new Set(cls.split(' ').filter(Boolean));
 return {tag,children:[],textContent:text,classList:{add(...v){v.forEach(x=>classes.add(x));},contains(x){return classes.has(x);}},setAttribute(){},append(...v){this.children.push(...v);}};
}
function build(a,builds=[a],options={}){
 const code=js.slice(js.indexOf('const badgeMarks='),js.indexOf('function lrow('));
 const ctx=vm.createContext({el:node,document:{createElementNS:(ns,tag)=>node(tag)},t:(k,args)=>args?k+args.count:k,tn:(k,n)=>k+n,count:{format:String},
 providerLabel:a=>a.providerKind==='official'?'Official release':'Compatible alternative',roleText:a=>a.role,publisherBadge:a=>a.pub?{title:'publisher metadata'}:null,
 vtBadge:a=>a.scan===false?null:node('span','badge badge-capsule vt-badge','scan'),platformNames:{github:'GitHub',fdroid:'F-Droid',play:'Google Play',izzy:'IzzyOnDroid',gitlab:'GitLab'},
 cardPlatforms:a=>a.platforms||['github']});
 const fn=vm.runInContext(code+';summaryBadges',ctx);
 return fn(a,builds,options);
}
const wide=x=>x.classList.contains('badge-wide');
test('all regular, unconfirmed, beta and provider cards use a two-column identity row plus one full-width scan row',()=>{
 for(const a of [{role:'mandatory'},{role:'unclassified',pendingReview:true},{role:'optional',beta:true},{providerKind:'official'},{providerKind:'fork',providerChannel:'Release candidate'}]){
  const w=build(a);assert(w.classList.contains('badge-grid'));
  assert.equal(w.children.length,3);
  assert.equal(wide(w.children[0]),false);assert.equal(wide(w.children[1]),false);
  assert(w.children[1].classList.contains('badge-platform'));assert(w.children[2].classList.contains('vt-badge'));assert(wide(w.children[2]));
 }
});
test('extra metadata and platforms pair after the fixed identity and scan rows',()=>{
 const a={role:'optional',platforms:['github','fdroid','play'],price:'iap'};
 const w=build(a);assert.equal(w.children.length,6);
 assert(w.children[2].classList.contains('vt-badge'));assert(wide(w.children[2]));
 assert.equal(wide(w.children[3]),false);assert.equal(wide(w.children[4]),false);assert(wide(w.children[5]));
});
test('a missing scan or platform never creates a fake status badge; list mode stays a flow',()=>{
 const a={role:'unclassified',statusOnly:true,queued:true,platforms:[],scan:false};
 const w=build(a);assert.equal(w.children.length,1);assert(wide(w.children[0]));
 const list=build({role:'mandatory'},undefined,{grid:false});assert(list.classList.contains('badge-flow'));assert(list.children.every(x=>!wide(x)));
});
test('pending and provider cards no longer have app-specific layout exceptions',()=>{
 assert.doesNotMatch(js,/grid:\s*!pending|grid:\s*a\.pk\s*!==/);
 assert.match(css,/container-type:inline-size/);
 assert.match(js,/providerCatalog\.forEach\(\(project,i\)=>providerRail\.children\[i\]/);
});
