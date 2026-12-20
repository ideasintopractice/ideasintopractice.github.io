/* Risk Intelligence review prototype. Intentional isolation from live course storage and analytics milestones. */
(() => {
  'use strict';
  const key = 'iip-risk-intelligence-prototype-v1';
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const int = ['intro-1','intro-2','intro-3','intro-4'];
  const module = ['lesson-1','lesson-2','lesson-3','lesson-4','assignment'];
  const required = [...int,...module];
  let state = {completed:[],answers:{},fields:{},checks:[],started:false};
  let storageAvailable = true;
  try {
    const saved = JSON.parse(localStorage.getItem(key));
    if (saved && typeof saved === 'object') {
      state.completed = [...new Set((Array.isArray(saved.completed)?saved.completed:[]).filter(x=>required.includes(x)))];
      state.answers = saved.answers && typeof saved.answers === 'object' ? saved.answers : {};
      state.fields = saved.fields && typeof saved.fields === 'object' ? saved.fields : {};
      state.checks = [...new Set((Array.isArray(saved.checks)?saved.checks:[]).filter(x=>Number.isInteger(x)&&x>=0&&x<5))];
      state.started = saved.started === true || state.completed.length > 0;
    }
  } catch { storageAvailable = false; }
  let active = 'overview', focusNext = false;
  const names = {
    'intro-1':'Welcome & outcomes','intro-2':'How this course works','intro-3':'Meet Project Cedar','intro-4':'Set up your workspace',
    'lesson-1':'Why RAID Logs Miss Risks','lesson-2':'Write Evidence-Led RAID Entries','lesson-3':'CRAFT Risk Discovery Lab','lesson-4':'Build the Initial Risk Picture',
    resources:'Resource library',assignment:'Final assessment'
  };
  const questions = {
    'lesson-1':{q:'Which item is a current issue rather than a future risk?',options:['The verified package may arrive after Day 10.','Four duplicate identifiers are already present in a reviewed sample.','The review may require more than three days.'],correct:1,why:'I-01 has already occurred. D-01 is a dependency; an uncertain delay or review overrun is a risk. Classify based on the current evidence.'},
    'lesson-2':{q:'Which statement is best supported by the Day 9 data?',options:['The Day 20 launch will definitely fail.','All 120 catalogue records contain duplicates.','If remaining import rework delays review, acceptance may be threatened; the extent of duplicate records remains unknown.'],correct:2,why:'The sample demonstrates a real issue but does not establish the overall error rate or a missed milestone. The future effect is conditional.'},
    'lesson-3':{q:'Which Test instruction is strongest for a risk-discovery prompt?',options:['Classify each claim as fact, inference, assumption or unknown; cite source IDs and name missing evidence.','Make the risk summary confident and definitive.','Assign high probability to every uncertain risk.'],correct:0,why:'The Test element makes the output verifiable. The AI must not invent evidence or turn uncertainty into certainty.'},
    'lesson-4':{q:'Which link should be challenged rather than asserted as a proven dependency?',options:['D-01 → late import → pressure on review time.','I-01 → possible rework → reduced review capacity.','D-02 announcement text → catalogue metadata duplicates.'],correct:2,why:'No supplied evidence links announcement approval to catalogue quality. Keep an unrelated dependency separate unless new evidence supports a relationship.'}
  };
  const header = (label,title,desc) => '<div class="eyebrow">'+esc(label)+'</div><h1>'+esc(title)+'</h1><p class="lead">'+esc(desc)+'</p>';
  const note = s => '<div class="note">'+s+'</div>';
  const warn = s => '<div class="risk-warning">'+s+'</div>';
  const table = (heads,rows,caption) => '<div class="risk-table"><table><caption class="small">'+esc(caption)+'</caption><thead><tr>'+heads.map(h=>'<th scope="col">'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
  const quiz = id => {
    const q = questions[id];
    return '<section class="risk-block risk-quiz" aria-label="Knowledge check"><div class="eyebrow">Knowledge check</div><fieldset><legend>'+esc(q.q)+'</legend>'+q.options.map((x,i)=>'<label class="risk-option"><input type="radio" name="answer" value="'+i+'" '+(state.answers[id]===i?'checked':'')+'><span>'+esc(x)+'</span></label>').join('')+'</fieldset><button type="button" class="btn" id="checkAnswer">Check answer</button><p id="feedback" class="risk-feedback" aria-live="polite" hidden></p></section>';
  };
  const field = (id,label,placeholder) => '<label class="field" for="'+id+'">'+esc(label)+'</label><textarea id="'+id+'" data-field="'+id+'" placeholder="'+esc(placeholder)+'" maxlength="4000">'+esc(typeof state.fields[id]==='string'?state.fields[id]:'')+'</textarea>';
  const links = '<ul><li><a href="cedar-raid.csv" download>Project Cedar — Day 9 RAID snapshot (CSV)</a></li><li><a href="raid-template.csv" download>Evidence-led RAID register template (CSV)</a></li><li><a href="risk-chain-template.csv" download>Connected-risk map template (CSV)</a></li></ul>';
  const caseTable = () => table(['ID','What we know','Status'],[
    ['D-01','The verified package is needed on Day 10 before import.','Target exists; commitment unconfirmed.'],
    ['I-01','4 of 20 sampled catalogue records have duplicate identifiers.','Open issue; wider extent unknown.'],
    ['A-01','Two reviewers are assumed able to complete 120 checks in three working days.','Needs validation by Day 14.'],
    ['R-01','Late import or rework could reduce the time available for review.','Future exposure; no confirmed milestone slip.'],
    ['D-02','Launch-announcement wording is due Day 19.','Confirmed target; no evidenced link to catalogue review.']
  ],'Project Cedar — evidence available at the Day 9 review');
  const prompts = [
    ['craftContext','Context','I am reviewing fictional Project Cedar on Day 9. Acceptance review is on Day 18 and launch is targeted for Day 20. Use the RAID evidence below; do not treat targets as commitments.'],
    ['craftRole','Role','Act as an independent delivery manager challenging the project risk picture.'],
    ['craftAsk','Ask','Identify candidate risks, assumptions, issues and dependencies; identify possible connected exposure and any missing evidence. Propose the next validation action.'],
    ['craftFormat','Format','Return a table: source ID | RAID type | finding | fact/inference/assumption/unknown | possible impact | owner to consult | next validation action.'],
    ['craftTest','Test','Do not invent facts, certainty, owners or numerical probabilities. Reference supplied IDs; flag weak evidence and unsupported links; keep D-02 separate unless evidence connects it.']
  ];
  const pages = {
    'intro-1':()=>header('Getting Started · 1 of 4','Welcome to Risk Intelligence','Learn to protect delivery commitments by turning project evidence into timely decisions.')+
      '<p>A RAID log contains risks, assumptions, issues and dependencies. It helps organize project information, but that alone does not reveal how one event changes the exposure of another.</p><h2>By the end of the course</h2><ul><li>Build an evidence-led RAID picture.</li><li>Identify connected risks and concentration points.</li><li>Challenge assumptions and compare risk priorities.</li><li>Define responses, owners and observable triggers.</li><li>Review changed exposure and prepare a decision-ready dashboard.</li></ul>'+
      note('<strong>Your first deliverable:</strong> A validated initial RAID register and a documented risk hypothesis. The complete course will build towards a reusable Risk Intelligence Pack.'),
    'intro-2':()=>header('Getting Started · 2 of 4','Read → Practice → Validate → Apply','Short lessons combine worked examples, questions, prompt labs and practical artifacts.')+
      '<div class="grid two"><div class="card"><h3>Read</h3><p>Understand the concept in a manageable lesson.</p></div><div class="card"><h3>Practice</h3><p>Classify evidence and test your reasoning with feedback.</p></div><div class="card"><h3>Validate</h3><p>Challenge AI suggestions against source records.</p></div><div class="card"><h3>Apply</h3><p>Create deliverables you can adapt to real work.</p></div></div>'+
      note('<strong>AI proposes. Evidence supports. Humans decide.</strong> An approved AI assistant is optional. Exercises use fictional data only.'),
    'intro-3':()=>header('Getting Started · 3 of 4','Meet Project Cedar','An entirely fictional project to launch a digital learning-materials catalogue for employees.')+
      '<p>Cedar must import a verified package of learning materials, resolve catalogue defects and complete quality review before launch. The current review takes place on Day 9.</p>'+
      table(['Milestone','Target'],[['Verified package ready','Day 10'],['Import complete','Day 12'],['Review feasibility validated','Day 14'],['Acceptance review','Day 18'],['Launch announcement approved','Day 19'],['Launch','Day 20']],'Fictional milestone baseline, not confirmed commitments')+
      caseTable()+'<p>Download the <a href="cedar-raid.csv" download>Day 9 RAID snapshot</a>. The case is deliberately incomplete: not every target is confirmed and the sample does not prove the full scope of the issue.</p>',
    'intro-4':()=>header('Getting Started · 4 of 4','Set up your practice workspace','Keep your decisions and work products separate from AI-generated drafts.')+
      '<ol><li>Create a folder for your risk intelligence artifacts.</li><li>Download the Cedar dataset and template files.</li><li>Use a spreadsheet or text editor to record what is known, inferred, assumed or unknown.</li><li>Optionally run your prompt using an organization-approved AI assistant.</li><li>Verify material claims against supplied records and record unresolved questions.</li></ol>'+links+
      warn('<strong>Data protection:</strong> Do not paste customer information, personal information, credentials or confidential organizational records into these exercises or external AI tools. This prototype stores your exercise inputs locally in this browser.'),
    'lesson-1':()=>header('Module 1 · Lesson 1.1','Why RAID Logs Miss Risks','Learn to distinguish recording individual items from understanding the project risk system.')+
      '<p>At a weekly review, Cedar has a dependency, an open issue, an assumption and a risk. Each has a plausible owner. The plan still targets Day 20. Does that mean the risk picture is understood?</p><h2>RAID is a vocabulary, not an intelligence system</h2>'+
      table(['Type','Meaning','Cedar example'],[['Risk','An uncertain event or condition that could affect an objective.','Import rework could consume review time (R-01).'],['Assumption','An unverified proposition used for planning.','Three working days is sufficient for catalogue review (A-01).'],['Issue','A problem that has already occurred.','Duplicate identifiers in the sample (I-01).'],['Dependency','An input or commitment another activity needs.','Verified package before import (D-01).']],'Distinguish the four categories before proposing action')+
      '<h2>Look beyond the individual entries</h2><p>Even if each owner is tracking their own entry, a late package and rework could both consume the shared review window. This is a potential relationship, not a prediction of failure.</p>'+note('<strong>Better question:</strong> What could materially threaten our next commitment, and what evidence tells us that?')+quiz('lesson-1')+
      '<h2>Practice</h2><p>Open the Cedar snapshot. Identify the nearest decision deadline and write one question for each RAID category.</p>'+field('initialQuestions','Your initial assessment','What worries me most and what would I validate first?'),
    'lesson-2':()=>header('Module 1 · Lesson 1.2','Write Evidence-Led RAID Entries','Make risk statements specific, conditional and traceable to a source.')+
      '<p>“Catalogue risk — high” is insufficient for action. A risk statement should distinguish the cause, what might happen, and the possible impact on a project objective.</p><div class="risk-block"><h3>Worked example · R-01</h3><p><strong>Cause:</strong> Package readiness is unconfirmed and duplicate identifiers exist in a reviewed sample.</p><p><strong>Uncertain event:</strong> Import may start late or require additional rework.</p><p><strong>Potential impact:</strong> Time available for quality review before Day 18 may decrease.</p><p><strong>Evidence:</strong> D-01, I-01 and the Day 18 acceptance target.</p></div>'+
      '<h2>Qualify each claim</h2>'+table(['Claim','Classification'],[['4 of 20 sampled records are duplicates.','Fact within the sample (I-01).'],['The full catalogue has the same duplicate rate.','Inference not established by the sample.'],['Three days of review will be enough.','Assumption (A-01).'],['Whether the package can be validated by Day 10.','Unknown; confirm with content coordinator.']],'Evidence categories used throughout the course')+
      warn('Never invent exact likelihood percentages when project evidence cannot support them. Record uncertainty and the next useful validation date instead.')+quiz('lesson-2')+
      '<h2>Practice: strengthen a risk statement</h2><p>Choose one risk or candidate risk. Complete cause → possible event → impact, and add the source and next verification action.</p>'+field('riskStatement','Your evidence-led risk statement','Because ... there is a possibility that ... which could result in ... Evidence: ... Validate with ...'),
    'lesson-3':()=>header('Module 1 · Lesson 1.3','CRAFT Risk Discovery Lab','Ask AI for a structured challenge of the risk picture, not an invented risk forecast.')+
      '<p>Use the CRAFT structure from <em>The AI-Powered Project Manager</em>: Context, Role, Ask, Format and Test. First record your independent view. Then run the prompt on the supplied fictional data, or use the worked example below.</p>'+caseTable()+
      '<h2>Interactive CRAFT prompt builder</h2><p>Edit the five elements to suit the Cedar review. The generated prompt includes the supplied fictional evidence; nothing is automatically sent to an AI service.</p>'+
      prompts.map(([id,label,def])=>'<label class="field" for="'+id+'">'+label+'</label><textarea id="'+id+'" data-field="'+id+'" maxlength="4000" rows="3">'+esc(typeof state.fields[id]==='string'?state.fields[id]:def)+'</textarea>').join('')+
      '<div class="actions"><button class="btn" type="button" id="generatePrompt">Generate prompt</button><button class="btn outline" type="button" id="copyPrompt">Copy prompt</button></div><pre class="risk-prompt" id="promptOutput" tabindex="0" aria-label="Generated CRAFT prompt"></pre><p id="copyStatus" class="small" role="status"></p>'+
      '<h2>Validate an example AI response</h2><div class="risk-block"><p><strong>AI observation:</strong> D-01 and I-01 may increase pressure on the review window. If import or rework overlaps review, A-01 becomes more fragile.</p><p><strong>Validation:</strong> Ask whether the package is committed, whether the sample was representative, and what review throughput is realistic. No missed milestone is established.</p></div>'+quiz('lesson-3')+
      field('aiChallenge','Your challenge to the AI output','Which finding is supported? What is inferred? Which missing evidence would change your decision?'),
    'lesson-4':()=>header('Module 1 · Lesson 1.4','Build the Initial Risk Picture','Connect evidence into a testable risk hypothesis and decide what to verify first.')+
      '<p>Before scoring a risk, identify what is known and what might happen downstream. In Cedar, the common point is the time and capacity available for catalogue review.</p><div class="risk-chain" aria-label="Potential risk chain: unconfirmed package or catalogue rework may lead to late import, reduced review time, and pressure on acceptance"><div>D-01 package not yet confirmed / I-01 duplicate identifiers observed</div><span aria-hidden="true">↓</span><div>Possible import delay or rework</div><span aria-hidden="true">↓</span><div>A-01 review capacity assumption becomes more fragile</div><span aria-hidden="true">↓</span><div class="impact">Potential pressure on Day 18 acceptance review</div></div>'+
      '<h2>Validate the proposed links</h2><ul><li>Content coordinator: confirm the package delivery commitment and acceptance criteria.</li><li>Data reviewer: determine the scope of duplicate identifiers and rework needed.</li><li>Review lead: validate review throughput against the actual workload.</li></ul>'+
      note('<strong>Keep D-02 separate:</strong> The announcement approval has its own deadline, but no evidence currently establishes that it affects metadata quality or import activity.')+quiz('lesson-4')+
      '<h2>Practice: your first risk picture</h2><p>Download the risk-chain template and capture at least one evidence-linked chain. For every inferred relationship, identify how you would validate it.</p>'+field('riskPicture','Your risk hypothesis and validation actions','D-... → possible ... → impact ...; source ...; owner ...; validate by ...'),
    resources:()=>header('Module 1 · Resources','Resource library','Use these editable CSV files to build your risk intelligence artifacts.')+links+
      '<div class="risk-block"><h3>CRAFT prompt lab</h3><p>Return to Lesson 1.3 to generate and copy your own context-aware prompt.</p><a class="btn outline" href="#lesson-3">Open prompt builder →</a></div>',
    assignment:()=>header('Module 1 · Final assessment','Build your initial RAID intelligence pack','Apply the lessons to the Day 9 Project Cedar evidence.')+
      '<p>Use the templates to record all five baseline entries, propose one conditional management-level risk, and document at least one plausible connected-risk chain. Do not assign a fabricated probability, assume launch failure or merge D-02 into the catalogue chain without evidence.</p>'+links+
      '<h2>Your deliverables</h2><div class="risk-block"><ol><li>Evidence-led RAID register with each type correctly classified.</li><li>Conditional risk statement with evidence IDs.</li><li>One testable risk chain and missing information.</li><li>Three validation actions with owners and useful dates.</li></ol></div>'+
      '<h2>Self-assessment checklist</h2><p>Check each criterion after reviewing your own artifacts. This is self-reported and not externally graded.</p>'+[
        'I distinguished current issues from uncertain risks.',
        'I referenced the relevant evidence IDs and did not invent facts.',
        'My risk chain includes plausible relationships and unresolved questions.',
        'I kept D-02 separate because the evidence does not support a link.',
        'I defined validation actions, accountable owners to consult and useful dates.'
      ].map((x,i)=>'<label class="risk-option"><input type="checkbox" data-criterion="'+i+'" '+(state.checks.includes(i)?'checked':'')+'><span>'+esc(x)+'</span></label>').join('')+
      field('assignmentReflection','Reflection','What would you act on first? What evidence could change your assessment?')+
      '<p class="small" id="criteriaStatus" role="status"></p>'
  };
  const save = () => {
    try {
      localStorage.setItem(key, JSON.stringify(state)); storageAvailable=true;
    } catch { storageAvailable=false; }
  };
  const updateProgress = () => {
    const total=required.length, count=state.completed.length, percent=Math.round(count/total*100);
    $('overviewPercent').textContent=percent+'%';
    $('overviewCount').textContent=(count===total?'Prototype completed · ':'')+count+' of '+total+' activities completed';
    $('overviewBar').style.width=percent+'%';
    $('overviewBar').parentElement.setAttribute('aria-valuenow',percent);
    const next=required.find(x=>!state.completed.includes(x)) || 'intro-1';
    const label=count===total?'Review prototype':state.started?'Continue Learning':'Start Learning';
    for(const id of ['resume','resumeNav']) {
      const el=$(id);el.textContent=label+(id==='resume'?' →':'');el.href='#'+next;
    }
  };
  const review = () => {
    const status=$('criteriaStatus');
    if (status) status.textContent=state.checks.length+' of 5 criteria checked.';
    if (active==='assignment') $('complete').disabled=state.checks.length!==5;
  };
  const makePrompt = () => {
    const evidence='Evidence (fictional Day 9): D-01 verified package needed Day 10, target not confirmed. I-01: 4 of 20 sampled records have duplicate IDs, scope unknown. A-01: two reviewers assumed to complete 120 checks in three working days; validate by Day 14. R-01: late import or rework could consume review time. D-02: announcement wording due Day 19, confirmed target with no evidenced catalogue link. Acceptance review Day 18; launch target Day 20.';
    $('promptOutput').textContent=prompts.map(([id,label])=>label+'\n'+$(id).value.trim()).join('\n\n')+'\n\n'+evidence;
    $('copyStatus').textContent='Prompt generated from your current inputs.';
  };
  const render = (moveFocus=false) => {
    const hash=location.hash.slice(1);
    active=Object.hasOwn(pages,hash)?hash:'overview';
    $('overview').hidden=active!=='overview';
    $('learning').hidden=active==='overview';
    if(active==='overview'){updateProgress();if(moveFocus) $('main').scrollIntoView({block:'start'});return;}
    if(required.includes(active)&&!state.started){state.started=true;save();}
    const isIntro=int.includes(active), section=isIntro?int:module;
    const sectionDone=section.filter(x=>state.completed.includes(x)).length;
    const pct=Math.round(sectionDone/section.length*100);
    $('sidebarHeading').textContent=isIntro?'Getting Started':'Module 1 · From RAID Administration to Risk Intelligence';
    $('sideCount').textContent=sectionDone+' of '+section.length+' activities completed';
    $('sideBar').style.width=pct+'%';$('sideBar').parentElement.setAttribute('aria-valuenow',pct);
    const visible=isIntro?int:[...module.slice(0,4),'resources','assignment'];
    $('riskNav').innerHTML=visible.map((id,i)=>'<a href="#'+id+'" '+(active===id?'aria-current="step"':'')+'>'+(state.completed.includes(id)?'✓ ': '')+(id==='resources'||id==='assignment'?'':(i+1)+'. ')+esc(names[id])+'</a>').join('');
    $('riskNav').hidden=false;$('riskMenu').setAttribute('aria-expanded','true');
    const index=required.indexOf(active);
    const previous=index>0?required[index-1]:'overview';
    const next=index>=0&&index<required.length-1?required[index+1]:'overview';
    const label=active==='intro-4'?'Finish Getting Started & open Module 1 →':active==='assignment'?'Complete Module 1 & review progress →':state.completed.includes(active)?'Continue →':'Mark complete & continue →';
    const controls=active==='resources'?'<a class="btn outline" href="#lesson-4">← Previous lesson</a><a class="btn" href="#assignment">Final assessment →</a>':
      '<a class="btn outline" href="#'+previous+'">← Previous</a><button class="btn" type="button" id="complete">'+esc(label)+'</button>';
    $('lessonView').innerHTML=pages[active]()+'<p class="risk-storage small" id="storageStatus" '+(storageAvailable?'hidden':'')+'>Progress cannot be saved in this browser. It will remain available in this tab only.</p><div class="risk-controls">'+controls+'</div>';
    if($('complete')) $('complete').onclick=()=>{
      if(active==='assignment'&&state.checks.length!==5)return;
      if(!state.completed.includes(active))state.completed.push(active);
      save();updateProgress();focusNext=true;location.hash=next;
    };
    if($('checkAnswer')){
      $('lessonView').querySelectorAll('input[name="answer"]').forEach(input=>input.onchange=()=>{state.answers[active]=Number(input.value);save();$('feedback').hidden=true;});
      $('checkAnswer').onclick=()=>{
        const chosen=$('lessonView').querySelector('input[name="answer"]:checked');
        const msg=$('feedback');msg.hidden=false;
        if(!chosen){msg.textContent='Select an answer before checking.';msg.classList.add('incorrect');return;}
        const q=questions[active];const correct=Number(chosen.value)===q.correct;
        msg.textContent=(correct?'Correct. ':'Not quite. Try again. ')+q.why;msg.classList.toggle('incorrect',!correct);
      };
    }
    $('lessonView').querySelectorAll('[data-field]').forEach(input=>input.oninput=()=>{state.fields[input.dataset.field]=input.value;save();if($('storageStatus'))$('storageStatus').hidden=storageAvailable;});
    $('lessonView').querySelectorAll('[data-criterion]').forEach(input=>input.onchange=()=>{
      const i=Number(input.dataset.criterion);
      state.checks=input.checked?[...new Set([...state.checks,i])]:state.checks.filter(x=>x!==i);save();review();
    });
    if(active==='lesson-3'){
      makePrompt();
      $('generatePrompt').onclick=makePrompt;
      $('copyPrompt').onclick=async()=>{
        makePrompt();
        try {await navigator.clipboard.writeText($('promptOutput').textContent);$('copyStatus').textContent='Prompt copied.';}
        catch {$('copyStatus').textContent='Copy unavailable. You can select and copy the generated text manually.';$('promptOutput').focus();}
      };
    }
    review();updateProgress();
    if(moveFocus){$('lessonView').focus({preventScroll:true});$('lessonView').scrollIntoView({block:'start'});}
  };
  $('riskMenu').onclick=()=>{const open=$('riskMenu').getAttribute('aria-expanded')==='true';$('riskMenu').setAttribute('aria-expanded',String(!open));$('riskNav').hidden=open;};
  $('reset').onclick=()=>{
    if(!confirm('Reset only your Risk Intelligence prototype progress and responses?'))return;
    state={completed:[],answers:{},fields:{},checks:[],started:false};save();location.hash='overview';
  };
  document.querySelector('.skip').onclick=event=>{event.preventDefault();(active==='overview'?$('main'):$('lessonView')).focus();};
  window.addEventListener('hashchange',()=>{render(focusNext||location.hash!=='#curriculum');focusNext=false;});
  render();
})();
