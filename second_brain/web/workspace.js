"use strict";
const $ = id => document.getElementById(id);
const state = {token:"", generation:0, view:"all", project:"", page:0, size:30,
  current:null, dirty:false, busy:false, listRequest:0, summaryRequest:0, favorite:false, pinned:false};
const form = $("editor-form");
const titleFor = {all:"All knowledge", pinned:"Pinned", favorite:"Favorites", idea:"Idea vault", research:"Research", activity:"Activity"};
const localeDate = value => new Date(value).toLocaleDateString(undefined,{month:"short",day:"numeric",year:"numeric"});
function message(id,text){$(id).textContent=text;}
function element(tag,text,cls){const node=document.createElement(tag); if(text!==undefined) node.textContent=text; if(cls) node.className=cls; return node;}
function clearEditor(){
  state.current=null; state.dirty=false; state.favorite=false;state.pinned=false;
  form.reset();$("preview").replaceChildren();form.hidden=true;$("empty").hidden=false;
  form.inert=false;message("save-status","");
}
function lock(reason=""){
  state.generation++;state.token="";state.listRequest++;state.summaryRequest++;state.busy=false;
  clearEditor();$("workspace").hidden=true;$("gate").hidden=false;
  $("list").replaceChildren();$("projects").replaceChildren();$("token").value="";
  $("search").value="";$("tag-filter").value="";$("kind-filter").value="";
  $("view-title").textContent=titleFor.all;message("list-status","");message("gate-status",reason);
  for(const id of ["all","favorites","pinned","ideas","research"])message("count-"+id,"0");
  state.view="all";state.project="";state.page=0;$("token").focus();
}
async function request(path, options={}){
  const generation=state.generation;
  const response=await fetch(path,{...options,cache:"no-store",headers:{
    Authorization:"Bearer "+state.token,...(options.body?{"Content-Type":"application/json"}:{}),...options.headers
  }});
  if(generation!==state.generation)throw new Error("Session changed");
  if(response.status===401){lock("Invalid token or session expired.");throw new Error("Authentication required");}
  if(!response.ok){
    if(response.status===409)throw new Error("This note changed elsewhere. Reopen it before saving.");
    if(response.status===422)throw new Error("Check the fields and their length limits.");
    throw new Error("Request failed ("+response.status+").");
  }
  return response.status===204?null:response.json();
}
function allowLeave(){return !state.busy&&(!state.dirty||window.confirm("Discard unsaved changes?"));}
function navState(){
  document.querySelectorAll("[data-view]").forEach(b=>b.classList.toggle("active",b.dataset.view===state.view&&state.view!=="project"));
  document.querySelectorAll("[data-project]").forEach(b=>b.classList.toggle("active",state.view==="project"&&b.dataset.project===state.project));
  $("view-title").textContent=state.view==="project"?state.project:titleFor[state.view];
  $("filters").hidden=state.view==="activity";$("search").hidden=state.view==="activity";
  $("kind-filter").disabled=["idea","research"].includes(state.view);
}
async function refreshSummary(){
  const req=++state.summaryRequest;
  const data=await request("/api/v1/summary");
  if(req!==state.summaryRequest||!state.token)return;
  for(const [id,key] of Object.entries({all:"total",favorites:"favorites",pinned:"pinned",ideas:"ideas",research:"research"}))message("count-"+id,String(data[key]));
  const projects=$("projects");projects.replaceChildren();
  if(!data.projects.length)projects.append(element("p","No projects yet","message"));
  for(const project of data.projects){
    const button=element("button",undefined,"nav-item");
    button.dataset.project=project.name;button.append(element("span",project.name),element("span",String(project.count)));
    button.addEventListener("click",()=>changeView("project",project.name));
    projects.append(button);
  }
  navState();
}
function selectCard(){
  document.querySelectorAll("[data-note]").forEach(b=>b.classList.toggle("selected",b.dataset.note===state.current?.id));
}
function noteCard(note){
  const button=element("button",undefined,"note-card");button.dataset.note=note.id;
  button.append(element("span",(note.pinned?"• ":"")+(note.favorite?"★ ":"")+note.title,"note-title"));
  button.append(element("span",note.body.replace(/\s+/g," ").trim().slice(0,200)||"No content yet","note-snippet"));
  const meta=element("span",undefined,"note-meta");
  meta.append(element("span",note.kind+(note.project?" · "+note.project:"")),element("span",localeDate(note.updated_at)));button.append(meta);
  button.addEventListener("click",()=>openNote(note.id));return button;
}
async function refreshList(){
  const req=++state.listRequest;
  const currentView=state.view;
  message("list-status","Loading…");$("prev").disabled=true;$("next").disabled=true;
  const list=$("list");
  try{
    if(currentView==="activity"){
      const data=await request("/api/v1/activity");
      if(req!==state.listRequest||!state.token)return;
      list.replaceChildren();$("pager").hidden=true;
      for(const event of data){
        const row=element("div",undefined,"activity-row");
        row.append(element("strong",event.action[0].toUpperCase()+event.action.slice(1)+" · "+(event.title||"Deleted record")),element("small",new Date(event.occurred_at).toLocaleString()));
        if(event.title){const b=element("button","Open note");b.addEventListener("click",()=>openNote(event.note_id));row.append(b);}
        list.append(row);
      }
      message("list-status",data.length?"Recent changes · latest 30":"No activity yet.");return;
    }
    const p=new URLSearchParams({limit:String(state.size+1),offset:String(state.page*state.size),q:$("search").value,tag:$("tag-filter").value});
    if(currentView==="project")p.set("project",state.project);
    if(["idea","research"].includes(currentView))p.set("kind",currentView);
    else if($("kind-filter").value)p.set("kind",$("kind-filter").value);
    if(currentView==="favorite")p.set("favorite","true");
    if(currentView==="pinned")p.set("pinned","true");
    const notes=await request("/api/v1/notes?"+p);
    if(req!==state.listRequest||!state.token)return;
    if(!notes.length&&state.page>0){state.page--;return refreshList();}
    list.replaceChildren();$("pager").hidden=false;const visible=notes.slice(0,state.size);
    for(const note of visible)list.append(noteCard(note));
    selectCard();$("prev").disabled=state.page===0;$("next").disabled=notes.length<=state.size;
    message("page-label","Page "+(state.page+1));
    message("list-status",visible.length?visible.length+" records on this page":"No matching knowledge.");
  }catch(error){if(req===state.listRequest&&state.token){list.replaceChildren();message("list-status",error.message);}}
}
function changeView(view,project=""){
  state.view=view;state.project=project;state.page=0;navState();refreshList();
}
function switchTab(preview){
  $("edit-tab").classList.toggle("active",!preview);$("preview-tab").classList.toggle("active",preview);
  $("edit-tab").setAttribute("aria-pressed",String(!preview));$("preview-tab").setAttribute("aria-pressed",String(preview));
  $("body").hidden=preview;$("preview").hidden=!preview;
  if(preview)renderMarkdown($("body").value,$("preview"));
}
// Deliberately limited Markdown: never inserts HTML, creates links, or loads remote media.
function inline(text,node){
  const pattern=/(`[^`\n]+`|\*\*[^*\n]+\*\*|\*[^*\n]+\*)/g;
  let start=0;
  for(const match of text.matchAll(pattern)){
    node.append(document.createTextNode(text.slice(start,match.index)));
    const value=match[0],n=value.startsWith("`")?element("code",value.slice(1,-1)):value.startsWith("**")?element("strong",value.slice(2,-2)):element("em",value.slice(1,-1));
    node.append(n);start=match.index+value.length;
  }
  node.append(document.createTextNode(text.slice(start)));
}
function renderMarkdown(text,target){
  target.replaceChildren();let code=null,list=null;
  for(const line of text.split(/\r?\n/)){
    if(line.startsWith("```")){
      if(code){code=null;}else{code=element("pre","");target.append(code);}list=null;continue;
    }
    if(code){code.append(document.createTextNode(line+"\n"));continue;}
    const heading=line.match(/^(#{1,3})\s+(.+)$/);
    const item=line.match(/^\s*([-*]|\d+\.)\s+(.+)$/);
    if(item){const tag=/\d/.test(item[1])?"ol":"ul";if(!list||list.tagName!==tag.toUpperCase()){list=element(tag);target.append(list);}const li=element("li");inline(item[2],li);list.append(li);continue;}
    list=null;if(!line.trim())continue;const node=element(heading?"h"+heading[1].length:"p");inline(heading?heading[2]:line,node);target.append(node);
  }
}
function fillEditor(note){
  state.current=note;state.dirty=false;
  state.pinned=Boolean(note?.pinned);state.favorite=Boolean(note?.favorite);
  $("title").value=note?.title||"";$("body").value=note?.body||"";
  $("project").value=note?.project??(state.view==="project"?state.project:"");
  $("source").value=note?.source||"";$("tags").value=(note?.tags||[]).join(", ");
  $("kind").value=note?.kind||(["idea","research"].includes(state.view)?state.view:"note");
  $("pin").setAttribute("aria-pressed",String(state.pinned));$("favorite").setAttribute("aria-pressed",String(state.favorite));
  message("editor-caption",note?"UPDATED "+localeDate(note.updated_at):"NEW RECORD");message("save-status","");
  $("delete").hidden=!note;form.hidden=false;$("empty").hidden=true;switchTab(false);selectCard();
}
async function openNote(id){
  if(!allowLeave())return;const generation=state.generation;state.busy=true;form.inert=true;
  try{const note=await request("/api/v1/notes/"+encodeURIComponent(id));if(generation===state.generation){fillEditor(note);$("title").focus();if(window.innerWidth<=760)form.scrollIntoView({block:"start"});}}
  catch(error){if(generation===state.generation)message("list-status",error.message);}
  finally{if(generation===state.generation){state.busy=false;form.inert=false;}}
}
function newNote(){if(!allowLeave())return;fillEditor(null);$("title").focus();if(window.innerWidth<=760)form.scrollIntoView({block:"start"});}
function readInput(){
  const original=state.current?.tags||[];
  const tags=$("tags").value===original.join(", ")?original:$("tags").value.split(",").map(t=>t.trim()).filter(Boolean);
  if(tags.length>30||tags.some(t=>t.length>80))throw new Error("Use at most 30 tags, each up to 80 characters.");
  if(!$("title").value.trim())throw new Error("A title is required.");
  return {title:$("title").value,body:$("body").value,project:$("project").value.trim(),source:$("source").value.trim(),tags:tags,kind:$("kind").value,pinned:state.pinned,favorite:state.favorite};
}
form.addEventListener("input",()=>state.dirty=true);
form.addEventListener("submit",async event=>{
  event.preventDefault();if(state.busy||!state.token)return;
  let data;try{data=readInput();}catch(error){message("save-status",error.message);return;}
  const generation=state.generation,current=state.current;state.busy=true;form.inert=true;message("save-status","Saving…");
  try{
    const saved=await request("/api/v1/notes"+(current?"/"+current.id:""),{method:current?"PUT":"POST",body:JSON.stringify(data),headers:current?{"If-Match":current.updated_at}:{}});
    if(generation!==state.generation)return;
    fillEditor(saved);message("save-status","Saved locally.");
    await Promise.all([refreshSummary(),refreshList()]);
  }catch(error){if(generation===state.generation)message("save-status",error.message);}
  finally{if(generation===state.generation){state.busy=false;form.inert=false;}}
});
$("delete").addEventListener("click",async()=>{
  if(state.busy||!state.current||!window.confirm("Permanently delete this record and its content?"))return;
  const generation=state.generation;state.busy=true;form.inert=true;
  try{await request("/api/v1/notes/"+state.current.id,{method:"DELETE",headers:{"If-Match":state.current.updated_at}});if(generation===state.generation){clearEditor();await Promise.all([refreshSummary(),refreshList()]);}}
  catch(error){if(generation===state.generation)message("save-status",error.message);}
  finally{if(generation===state.generation){state.busy=false;form.inert=false;}}
});
$("unlock-form").addEventListener("submit",async event=>{
  event.preventDefault();if(state.busy)return;state.busy=true;
  state.token=$("token").value.trim();const generation=++state.generation;
  $("token").value="";message("gate-status","Unlocking…");
  try{
    await refreshSummary();if(generation!==state.generation)return;
    $("gate").hidden=true;$("workspace").hidden=false;navState();await refreshList();if(generation===state.generation)$("search").focus();
  }catch(error){if(generation===state.generation)lock(error.message);}
  finally{if(generation===state.generation)state.busy=false;}
});
$("new-note").addEventListener("click",newNote);$("empty-new").addEventListener("click",newNote);
$("lock").addEventListener("click",()=>{if(allowLeave())lock();});
$("pin").addEventListener("click",()=>{state.pinned=!state.pinned;state.dirty=true;$("pin").setAttribute("aria-pressed",String(state.pinned));});
$("favorite").addEventListener("click",()=>{state.favorite=!state.favorite;state.dirty=true;$("favorite").setAttribute("aria-pressed",String(state.favorite));});
$("edit-tab").addEventListener("click",()=>switchTab(false));$("preview-tab").addEventListener("click",()=>switchTab(true));
document.querySelectorAll("[data-view]").forEach(b=>b.addEventListener("click",()=>changeView(b.dataset.view)));
let debounce;
for(const id of ["search","kind-filter","tag-filter"]){$(id).addEventListener(id==="kind-filter"?"change":"input",()=>{state.page=0;clearTimeout(debounce);debounce=setTimeout(()=>{if(state.token)refreshList();},200);});}
$("prev").addEventListener("click",()=>{if(state.page>0){state.page--;refreshList();}});
$("next").addEventListener("click",()=>{state.page++;refreshList();});
window.addEventListener("beforeunload",event=>{if(state.dirty){event.preventDefault();event.returnValue="";}});
