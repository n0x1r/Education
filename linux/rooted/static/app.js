'use strict';
const $ = (s,root=document)=>root.querySelector(s);
const esc = s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let course, progress={}, reference, activeLesson=null, activeState=null, activeTab='learn', routeVersion=0, terminalBusy=false;
const quizReviews={}, pendingNotes=new Map(), noteWrites=new Map();
const main=$('#main');
async function api(path,body){
 const response=await fetch('/api/'+path,body?{method:'POST',headers:{'Content-Type':'application/json','X-Rooted-Client':'1'},body:JSON.stringify(body)}:{});
 const value=await response.json(); if(!response.ok)throw Error(value.error||'Request failed');return value;
}
function toast(text){$('#toast').textContent=text;$('#toast').classList.add('show');clearTimeout(toast.timer);toast.timer=setTimeout(()=>$('#toast').classList.remove('show'),3500);}
function moduleLessons(id){return course.lessons.filter(l=>l.module===id);}
function doneCount(id){return moduleLessons(id).filter(l=>progress[l.id]?.completed).length;}
function completed(){return course.lessons.filter(l=>progress[l.id]?.completed).length;}
function nextLesson(){return course.lessons.find(l=>!progress[l.id]?.completed)||course.lessons[0];}
function progressBar(n,d){return `<div class="progress" role="progressbar" aria-valuenow="${n}" aria-valuemin="0" aria-valuemax="${d}" aria-label="${n} of ${d} lessons complete"><span style="width:${n/d*100}%"></span></div>`;}
function sidebar(){
 const section=location.hash.split('?')[0].split('/')[1]||'dashboard',selected=location.hash.split('?')[0].split('/')[2];
 const activeModule=section==='lesson'?course.lessons.find(l=>l.id===selected)?.module:selected;
 const nav=(href,icon,label,active)=>`<a class="nav-link ${active?'active':''}" href="#/${href}" ${active?'aria-current="page"':''}><span class="nav-icon" aria-hidden="true">${academyIcon(icon)}</span>${label}</a>`;
 $('#sidebar').innerHTML=`<a class="brand" href="#/dashboard"><span class="mark" aria-hidden="true">✳</span>rooted<span style="color:var(--academy-accent)">.</span></a><div class="brand-note">LINUX LEARNING LAB</div><div class="nav-label">Your workspace</div><nav aria-label="Study tools">${nav('dashboard','today','Today',section==='dashboard')}${nav('curriculum','book','Learning path',section==='curriculum'&&!selected)}${nav('studios','studio','Interactive studios',section==='studios')}${nav('labs','terminal','Lab Studio',section==='labs')}${nav('assistant','coach','Rooted assistant',section==='assistant')}${nav('review','review','Spaced review',section==='review')}</nav><details class="sidebar-group" open><summary>Your resources</summary><nav aria-label="Your resources">${nav('reference','search','Command library',section==='reference')}${nav('notes','note','My notebook',section==='notes')}${nav('bookmarks','bookmark','Saved lessons',section==='bookmarks')}${nav('progress','progress','My progress',section==='progress')}</nav></details><details class="sidebar-group course-group" ${course.modules.some(m=>m.id===activeModule)?'open':''}><summary>Course modules <span>8</span></summary><nav aria-label="Course modules">${course.modules.map(m=>`<a class="nav-link module-nav ${activeModule===m.id?'active':''}" href="#/curriculum/${m.id}" ${activeModule===m.id?'aria-current="page"':''}><span class="num">${String(m.number).padStart(2,'0')}</span>${esc(m.title)}</a>`).join('')}</nav></details><div class="side-bottom"><a class="side-progress" style="display:block" href="#/progress"><strong>Your learning, in progress</strong>${progressBar(completed(),course.lessons.length)}<p>${completed()} of ${course.lessons.length} lessons complete</p></a><div class="side-status">A place to reason, build and remember.</div></div>`;
}

