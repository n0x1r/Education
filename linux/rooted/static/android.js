/* Optional native integrations. The browser app remains fully usable without them. */
function rootedAndroid(){return window.RootedAndroid||null;}
async function saveRootedDownload(blob,name){
 const bridge=rootedAndroid();
 if(bridge&&typeof bridge.saveFile==='function'){
  if(blob.size>20*1024*1024)throw Error('This file is too large for the Android save dialog.');
  const encoded=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]);reader.onerror=()=>reject(Error('Could not prepare this download.'));reader.readAsDataURL(blob);});
  bridge.saveFile(name,blob.type||'application/octet-stream',encoded);
  toast('Choose where to save your file.');return;
 }
 const url=URL.createObjectURL(blob),link=document.createElement('a');link.href=url;link.download=name;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 toast('Your download is ready');
}
function printRootedPage(){const bridge=rootedAndroid();if(bridge&&typeof bridge.printPage==='function')bridge.printPage();else window.print();}
document.addEventListener('click',async event=>{
 const link=event.target.closest('a[download]');
 if(!link||!rootedAndroid())return;
 const url=new URL(link.href,location.href);
 if(url.origin!==location.origin)return;
 event.preventDefault();
 try{const response=await fetch(url.href);if(!response.ok)throw Error('Could not prepare the download.');await saveRootedDownload(await response.blob(),link.getAttribute('download')||'rooted-download');}catch(error){toast(error.message);}
},true);
window.addEventListener('rooted:background',()=>{if(typeof flushNotes==='function')flushNotes().catch(()=>{});});
