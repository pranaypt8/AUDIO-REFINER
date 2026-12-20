const input=document.getElementById('audio-files');
const zone=document.getElementById('dropzone');
const queue=document.getElementById('file-queue');
const count=document.getElementById('queue-count');
const search=document.getElementById('file-search');
const filter=document.getElementById('status-filter');

function showFiles(files){
  if(!queue)return;
  queue.replaceChildren();
  if(count)count.textContent=`${files.length} ${files.length===1?'file':'files'}`;
  if(!files.length){const empty=document.createElement('div');empty.className='queue-empty';empty.textContent='Selected files will appear here before processing.';queue.append(empty);return;}
  Array.from(files).forEach(file=>{
    const row=document.createElement('div');row.className='queue-row';
    const icon=document.createElement('span');icon.className='queue-file-icon';icon.textContent='♫';
    const text=document.createElement('span');text.className='queue-file-text';
    const name=document.createElement('b');name.textContent=file.name;
    const meta=document.createElement('small');meta.textContent=`${(file.size/1048576).toFixed(2)} MB · ${file.name.split('.').pop().toUpperCase()}`;
    const state=document.createElement('span');state.className='queue-state';state.textContent='READY';
    text.append(name,meta);row.append(icon,text,state);queue.append(row);
  });
}
if(input){input.addEventListener('change',()=>showFiles(input.files));if(zone){for(const ev of ['dragenter','dragover'])zone.addEventListener(ev,e=>{e.preventDefault();zone.classList.add('dragging')});for(const ev of ['dragleave','drop'])zone.addEventListener(ev,e=>{e.preventDefault();zone.classList.remove('dragging')});zone.addEventListener('drop',e=>{if(e.dataTransfer.files.length){input.files=e.dataTransfer.files;showFiles(input.files)}})}}
function filterLibrary(){const rows=document.querySelectorAll('.library-row');if(!rows.length)return;const query=(search?.value||'').trim().toLowerCase();const status=filter?.value||'all';let visible=0;rows.forEach(row=>{const show=row.dataset.name.includes(query)&&(status==='all'||row.dataset.status===status);row.classList.toggle('hidden',!show);if(show)visible++});document.getElementById('no-matches')?.classList.toggle('hidden',visible>0)}
search?.addEventListener('input',filterLibrary);filter?.addEventListener('change',filterLibrary);