function moduleCard(m){const total=moduleLessons(m.id).length,n=doneCount(m.id);return `<a class="module-card" style="--accent:${m.color}" href="#/curriculum/${m.id}"><div class="card-top"><span class="module-icon" aria-hidden="true">${m.icon}</span><span class="module-no">MODULE ${String(m.number).padStart(2,'0')}</span></div><h3>${esc(m.title)}</h3><p>${esc(m.topics)}</p><div class="card-bottom"><div class="card-meta"><span>${total-1} lessons + field mission</span><span>${n?`${n}/${total} complete`:'At your pace'}</span></div>${progressBar(n,total)}</div></a>`;}
function dashboard(){
 const next=nextLesson(),mod=course.modules.find(m=>m.id===next.module),n=completed();
 main.innerHTML=`<div class="page-heading"><div><div class="eyebrow">A little curiosity goes a long way</div><h1>Make yourself at home in Linux.</h1><p>Understand the concepts. Try the commands. Build your confidence.</p></div><span class="badge mono">LEARN BY DOING</span></div><section class="hero" aria-label="Continue learning"><div class="hero-copy"><div class="eyebrow">✳ From your first prompt to your own scripts</div><h2>Big possibilities.<br>One command at a time.</h2><p>Eight connected modules. A space to experiment.<br>Everything you need to start putting Linux to work.</p><a class="button lime" href="#/lesson/${next.id}/learn">${n?'Continue learning':'Begin your journey'} <span aria-hidden="true">⌘</span></a></div><div class="hero-art" aria-hidden="true"><div class="mini-terminal"><div class="terminal-chrome"><i></i><i></i><i></i><span>learner@rooted: ~</span></div><div class="mini-code"><span class="prompt">$</span> whoami<br><span class="out">a curious human</span><br><span class="prompt">$</span> ls your-next-chapter/<br><span class="file">understand/ &nbsp; practice/ &nbsp; create/</span><br><span class="prompt">$</span> <span style="color:#d3f19b">▌</span></div><div class="mini-tag"><i></i> Your learning starts here.</div></div></div></section><div class="stats"><div class="stat"><span class="stat-icon" aria-hidden="true">▤</span><div><strong>8</strong><small>Connected modules</small></div></div><div class="stat"><span class="stat-icon" aria-hidden="true">◫</span><div><strong>56</strong><small>Lessons & missions</small></div></div><div class="stat"><span class="stat-icon" aria-hidden="true">⌘</span><div><strong>131</strong><small>Guided practice tasks</small></div></div><div class="stat"><span class="stat-icon" aria-hidden="true">◔</span><div><strong>${Math.round(n/56*100)}<span style="font-size:1rem">%</span></strong><small>Your course complete</small></div></div></div>${n?`<div class="callout"><span class="callout-icon">◷</span><div><h3>Pick up where your path continues</h3><p>${esc(mod.title)} · ${esc(next.title)}</p></div><a class="button secondary small" href="#/lesson/${next.id}/learn">Open lesson</a></div>`:''}<div class="section-heading"><div><h2>Your learning path</h2><p>Start with the foundations. Grow into the possibilities.</p></div><small>8 modules · beginner to applied skills</small></div><div class="module-grid">${course.modules.map(moduleCard).join('')}</div><div class="callout"><span class="callout-icon" aria-hidden="true">⌕</span><div><h3>A field guide, right when you need it.</h3><p>104 commands and 195 plain-language definitions from your Linux guide.</p></div><a class="button secondary small" href="#/reference">Explore the library</a></div><div class="callout"><span class="callout-icon">⌘</span><div><h3>Ready for a real Linux workspace?</h3><p>Get all 56 exercise worksheets, synthetic sample data and a runnable Python final-project example.</p></div><a class="button secondary small" href="/api/practice-pack" download="rooted-linux-practice.zip">Download VM practice pack</a></div><p class="study-plan">Suggested pace: 3–4 lessons a week, plus hands-on time in a disposable Linux VM. Suggested study blocks total about 26 hours, including the independent VM exercises. Actual time varies; the final project can take longer. All modules are open from day one.</p>`;
}
function lessonRow(l,i){const done=progress[l.id]?.completed;return `<a class="lesson-row" href="#/lesson/${l.id}/learn"><span class="lesson-check ${done?'done':''}">${done?'✓':l.capstone?'✳':String(i+1).padStart(2,'0')}</span><div><h3>${esc(l.title)} ${l.capstone?'<span class="badge green">Field mission</span>':''}</h3><p>${esc(l.summary)}</p></div><span class="time">${l.minutes} min</span></a>`;}
function curriculum(selected,query=''){
 const modules=course.modules.filter(m=>!selected||m.id===selected),q=query.toLowerCase();
 main.innerHTML=`<div class="page-heading"><div><div class="eyebrow">Understand · practice · apply</div><h1>${selected?esc(modules[0]?.title||'Learning path'):'Your learning path'}</h1><p>${selected?esc(modules[0]?.description||''):'A complete course, built one useful skill at a time.'}</p></div><span class="badge">56 lessons · 8 field missions</span></div><input class="filter-input" id="lesson-filter" type="search" placeholder="Filter lessons by topic or skill…" aria-label="Filter lessons" value="${esc(query)}"><div class="module-list" id="lesson-results">${curriculumResults(modules,q)}</div>`;
 $('#lesson-filter').oninput=e=>{$('#lesson-results').innerHTML=curriculumResults(modules,e.target.value.toLowerCase());};
}
function curriculumResults(modules,q){
 return modules.map(m=>{
 const all=moduleLessons(m.id),lessons=all.filter(l=>[l.title,l.summary,...l.sections.map(s=>s.text)].join(' ').toLowerCase().includes(q));
 if(!lessons.length)return '';
 return `<section class="module-panel"><div class="module-panel-head"><span class="module-icon" style="--accent:${m.color}" aria-hidden="true">${m.icon}</span><div><div class="eyebrow" style="margin-bottom:4px">MODULE ${String(m.number).padStart(2,'0')}</div><h2>${esc(m.title)}</h2><p>${esc(m.description)}</p></div><span class="badge">${doneCount(m.id)} / ${all.length} complete</span></div>${lessons.map(l=>lessonRow(l,all.indexOf(l))).join('')}</section>`;
 }).join('')||'<div class="empty"><h2>No lessons found</h2><p>Try a broader topic such as files, IP, permissions or Python.</p></div>';
}
function checkpoints(l,s){return `<div class="panel"><h3>Your lesson checkpoints</h3>${[[s.read,'Read & understand'],[s.lab.done.length===l.tasks.length,`Practice · ${s.lab.done.length}/${l.tasks.length} tasks`],[s.quiz_pass,'Pass the knowledge check']].map(([done,label])=>`<div class="checkpoint"><span class="check-dot ${done?'yes':''}">${done?'✓':''}</span>${esc(label)}</div>`).join('')}<div class="button-row"><button class="button small" data-complete ${s.completed||!s.read||!s.quiz_pass||s.lab.done.length<l.tasks.length?'disabled':''}>${s.completed?'Lesson completed':'Complete lesson'}</button></div></div>`;}
function notesPanel(s){return `<div class="panel"><h3>Make it your own</h3><textarea id="lesson-notes" class="notes" aria-label="Lesson notes" placeholder="A useful command, an aha moment, a question for later…" maxlength="20000">${esc(s.notes)}</textarea><span id="note-status" class="note-status">Saved locally · ${s.notes.length}/20,000 characters</span><button class="button secondary small" data-save-note>Save note</button></div>`;}
function drawLesson(){
 const l=activeLesson,s=activeState,m=course.modules.find(x=>x.id===l.module),index=course.lessons.indexOf(l),next=course.lessons[index+1];
 const tabs=[['learn','Understand'],['practice','Practice lab'],['quiz','Knowledge check']];
 main.innerHTML=`<a class="back-link" href="#/curriculum/${m.id}">All ${esc(m.title.toLowerCase())} lessons</a><div class="lesson-header"><div class="eyebrow">MODULE ${String(m.number).padStart(2,'0')} · ${l.capstone?'FIELD MISSION':`LESSON ${moduleLessons(m.id).indexOf(l)+1} OF 7`}</div><h1>${esc(l.title)}</h1><p>${esc(l.summary)}</p><div class="lesson-meta"><span class="badge">◷ About ${l.minutes} minutes</span><span class="badge green">${l.capstone?'Applied mission':'Concept + practice'}</span>${s.completed?'<span class="badge green">✓ Completed</span>':''}<a class="icon-button" href="#/assistant?lesson=${l.id}">Ask about this lesson</a><button class="icon-button" data-focus aria-pressed="${document.body.classList.contains('focus-reading')}">${document.body.classList.contains('focus-reading')?'Exit focus':'Focus mode'}</button><button class="icon-button bookmark" data-bookmark aria-pressed="${s.bookmark}">${s.bookmark?'⚑ Saved lesson':'⚐ Save for later'}</button></div></div>${s.completed?`<div class="completion-panel"><h2>One more skill, rooted.</h2><p>This lesson is complete. Revisit it whenever you like.${next?` <a class="text-link" href="#/lesson/${next.id}/learn">Continue to ${esc(next.title)}</a>`:' <a class="text-link" href="#/progress">View your course progress</a>'}</p></div>`:''}<nav class="tabs" aria-label="Lesson sections">${tabs.map(([key,label],i)=>`<a class="tab ${key===activeTab?'active':''}" href="#/lesson/${l.id}/${key}" ${key===activeTab?'aria-current="page"':''}><span class="step">0${i+1}</span>${label}</a>`).join('')}</nav>${activeTab==='learn'?`<div class="lesson-layout"><article class="reading">${l.sections.map(section=>`<section><h2>${esc(section.title)}</h2><p>${esc(section.text)}</p></section>`).join('')}${lessonMemoryAid(l)}<div class="code-head"><div class="eyebrow">A closer look · example commands</div><button class="icon-button" data-copy-example>Copy</button></div><pre><code>${esc(l.example)}</code></pre><div class="real-practice"><h3>Explore the idea</h3><p>Break down a command, resolve a path, decode permissions, inspect a subnet or compare hashes using real Python calculations.</p><div class="button-row"><a class="button secondary small" href="#/tools">Open concept playground</a></div></div><div class="real-practice"><h3>Take it into real Linux</h3><p>${esc(l.real_practice)}</p><p style="margin-top:10px">Use your own disposable VM and practice files. These independent exercises are self-assessed.</p></div><div class="button-row"><button class="button" data-read>${s.read?'Understood · open practice':'Mark understood & practice'}</button></div></article><aside class="lesson-aside">${checkpoints(l,s)}${notesPanel(s)}</aside></div>`:activeTab==='practice'?labHTML(l,s):quizHTML(l,s)}<div class="section-heading no-print" style="margin-top:30px"><a class="text-link" href="#/${index?'lesson/'+course.lessons[index-1].id+'/learn':'curriculum'}">${index?'Previous lesson':'Learning path'}</a>${next?`<a class="text-link" href="#/lesson/${next.id}/learn">Next lesson</a>`:''}</div>`;
 if(activeTab==='practice'){
 const output=$('#terminal-output');output.scrollTop=output.scrollHeight;
 $('#terminal-input').onkeydown=e=>{
 const history=s.lab.history;
 if(e.key==='ArrowUp'){e.preventDefault();terminalHistoryIndex=Math.max(0,(terminalHistoryIndex??history.length)-1);e.target.value=history[terminalHistoryIndex]||'';}
 if(e.key==='ArrowDown'){e.preventDefault();terminalHistoryIndex=Math.min(history.length,(terminalHistoryIndex??history.length)+1);e.target.value=history[terminalHistoryIndex]||'';}
 };
 }
 if($('#lesson-notes')) $('#lesson-notes').oninput=e=>{
 const text=e.target.value,id=l.id;$('#note-status').textContent='Saving…';
 clearTimeout(pendingNotes.get(id)?.timer);
 const save=()=>saveNote(id,text);
 pendingNotes.set(id,{save,timer:setTimeout(()=>save().catch(()=>{}),650)});
 };
}
function labHTML(l,s){return `<div class="lab-notice"><strong>A safe place to experiment.</strong> This Python simulator has its own virtual files. It never executes host commands or sends network traffic. Checkpoints recognize the shown commands after they run. Type <code>help</code> for supported features.</div><div class="lab-layout"><section class="lab-tasks"><div class="section-heading" style="margin-top:0"><h2>Your practice tasks</h2><span class="badge green">${s.lab.done.length} / ${l.tasks.length}</span></div><p>Predict the result, run the command, then inspect its output. “Use command” fills the prompt so you can edit or run it.</p>${l.tasks.map((t,i)=>`<div class="task ${s.lab.done.includes(i)?'done':''}"><div class="task-title"><span class="check-dot ${s.lab.done.includes(i)?'yes':''}">${s.lab.done.includes(i)?'✓':i+1}</span><span>${esc(t.instruction)}</span></div><span class="task-code">${esc(t.command)}</span><div class="button-row"><button class="icon-button" data-use-command="${i}">Use command</button></div></div>`).join('')}<div class="button-row"><button class="button secondary small" data-reset-lab>Reset workspace</button><a class="button small" href="#/lesson/${l.id}/quiz">Open knowledge check</a></div></section><section class="terminal-wrap" aria-label="Simulated Linux terminal"><div class="terminal-chrome"><i></i><i></i><i></i><span>learner@rooted · virtual lab</span></div><div class="terminal-output" id="terminal-output" role="log" aria-label="Terminal history"><div class="terminal-welcome">Rooted training shell · Python simulator<br>Type help to explore. Up/down recalls your commands.<br>Workspace: ${esc(s.lab.cwd)}</div>${s.lab.transcript.map(e=>`<div class="terminal-entry"><div class="terminal-command"><span class="terminal-prompt">$ </span>${esc(e.command)}</div><div class="terminal-result ${e.status>1?'error':''}">${esc(e.output)}</div></div>`).join('')}</div><form id="terminal-form" class="terminal-form"><span aria-hidden="true">$</span><input id="terminal-input" autocomplete="off" spellcheck="false" aria-label="Terminal command" placeholder="Type a command…" maxlength="4096"><button ${terminalBusy?'disabled':''}>${terminalBusy?'…':'Run'}</button></form><div class="terminal-foot">${esc(s.lab.cwd)} · virtual filesystem</div></section></div>`;}
function quizHTML(l,s){
 const result=quizReviews[l.id];
 return `<div class="lesson-layout"><section class="quiz-container"><h2>Check what’s taking root.</h2><p class="study-plan">Answer both questions correctly to pass. You can retry as often as you need; every submission includes an explanation.</p><form id="quiz-form">${l.questions.map((q,i)=>`<fieldset class="quiz-question"><legend>${i+1}. ${esc(q.prompt)}</legend>${q.options.map((option,j)=>`<label class="${result?(result.review[i].answer===j?'right':s.last_answers?.[i]===j?'wrong':''):''}"><input type="radio" name="q${i}" value="${j}" required ${s.last_answers?.[i]===j?'checked':''}>${esc(option)}</label>`).join('')}${result?`<p class="quiz-feedback ${result.review[i].correct?'':'fail'}">${result.review[i].correct?'✓ Correct.':'Revisit this idea.'} ${esc(result.review[i].explanation)}</p>`:''}</fieldset>`).join('')}<div class="button-row"><button class="button">${s.attempts?'Check answers again':'Check my answers'}</button><span style="font-size:.8rem;color:var(--muted)">${s.attempts} attempt${s.attempts===1?'':'s'} · Best ${s.best_score}/${l.questions.length}</span></div></form>${result?`<div class="quiz-result"><h3>${result.passed?'Knowledge check passed.':'Keep going — learning is a process.'}</h3><p>${result.score} of ${result.total} correct. ${result.passed?'Finish your remaining checkpoints, then mark the lesson complete.':'Read the explanations and try again when you’re ready.'}</p></div>`:s.quiz_pass?'<div class="quiz-result"><h3>✓ Knowledge check previously passed</h3><p>Your result is saved. You can repeat this check to refresh your understanding.</p></div>':''}</section><aside class="lesson-aside">${checkpoints(l,s)}${notesPanel(s)}</aside></div>`;
}
let terminalHistoryIndex;
async function action(body){
 const lid=activeLesson.id;await flushNotes();const response=await api('lesson/'+lid,body);
 progress=await api('progress');sidebar();
 if(activeLesson?.id===lid){activeState=response.state;}
 return response;
}
async function runCommand(command){
 if(terminalBusy||!command.trim())return;
 terminalBusy=true;const lid=activeLesson.id;
 try{const response=await action({action:'terminal',command});terminalHistoryIndex=undefined;if(activeLesson?.id===lid&&activeTab==='practice'){drawLesson();$('#terminal-input').focus();}if(response.result.status>1)toast('Read the terminal message, adjust your command and try again.');}
 catch(e){toast(e.message);}finally{terminalBusy=false;const btn=$('#terminal-form button');if(btn){btn.disabled=false;btn.textContent='Run';}}
}
async function flushNotes(){
 for(const entry of [...pendingNotes.values()]){clearTimeout(entry.timer);await entry.save();}
 await Promise.all([...noteWrites.values()]);
}
async function saveNote(id,text){
 clearTimeout(pendingNotes.get(id)?.timer);pendingNotes.delete(id);
 const previous=noteWrites.get(id)||Promise.resolve();
 const work=previous.catch(()=>{}).then(()=>api('lesson/'+id,{action:'note',notes:text}));
 noteWrites.set(id,work);
 try{
  await work;
  if(activeLesson?.id===id){activeState.notes=text;if($('#note-status'))$('#note-status').textContent=`Saved locally · ${text.length}/20,000 characters`;}
  if(progress[id])progress[id].notes=text;
 }catch(error){
  if($('#note-status'))$('#note-status').textContent='Not saved — use Save note to retry.';
  toast(error.message);throw error;
 }finally{if(noteWrites.get(id)===work)noteWrites.delete(id);}
}

