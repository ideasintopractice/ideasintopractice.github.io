/* Ideas Into Practice Academy — independent course progress, local browser only. */
(function(){
 const registry={atlas:{name:'AI-Powered Project Planning & Estimation',url:'courses/ai-project-planning/index.html',intro:'iip-atlas-intro-v2',modules:['iip-atlas-module1-v1','iip-atlas-module2-v1','iip-atlas-module3-v1','iip-atlas-module4-v1','iip-atlas-module5-v1','iip-atlas-module6-v1'],published:6,planned:6}};
 const read=k=>{try{const v=JSON.parse(localStorage.getItem(k));return v&&typeof v==='object'&&!Array.isArray(v)?v:{}}catch{return {}}};
 const steps=[0,1,2,3], lessons=['1','2','3','4'];
 const done=(v,allowed)=>[...new Set((Array.isArray(v)?v:[]).filter(x=>allowed.includes(x)))];
 const get=id=>{const c=registry[id];if(!c)return null;const intro=read(c.intro),modules=c.modules.slice(0,c.published).map(read);const ic=done(intro.completed,steps),mc=modules.map(m=>done(m.completed,lessons));const count=ic.length+modules.reduce((sum,m,i)=>sum+mc[i].length+(m.assessmentComplete===true?1:0),0);const total=4+c.published*5;const hasStarted=count>0||intro.started===true||intro.current>0||modules.some(m=>m.started===true||m.page&&m.page!=='1');const allDone=count===total;
 let target=c.url.replace('index.html','introduction/index.html?step='+ (steps.find(n=>!ic.includes(n))??0));
 if(ic.length===4){for(let i=0;i<modules.length;i++){const page=lessons.find(n=>!mc[i].includes(n))||(modules[i].assessmentComplete!==true?'assignment':null);if(page){target=c.url.replace('index.html',`module-${i+1}/index.html?page=${page}`);break}}}
 const sections=[{completed:ic.length,total:4,target:c.url.replace('index.html','introduction/index.html?step='+(steps.find(n=>!ic.includes(n))??0))},...modules.map((m,i)=>({completed:mc[i].length+(m.assessmentComplete===true?1:0),total:5,target:c.url.replace('index.html',`module-${i+1}/index.html?page=${lessons.find(n=>!mc[i].includes(n))||(m.assessmentComplete!==true?'assignment':'1')}`)}))];
 return {sections,name:c.name,status:allDone?'completed':hasStarted?'in-progress':'not-started',label:allDone?'Review Course':hasStarted?'Continue Learning':'Start Learning',progress:Math.round(count/total*100),completed:count,total,target:allDone?c.url:target,overview:c.url,hasStarted,allDone};};
 window.IIPProgress={registry,get,read};
})();
