const fs=require('fs'),assert=require('node:assert')
const nodes={}
global.document={getElementById:id=>nodes[id]??={id,children:[],value:'',showModal(){},querySelector(){return {}},querySelectorAll(){return ['income','low','band'].map(x=>document.getElementById(x))}}}
eval(fs.readFileSync('index.html','utf8').split('<script>')[1].split('</script>')[0]+`
console.log($('summary').innerHTML,$('stats').innerHTML)
assert($('summary').innerHTML.includes('50가구 중 34가구'))
for(const a of keys)for(const b of keys)if(a!==b){
setPair(a,b)
for(let i=1;i<=24;i++){
 seek(i)
 for(const path of paths)assert(scale(path[i-1]).every(v=>v>=0&&v<=100))
 focusHouse=rows[i];draw();openHouse(i)
 assert($('quote').textContent.length>2)
 focusHouse=null
}
}
console.log('ok')
`)