function library(tab='commands',query=''){
 const available=['commands','glossary','tips'];if(!available.includes(tab))tab='commands';
 main.innerHTML=`<div class="page-heading"><div><div class="eyebrow">Your pocket field guide</div><h1>A little help at the prompt.</h1><p>Search commands, plain-language definitions and practical terminal tips.</p></div><a class="button secondary small" href="/original-guide.html" target="_blank" rel="noopener">Original guide</a></div><div class="reference-tabs" aria-label="Reference sections">${available.map(t=>`<a class="button ${t===tab?'':'secondary'} small" href="#/reference/${t}">${{commands:'104 commands',glossary:'195 definitions',tips:'16 terminal tips'}[t]}</a>`).join('')}</div><input class="filter-input" id="reference-filter" type="search" aria-label="Search reference" placeholder="${tab==='commands'?'Try grep, sha256sum or package…':'Search a term or meaning…'}" value="${esc(query)}"><div id="reference-results"></div>`;
 const draw=q=>{
 const source=reference[tab];
 const rows=source.filter(row=>JSON.stringify(row).toLowerCase().includes(q.toLowerCase()));
 $('#reference-results').innerHTML=`<div class="reference-count">${rows.length} ${tab==='glossary'?'definitions':tab} · Reference examples may need real tools; the practice simulator supports a subset.</div><div class="reference-grid">${rows.map(row=>tab==='commands'?`<article class="reference-card"><h3>${esc(row[0])}</h3><div class="meaning">${esc(row[1])}</div><pre>${esc(row[2])}</pre><p>${esc(row[3])}</p><div class="button-row"><button class="icon-button" data-copy="${esc(row[2])}">Copy example</button></div></article>`:tab==='glossary'?`<article class="reference-card"><h3>${esc(row[0])}</h3><div class="meaning">${esc(row[1])}</div><p>${esc(row[2])}</p></article>`:`<article class="reference-card"><h3>${esc(row[0])}</h3><p>${esc(row[1])}</p></article>`).join('')}</div>${!rows.length?'<div class="empty">No matching reference entries. Try a shorter search.</div>':''}`;
 };draw(query);$('#reference-filter').oninput=e=>draw(e.target.value);
}
function saved(kind){
 const lessons=course.lessons.filter(l=>kind==='notes'?progress[l.id]?.notes?.trim():progress[l.id]?.bookmark);
 main.innerHTML=`<div class="page-heading"><div><div class="eyebrow">Your own collection</div><h1>${kind==='notes'?'My notebook':'Saved for another look.'}</h1><p>${kind==='notes'?'Your thoughts and discoveries, connected to each lesson.':'The lessons you want to keep close.'}</p></div><button class="button secondary small" data-export>Export my progress</button></div>${lessons.length?lessons.map(l=>kind==='notes'?`<article class="saved-note"><div class="eyebrow">${esc(course.modules.find(m=>m.id===l.module).title)}</div><h3><a class="text-link" href="#/lesson/${l.id}/learn">${esc(l.title)}</a></h3><p>${esc(progress[l.id].notes)}</p></article>`:lessonRow(l,moduleLessons(l.module).indexOf(l))).join(''):`<div class="empty"><h2>${kind==='notes'?'A fresh page for your ideas.':'Make room for a second look.'}</h2><p>${kind==='notes'?'Add notes inside any lesson. They save automatically on this device.':'Use “Save for later” inside a lesson to find it here.'}</p><a class="button" href="#/curriculum">Explore the learning path</a></div>`}`;
}
function progressView(){
 const n=completed(),taskCount=Object.values(progress).reduce((sum,s)=>sum+(s.tasks_done?.length||0),0),passed=Object.values(progress).filter(s=>s.quiz_pass).length;
 main.innerHTML=`<div class="page-heading"><div><div class="eyebrow">Small steps become real skills</div><h1>Look how far you’re growing.</h1><p>Progress is saved in a local SQLite database, including notes and lab workspaces.</p></div><button class="button secondary small" data-export>Export my progress</button></div><div class="stats"><div class="stat"><div><strong>${n}/56</strong><small>Lessons completed</small></div></div><div class="stat"><div><strong>${taskCount}/131</strong><small>Practice tasks done</small></div></div><div class="stat"><div><strong>${passed}/56</strong><small>Knowledge checks passed</small></div></div><div class="stat"><div><strong>${course.modules.filter(m=>doneCount(m.id)===7).length}/8</strong><small>Modules completed</small></div></div></div>${course.modules.map(m=>`<a class="progress-row" href="#/curriculum/${m.id}"><span class="module-icon" style="--accent:${m.color}">${m.icon}</span><div class="info"><h3>${esc(m.title)}</h3>${progressBar(doneCount(m.id),7)}</div><span>${doneCount(m.id)} / 7</span></a>`).join('')}${n===56?`<section class="certificate" id="certificate"><div class="brand"><span class="mark">✳</span>rooted.</div><div class="eyebrow">Certificate of guided course completion</div><h2>Linux, from the roots up.</h2><p>You completed all 56 lessons, 131 guided practice tasks and 56 knowledge checks across the eight-module Rooted course.</p><p>Linux · Commands · Files · Administration<br>Networking · Security · Forensics · Automation</p><div class="eyebrow">A learning milestone · Not a professional accreditation</div></section><button class="button no-print" data-print>Print completion certificate</button>`:`<div class="callout"><span class="callout-icon">✳</span><div><h3>Your completion milestone is taking shape.</h3><p>Complete all lesson checkpoints to unlock a printable course certificate.</p></div></div>`}<div class="real-practice"><h3>Keep a copy of your work</h3><p>Export creates a JSON snapshot of your progress, notes and virtual workspaces. For restoration, stop the app and back up its data directory including the SQLite database. This version exports JSON for review; it does not import JSON backups.</p></div>`;
}

