/* Workspace navigation, accessibility preferences, and the grounded course coach. */
let workspacePrefs={theme:'dark',text_size:16},coachData=null,coachBusy=false,commandIndex=[];
function applyAppearance(prefs){
 workspacePrefs=prefs;document.body.dataset.theme=prefs.theme;
 document.documentElement.style.fontSize=prefs.text_size+'px';
 const button=$('#theme-toggle');if(button){button.textContent=prefs.theme==='dark'?'☼':'◐';button.setAttribute('aria-label',prefs.theme==='dark'?'Use light appearance':'Use dark appearance');}
}
async function initWorkspace(){
 try{applyAppearance(await api('preferences'));}catch(error){toast('Appearance settings unavailable: '+error.message);}
 const actions=document.createElement('div');actions.className='workspace-actions';
 actions.innerHTML='<button id="open-command" class="icon-button" aria-label="Open command menu" title="Command menu (Ctrl or Command K)">⌘ K</button><button id="theme-toggle" class="icon-button" aria-label="Use light appearance">☼</button><button id="workspace-settings" class="icon-button" aria-label="Reading and appearance settings">Aa</button>';
 $('#topbar').append(actions);applyAppearance(workspacePrefs);
 $('#open-command').onclick=()=>openCommandMenu();
 $('#theme-toggle').onclick=async()=>{try{applyAppearance(await api('preferences',{theme:workspacePrefs.theme==='dark'?'light':'dark'}));}catch(error){toast(error.message);}};
 $('#workspace-settings').onclick=()=>openAppearance();
 const launch=document.createElement('button');launch.id='coach-launch';launch.className='coach-launch';launch.textContent='✳ Ask Rooted';launch.setAttribute('aria-label','Ask the Rooted course assistant');launch.onclick=()=>location.hash=coachHref();document.body.append(launch);
 document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();openCommandMenu();}});
}
function currentCoachContext(){
 const parts=location.hash.split('?')[0].split('/');
 if(parts[1]==='lesson'&&course.lessons.some(l=>l.id===parts[2]))return {lesson_id:parts[2]};
 if(parts[1]==='labs'&&parts[2])return {mission_id:parts[2]};
 const query=new URLSearchParams(location.hash.split('?')[1]||'');return {lesson_id:query.get('lesson')||undefined,mission_id:query.get('mission')||undefined};
}
function coachHref(){const c=currentCoachContext();return '#/assistant'+(c.lesson_id?'?lesson='+encodeURIComponent(c.lesson_id):c.mission_id?'?mission='+encodeURIComponent(c.mission_id):'');}
function openAppearance(){
 let dialog=$('#appearance-dialog');if(!dialog){dialog=document.createElement('dialog');dialog.id='appearance-dialog';dialog.className='appearance-dialog';document.body.append(dialog);}
 dialog.innerHTML=`<div class="dialog-top"><h2>Your reading space</h2><button class="icon-button" data-close aria-label="Close appearance settings">×</button></div><p>Choose a palette and text size that feel comfortable. These preferences stay with this local workspace.</p><form id="appearance-form"><label for="appearance-theme">Appearance</label><select id="appearance-theme" name="theme"><option value="dark" ${workspacePrefs.theme==='dark'?'selected':''}>Terminal charcoal</option><option value="light" ${workspacePrefs.theme==='light'?'selected':''}>Daylight slate</option></select><label for="appearance-size">Reading size</label><select id="appearance-size" name="text_size">${[16,18,20].map(n=>`<option value="${n}" ${workspacePrefs.text_size===n?'selected':''}>${n===16?'Standard':n===18?'Comfortable':'Large'} · ${n}px</option>`).join('')}</select><div class="button-row"><button class="button">Save appearance</button></div></form>`;
 $('[data-close]',dialog).onclick=()=>dialog.close();
 $('#appearance-form').onsubmit=async e=>{e.preventDefault();const data=new FormData(e.target);try{applyAppearance(await api('preferences',{theme:data.get('theme'),text_size:Number(data.get('text_size'))}));dialog.close();toast('Your reading preferences are saved');}catch(error){toast(error.message);}};dialog.showModal();
}
function commandEntries(query){
 const nav=[['Today','Your next learning step','#/dashboard'],['Course assistant','Ask for an explanation or a lab nudge','#/assistant'],['Interactive studios','Explore permissions, pipelines and network flow','#/studios'],['Lab Studio','Independent terminal missions','#/labs'],['Spaced review','Practice recalling an idea','#/review'],['Learning path','Browse all eight modules','#/curriculum'],['Command library','Look up a Linux command','#/reference'],['My notebook','Find your saved observations','#/notes'],['Saved lessons','Return to something useful','#/bookmarks'],['Progress','See your completed work','#/progress']].map(([title,detail,href])=>({title,detail,href,type:'Workspace'}));
 const lessons=course.lessons.map(l=>({title:l.title,detail:l.summary,href:'#/lesson/'+l.id+'/learn',type:'Lesson'}));
 const q=query.trim().toLowerCase();return [...nav,...lessons,...commandIndex].filter(item=>!q||[item.title,item.detail].join(' ').toLowerCase().includes(q)).slice(0,q?15:9);
}
async function openCommandMenu(){
 let dialog=$('#command-dialog');if(!dialog){dialog=document.createElement('dialog');dialog.id='command-dialog';dialog.className='command-palette';document.body.append(dialog);}
 dialog.innerHTML='<div class="command-search"><span aria-hidden="true">⌕</span><input id="command-input" type="search" aria-label="Search the workspace" placeholder="Find a lesson, command or workspace…" autocomplete="off"><button class="icon-button" data-close aria-label="Close command menu">Esc</button></div><div id="command-results" class="command-results"></div><div class="command-footer">Use Tab to choose a result. Enter opens it.</div>';
 const draw=()=>{$('#command-results').innerHTML=commandEntries($('#command-input').value).map(item=>`<a class="command-result" href="${esc(item.href)}"><div><strong>${esc(item.title)}</strong><span>${esc(item.detail)}</span></div><small>${item.type}</small></a>`).join('')||'<p class="empty-search">No match. Try a topic such as permissions, DNS or Python.</p>';};
 $('[data-close]',dialog).onclick=()=>dialog.close();$('#command-results').onclick=e=>{if(e.target.closest('a'))dialog.close();};$('#command-input').oninput=draw;$('#command-input').onkeydown=e=>{if(e.key==='Enter'){const first=$('.command-result',dialog);if(first){e.preventDefault();dialog.close();location.hash=first.getAttribute('href').slice(1);}}};draw();dialog.showModal();$('#command-input').focus();
 if(!commandIndex.length){try{const ref=await api('reference');commandIndex=ref.commands.map(([title,meaning,example,detail])=>({title,detail:meaning+' · '+example,href:'#/reference/commands?q='+encodeURIComponent(title),type:'Command'}));if(dialog.open)draw();}catch(error){toast(error.message);}}
}
function coachText(text){
 const segments=String(text||'').split(/```(?:[a-zA-Z0-9_-]+)?\n?/);
 return segments.map((segment,i)=>i%2?`<pre><code>${esc(segment)}</code></pre>`:segment.split(/\n\n+/).filter(Boolean).map(p=>`<p>${esc(p).replace(/\n/g,'<br>')}</p>`).join('')).join('');
}
async function assistantView(version){const data=await api('assistant');if(version!==routeVersion)return;coachData=data;drawCoach();}
function drawCoach(){
 const c=currentCoachContext(),l=course.lessons.find(item=>item.id===c.lesson_id);
 main.innerHTML=`<div class="page-heading coach-heading"><div><div class="eyebrow">ASK · REASON · TRY</div><h1>A little guidance. A deeper understanding.</h1><p>Your course companion for the question between reading and doing.</p></div><span class="badge green">${esc(coachData.label||'Course coach')}</span></div><div class="coach-layout"><section class="coach-chat"><div class="coach-context"><span>✳ Rooted assistant</span><span>${l?'With context: '+esc(l.title):c.mission_id?'With context: '+esc(c.mission_id):'Grounded in your course'}</span></div><div id="coach-feed" class="coach-feed" aria-live="polite" aria-label="Assistant conversation">${coachData.history.length?coachData.history.map(renderCoachMessage).join(''):`<div class="coach-empty"><span class="coach-emblem" aria-hidden="true">✳</span><h2>Let’s make the idea clear.</h2><p>Ask for a simpler explanation, compare two concepts, or work through the next step of a lab. I’ll point to the course material behind the answer.</p><div class="coach-prompts">${coachPrompts().map(p=>`<button data-coach-prompt="${esc(p)}">${esc(p)}</button>`).join('')}</div></div>`}</div><form id="coach-form" class="coach-composer"><label class="sr-only" for="coach-input">Your question</label><textarea id="coach-input" rows="3" maxlength="${coachData.limits?.message_characters||2000}" placeholder="What would you like to understand?" required></textarea><div class="coach-compose-bottom"><span>${esc(coachData.description||'Local course guidance. No commands are executed.')}</span><button class="button" ${coachBusy?'disabled':''}>${coachBusy?'Finding guidance…':'Ask Rooted'}</button></div></form></section><aside class="coach-aside"><section class="panel"><div class="eyebrow">A GOOD QUESTION OPENS A DOOR</div><h3>Ways to use your assistant</h3><div class="coach-prompts compact">${coachPrompts().map(p=>`<button data-coach-prompt="${esc(p)}">${esc(p)}</button>`).join('')}</div></section><section class="panel"><h3>Learn through evidence</h3><p class="study-plan">Follow the source links. Predict an outcome. Test a small example in the lab, then explain what happened in your own words.</p><a class="text-link" href="#/labs/playground">Try an idea in the scratch lab</a></section><section class="panel"><h3>Assistant modes</h3><p class="study-plan">${coachData.mode==='local-ai'?'Your configured local model: '+esc(coachData.model):'The offline coach uses authored explanations and course retrieval. It is not a generative AI model.'}</p>${rootedAndroid()?'<p class="study-plan">This Android edition includes the offline course coach. Local generative AI configuration is available in the desktop edition.</p>':''}<details class="coach-settings" ${rootedAndroid()?'hidden':''}><summary>Using a local AI model</summary><p>Optional: run your own Ollama service and an already installed model on the same computer as Rooted. Set the model name before starting the app:</p><pre><code>ROOTED_OLLAMA_MODEL=YOUR_INSTALLED_MODEL python3 -m rooted.app</code></pre><p>Rooted does not download models. Only your question and relevant course or selected lab excerpts go to that local service; saved notes and conversation history are not sent. Generated answers need verification. If the service is unavailable, the offline coach remains available.</p></details></section><section class="panel"><h3>Your conversation</h3><p class="study-plan">Saved in this local workspace. Clearing it leaves course progress, notes and lab files intact.</p><button class="button secondary small" data-clear-coach ${coachData.history.length?'':'disabled'}>Clear conversation</button></section></aside></div>`;
 $('#coach-form').onsubmit=askCoach;
 main.querySelectorAll('[data-coach-prompt]').forEach(button=>button.onclick=()=>{$('#coach-input').value=button.dataset.coachPrompt;$('#coach-input').focus();});
 $('[data-clear-coach]').onclick=()=>confirmClearCoach();
 const feed=$('#coach-feed');feed.scrollTop=feed.scrollHeight;
}
function coachPrompts(){const c=currentCoachContext();return c.mission_id?['I’m stuck. Give me a nudge without the full solution.','Why did my last command fail?','How can I check my result?']:c.lesson_id?['Explain this lesson with a simple example.','What is a common mistake here?','Give me a question to think through.']:['What is the difference between a shell and a terminal?','How do Linux permissions work?','Explain a pipeline with an example.','What should I practice next?'];}
function renderCoachMessage(message){
 const sources=message.sources||[];
 return `<article class="coach-message ${message.role==='user'?'user':'assistant'}"><div class="coach-speaker">${message.role==='user'?'You':'✳ Rooted'}</div><div class="coach-message-body">${coachText(message.text)}${sources.length?`<div class="coach-sources"><span>Continue with the source</span>${sources.map(source=>`<a class="coach-source" href="${esc(safeCoachHref(source.href||('#/lesson/'+source.lesson_id+'/learn')))}"><strong>${esc(source.title)}</strong>${source.excerpt?`<small>${esc(source.excerpt)}</small>`:''}</a>`).join('')}</div>`:''}${message.commands?.length?`<div class="coach-commands">${message.commands.map(item=>`<div><code>${esc(item.command)}</code><button class="icon-button" data-copy="${esc(item.command)}">Copy</button><p>${esc(item.explanation||'Try this in the appropriate practice environment.')}</p></div>`).join('')}</div>`:''}${message.suggestions?.length?`<div class="coach-prompts followups">${message.suggestions.map(p=>`<button data-coach-prompt="${esc(p)}">${esc(p)}</button>`).join('')}</div>`:''}</div></article>`;
}
async function askCoach(e){
 e.preventDefault();if(coachBusy)return;
 const message=$('#coach-input').value.trim();if(!message)return;
 const version=routeVersion,context=currentCoachContext();coachBusy=true;const button=$('button',$('#coach-form'));button.disabled=true;button.textContent='Finding guidance…';
 try{const data=await api('assistant',{action:'ask',message,...context});if(version!==routeVersion)return;coachData=data;coachBusy=false;drawCoach();$('#coach-input').focus();}
 catch(error){toast(error.message);if(button.isConnected){button.disabled=false;button.textContent='Ask Rooted';}}finally{coachBusy=false;}
}
function confirmClearCoach(){
 let dialog=$('#coach-clear-dialog');if(!dialog){dialog=document.createElement('dialog');dialog.id='coach-clear-dialog';document.body.append(dialog);}
 dialog.innerHTML='<h2>Clear this conversation?</h2><p>Your course progress, notes and lab work stay saved. This removes only the assistant conversation.</p><div class="button-row"><button class="button secondary" data-cancel>Keep conversation</button><button class="button" data-clear>Clear conversation</button></div>';
 $('[data-cancel]',dialog).onclick=()=>dialog.close();$('[data-clear]',dialog).onclick=async()=>{try{const version=routeVersion,data=await api('assistant',{action:'clear'});dialog.close();if(version===routeVersion){coachData=data;drawCoach();}}catch(error){toast(error.message);}};dialog.showModal();
}
function academyIcon(name){
 const paths={today:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',book:'M4 4h6l2 2 2-2h6v15h-6l-2 2-2-2H4z M12 6v15',studio:'M4 5h16v14H4z M8 2v6 M16 16v6 M2 12h6 M17 9h5 M10 10h4v4h-4z',terminal:'M3 4h18v16H3z M7 9l3 3-3 3 M13 15h4',coach:'M12 2v5 M12 17v5 M2 12h5 M17 12h5 M5 5l4 4 M15 15l4 4 M5 19l4-4 M15 9l4-4',review:'M4 10a8 8 0 1 1 1 8 M4 4v6h6 M12 8v5l3 2',search:'M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14 M15 15l6 6',note:'M5 3h14v18H5z M8 8h8 M8 12h8 M8 16h5',bookmark:'M6 3h12v18l-6-4-6 4z',progress:'M3 20h18 M6 16v-4 M12 16V7 M18 16V3'};
 return `<svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]||paths.book}"></path></svg>`;
}
function updateCoachLaunch(){const button=$('#coach-launch');if(button)button.hidden=location.hash.split('?')[0].split('/')[1]==='assistant'||document.body.classList.contains('focus-reading');}
function addAcademyLearningLinks(){
 const hero=$('.today-hero');if(!hero)return;
 hero.insertAdjacentHTML('afterend',`<section class="academy-banner"><div class="academy-banner-mark" aria-hidden="true">✳</div><div><div class="eyebrow">YOUR COURSE COMPANION</div><h2>Ask a question. Build a way of thinking.</h2><p>Untangle an idea, compare two concepts, or talk through the next step of a lab.</p></div><a class="button secondary" href="#/assistant">Ask Rooted</a></section><div class="section-heading"><div><h2>See the idea in motion</h2><p>Change an input. Predict an outcome. Find out why it works.</p></div><a class="text-link" href="#/studios">All interactive studios</a></div><div class="academy-studio-grid">${[['permissions','01','Permission workbench','Build a permission mode from its bits. See what changes for files and directories.'],['pipeline','02','Pipeline explorer','Follow real text through each stage of a command pipeline.'],['network','03','A request, step by step','Trace DNS, TCP, TLS and HTTP, and locate where a connection can fail.']].map(([id,n,title,text])=>`<a class="academy-studio-card" href="#/studios/${id}"><div class="studio-card-label"><span>INTERACTIVE MODEL</span><span>${n}</span></div><h3>${title}</h3><p>${text}</p><span class="text-link">Explore the model</span></a>`).join('')}</div>`);
}

function safeCoachHref(href){return typeof href==='string'&&(/^(#\/|https:\/\/)/).test(href)?href:'#/curriculum';}
