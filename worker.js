'use strict';
/* Streaming, bounded-memory TSV scan. Quoted CSV-style TSV fields are supported. */
let scanned=0,matches=0,percent=0,batch=[],last=0,header=null;
function info(type,extra={}) {postMessage({type,scanned,matches,percent,...extra});}
function flush(){if(batch.length){info('batch',{rows:batch});batch=[];}}
function parseRecord(s) {
 if(!s.includes('"'))return s.split('\t');
 let row=[],value='',quoted=false,atStart=true;
 for(let i=0;i<s.length;i++){const c=s[i];if(quoted){if(c==='"'){if(s[i+1]==='"'){value+='"';i++;}else quoted=false;}else value+=c;}else if(c==='\t'){row.push(value);value='';atStart=true;}else if(c==='"'&&atStart){quoted=true;atStart=false;}else{value+=c;atStart=false;}}
 if(quoted)return null;row.push(value);return row;
}
self.onmessage=async({data:o})=>{
 let reader;
 try{
 let bytes=0;const stream=o.file.stream().pipeThrough(new TransformStream({transform(chunk,controller){bytes+=chunk.byteLength;percent=Math.min(100,100*bytes/o.file.size);controller.enqueue(chunk);}}));
 let decoded=stream;
 if(/\.xz$/i.test(o.file.name)){const {XzReadableStream}=await import('https://cdn.jsdelivr.net/npm/xz-decompress@0.2.3/+esm');decoded=new XzReadableStream(stream);}
 else if(!/\.(tsv|txt)$/i.test(o.file.name))throw Error('Choose a TSV or TSV.XZ file. Extract ZIP first.');
 reader=decoded.getReader(); const decoder=new TextDecoder('utf-8'), words=o.query.toLowerCase().split(/\s+/).filter(Boolean), needle=o.query.toLowerCase();let carry='',record='',displayed=0;
 function consume(line){
   record+=(record?'\n':'')+line.replace(/\r$/,'');const row=parseRecord(record);
   if(row===null){if(record.length>4*1024*1024)throw Error('An oversized or malformed quoted TSV record was found.');return false;}
   record='';
   if(!header){header=row;header[0]=header[0].replace(/^\uFEFF/,'');if(header.length<2)throw Error('Expected a tab-delimited header.');info('header',{headers:header});return false;}
   if(row.length!==header.length)throw Error('TSV column count differs from header near record '+(scanned+1)+'.');
   scanned++;
   const text=o.field>=0?(row[o.field]||'').toLowerCase():row.join('\t').toLowerCase();
   const hit=!words.length||(o.mode==='exact'?(o.field>=0?text===needle:row.some(v=>v.toLowerCase()===needle)):words.every(w=>text.includes(w)));
   if(hit){matches++;if(displayed<o.limit){batch.push(row);displayed++;if(batch.length>=25)flush();}if(displayed>=o.limit&&!o.full)return true;}
   return false;
 }
 for(;;){let {value,done}=await reader.read();if(done)break;carry+=decoder.decode(value,{stream:true});let lines=carry.split('\n');carry=lines.pop();for(const line of lines){if(consume(line)){flush();info('done',{complete:false});reader.cancel().catch(()=>{});return;}}if(carry.length>4*1024*1024)throw Error('An oversized TSV line was found.');if(Date.now()-last>350){flush();info('progress');last=Date.now();}}
 carry+=decoder.decode();if(carry)consume(carry);if(record)throw Error('Unclosed quoted TSV field at end of file.');if(!header)throw Error('No header found.');flush();percent=100;info('done',{complete:true});
 }catch(e){flush();info('error',{message:String(e.message||e)});if(reader)reader.cancel().catch(()=>{});}
};