const conceptTools={
 command:{name:'Command anatomy',summary:'See where quoted words, options and operators begin and end.',fields:[['command','Command line','ls -lah "/home/learner/my notes"']]},
 paths:{name:'Path explorer',summary:'Change your starting point and see where a relative path leads.',fields:[['cwd','Current directory','/home/learner/case'],['path','Path to resolve','../notes.txt']]},
 permissions:{name:'Permission decoder',summary:'Translate octal mode digits into read, write and execute bits.',fields:[['mode','Three-digit mode','640']]},
 subnet:{name:'Subnet explorer',summary:'Make sense of prefix lengths, network boundaries and address ranges.',fields:[['network','IPv4 or IPv6 network','192.0.2.10/24']]},
 hash:{name:'Hash playground',summary:'Change one character and compare real SHA-256 fingerprints.',fields:[['original','Original text','hello Linux'],['changed','Edited text','hello linux']]}
};
function toolsView(selected='command'){
 const key=conceptTools[selected]?selected:'command',tool=conceptTools[key];
 main.innerHTML=`<div class="page-heading"><div><div class="eyebrow">Predict. Change. Discover.</div><h1>Make an idea click.</h1><p>Five hands-on concept tools. Every result is calculated in Python.</p></div><span class="badge green">No commands executed</span></div><nav class="reference-tabs" aria-label="Concept tools">${Object.entries(conceptTools).map(([id,t])=>`<a class="button ${id===key?'':'secondary'} small" href="#/tools/${id}" ${id===key?'aria-current="page"':''}>${esc(t.name)}</a>`).join('')}</nav><div class="lesson-layout"><section class="panel"><h2>${esc(tool.name)}</h2><p class="study-plan">${esc(tool.summary)}</p><form id="concept-form"><input type="hidden" name="tool" value="${key}">${tool.fields.map(([name,label,value])=>`<label class="concept-label" for="concept-${name}">${esc(label)}</label>${key==='hash'?`<textarea class="notes" id="concept-${name}" name="${name}" maxlength="4096">${esc(value)}</textarea>`:`<input class="filter-input" id="concept-${name}" name="${name}" value="${esc(value)}" maxlength="4096" required>`}`).join('')}<button class="button">Explore this input</button></form></section><aside class="panel"><h3>A useful learning loop</h3><p class="study-plan">Predict the result before you calculate. Then change one part of the input and explain why the result changes.</p><p class="study-plan">Try mode 600, an IPv4 /31, a path with two parent steps, or a trailing newline in the hash text.</p></aside></div><section id="concept-result" class="panel" style="margin-top:24px" aria-live="polite"></section>`;
 runConcept($('#concept-form'));
}
async function runConcept(form){
 const output=$('#concept-result');
 try{const data=Object.fromEntries(new FormData(form)),result=await api('tools',data);if(!output.isConnected)return;output.innerHTML=`<h2>${esc(result.title)}</h2><div class="concept-table"><table><thead><tr><th scope="col">What to inspect</th><th scope="col">Python result</th></tr></thead><tbody>${result.rows.map(([key,value])=>`<tr><th scope="row">${esc(key)}</th><td>${esc(value)}</td></tr>`).join('')}</tbody></table></div><p class="study-plan">${esc(result.explanation)}</p>`;}
 catch(error){if(output.isConnected)output.innerHTML=`<h2>Adjust the input and try again.</h2><p>${esc(error.message)}</p>`;}
}

