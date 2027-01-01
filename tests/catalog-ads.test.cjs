const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const read=file=>fs.readFileSync(new URL('../site/'+file,'file://'+__filename),'utf8');
test('the two reserved manual placements are inert in static output',()=>{
  for(const [file,id,placement] of [['index.html','catalogAd','catalog-home'],['details.html','detailAd','catalog-detail']]){
    const html=read(file);
    assert.match(html,new RegExp('<aside id="'+id+'"[^>]*data-ad-placement="'+placement+'"[^>]*hidden'));
    assert.match(html,/script-src 'self'/);
    assert.doesNotMatch(html,/data-manual-ad-ready|data-ad-slot|googlesyndication|adsbygoogle/);
  }
});
test('all supported locales label advertising and avoid the ad-free marketing promise',()=>{
  for(const lang of ['en','ar','zh'])assert.ok(JSON.parse(read(lang+'.json')).advertisement);
  assert.doesNotMatch(read('index.html'),/ad-free|بلا إعلانات|无广告/i);
});
