const fs=require('fs'),assert=require('node:assert')
const nodes={}
global.document={getElementById:id=>nodes[id]??={id,children:[],value:'',showModal(){},querySelector(){return {}},querySelectorAll(){return ['income','low','band'].map(x=>document.getElementById(x))}}}
eval(fs.readFileSync('index.html','utf8').split('<script>')[1].split('</script>')[0]+`
for(const [key,count] of Object.entries({both:34,spend:34,assets:3,arrears:8})){
 $('question').onchange({target:{value:key}})
 assert($('summary').innerHTML.includes('>'+count*2+'<span>%</span></strong>') && $('summary').innerHTML.includes('50가구 중 '+count+'가구'))
 console.log(key,count)
}
for(const band of ['high','below_cutoff','missing_score']){
 $('band').value=band
 for(const key of Object.keys(questions)){
 $('question').onchange({target:{value:key}})
 const expected=rows.filter((h,i)=>questions[key].match(paths[i][23],h)).length
 console.log(key,expected,$("summary").innerHTML)
 assert($('summary').innerHTML.includes(rows.length+'가구 중 '+expected+'가구'))
 assert($('summary').innerHTML.includes('>'+Math.round(expected*1000/rows.length)/10+'<span>%<'))
 }
 console.log(band,$('summary').innerHTML)
}
`)