async function copy(text){try{await navigator.clipboard.writeText(text);toast('Copied to clipboard');}catch{toast('Clipboard unavailable in this browser. Select and copy the example text.');}}
async function exportProgress(){const data=await api('export');const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='rooted-progress.json';a.click();URL.revokeObjectURL(url);toast('Your progress export is ready');}
async function route(){
 await flushNotes();
 const version=++routeVersion;const [_,section='dashboard',selected,tab]=location.hash.split('?')[0].split('/');
 document.body.classList.remove('menu-open');if(section!=='lesson')document.body.classList.remove('focus-reading');activeLesson=null;activeState=null;progress=await api('progress');if(version!==routeVersion)return;
 sidebar();$('#breadcrumb').textContent={dashboard:'Your learning space',curriculum:'Your learning path',lesson:'Your learning path / Lesson',reference:'Your field guide',bookmarks:'Saved lessons',notes:'My notebook',progress:'Your progress',tools:'Concept playground',review:'Your recall practice',labs:'Lab Studio',assistant:'Rooted assistant',studios:'Interactive studios'}[section]||'Your learning space';
 document.title=`${{dashboard:'Overview',curriculum:'Learning path',lesson:'Lesson',reference:'Command library',bookmarks:'Saved lessons',notes:'Notebook',progress:'Progress',tools:'Concept playground',review:'Spaced review',labs:'Lab Studio',assistant:'Course assistant',studios:'Interactive studios'}[section]||'Overview'} · Rooted`;
 if(section==='lesson'){
 const lesson=course.lessons.find(l=>l.id===selected);if(!lesson){main.innerHTML='<div class="empty"><h1>Lesson not found</h1><a class="button" href="#/curriculum">Open the learning path</a></div>';return;}
 const state=await api('lesson/'+selected);if(version!==routeVersion)return;activeLesson=lesson;activeState=state;activeTab=['learn','practice','quiz'].includes(tab)?tab:'learn';drawLesson();
 }else if(section==='curriculum')curriculum(selected&&course.modules.some(m=>m.id===selected)?selected:null,new URLSearchParams(location.hash.split('?')[1]||'').get('q')||'');
 else if(section==='reference'){if(!reference)reference=await api('reference');if(version!==routeVersion)return;library(selected,new URLSearchParams(location.hash.split('?')[1]||'').get('q')||'');}
 else if(section==='bookmarks'||section==='notes')saved(section);
 else if(section==='assistant')await assistantView(version);else if(section==='studios')await studiosView(selected);else if(section==='progress')progressView();else if(section==='tools')toolsView(selected);else if(['dashboard','review','labs'].includes(section))await studyRoute(section,selected,version);else dashboard();
 updateCoachLaunch();
 window.scrollTo(0,0);
}
main.addEventListener('click',async e=>{
 const b=e.target.closest('button');if(!b)return;
 try{
 if(b.hasAttribute('data-reveal')){reviewRevealed=true;drawReview();}
 if(b.hasAttribute('data-rate'))await rateReview(b.dataset.rate);
 if(b.hasAttribute('data-review-more')){reviewSession={count:0,goal:studyData.settings.daily_goal};reviewRevealed=false;drawReview();}
 if(b.hasAttribute('data-mission-check'))await missionAction(b.dataset.missionCheck,{action:'check'});
 if(b.hasAttribute('data-mission-hint'))await missionAction(b.dataset.missionHint,{action:'hint'});
 if(b.hasAttribute('data-mission-reset'))$('#mission-reset-dialog').showModal();
 if(b.hasAttribute('data-cancel-mission-reset'))$('#mission-reset-dialog').close();
 if(b.hasAttribute('data-confirm-mission-reset'))await missionAction(b.dataset.confirmMissionReset,{action:'reset'});
 if(b.hasAttribute('data-focus')){document.body.classList.toggle('focus-reading');b.textContent=document.body.classList.contains('focus-reading')?'Exit focus':'Focus mode';b.setAttribute('aria-pressed',String(document.body.classList.contains('focus-reading')));}
 if(b.hasAttribute('data-bookmark')){await action({action:'bookmark'});drawLesson();toast(activeState.bookmark?'Lesson saved for later':'Lesson removed from saved');}
 if(b.hasAttribute('data-read')){await action({action:'read'});location.hash=`/lesson/${activeLesson.id}/practice`;}
 if(b.hasAttribute('data-complete')){await action({action:'complete'});drawLesson();toast('Lesson completed. One more skill, rooted.');}
 if(b.hasAttribute('data-use-command')){const field=$('#terminal-input');field.value=activeLesson.tasks[+b.dataset.useCommand].command;field.focus();}
 if(b.hasAttribute('data-copy-example'))await copy(activeLesson.example);
 if(b.hasAttribute('data-copy'))await copy(b.dataset.copy);
 if(b.hasAttribute('data-save-note')){const id=activeLesson.id,text=$('#lesson-notes').value;clearTimeout(pendingNotes.get(id)?.timer);await saveNote(id,text);}
 if(b.hasAttribute('data-reset-lab'))$('#confirm-dialog').showModal();
 if(b.hasAttribute('data-export'))await exportProgress();
 if(b.hasAttribute('data-print'))window.print();
 }catch(error){toast(error.message);}
});
main.addEventListener('submit',async e=>{
 e.preventDefault();
 if(e.target.id==='mission-form'){await missionAction(e.target.dataset.mission,{action:'command',command:$('#mission-input').value});return;}
 if(e.target.id==='goal-form')return;
 if(e.target.id==='concept-form'){await runConcept(e.target);return;}
 if(e.target.id==='terminal-form'){await runCommand($('#terminal-input').value);return;}
 if(e.target.id==='quiz-form'){
 const form=e.target;const answers=activeLesson.questions.map((_,i)=>Number(new FormData(form).get('q'+i)));const b=$('button',form);b.disabled=true;
 try{const r=await action({action:'quiz',answers});quizReviews[activeLesson.id]=r.result;drawLesson();$('.quiz-result')?.scrollIntoView({behavior:'smooth',block:'nearest'});}catch(error){toast(error.message);b.disabled=false;}
 }
});
$('#menu').onclick=()=>document.body.classList.toggle('menu-open');
$('#cancel-reset').onclick=()=>$('#confirm-dialog').close();
$('#confirm-reset').onclick=async()=>{try{await action({action:'reset_lab'});delete quizReviews[activeLesson.id];$('#confirm-dialog').close();drawLesson();toast('Fresh workspace ready');}catch(error){toast(error.message);}};
$('#global-search').onsubmit=e=>{e.preventDefault();const q=$('#search').value.trim();location.hash='/curriculum?q='+encodeURIComponent(q);};
window.addEventListener('keydown',e=>{if(e.key==='/'&&!['INPUT','TEXTAREA'].includes(document.activeElement.tagName)){e.preventDefault();$('#search').focus();}if(e.key==='Escape'){document.body.classList.remove('menu-open');document.body.classList.remove('focus-reading');const focus=$('[data-focus]');if(focus){focus.textContent='Focus mode';focus.setAttribute('aria-pressed','false');}}});
window.addEventListener('hashchange',()=>route().catch(e=>toast(e.message)));
window.addEventListener('beforeunload',e=>{if(pendingNotes.size||noteWrites.size){e.preventDefault();e.returnValue='';}});
(async()=>{try{course=await api('course');await initWorkspace();await route();}catch(error){main.innerHTML=`<div class="empty"><h1>Let’s reconnect.</h1><p>${esc(error.message)}</p><p>Check that the Python app is running, then reload this page.</p></div>`;}})();
