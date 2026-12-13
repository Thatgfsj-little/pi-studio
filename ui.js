'use strict';
const $ = x => document.querySelector(x), main = $('main'), dialog = $('dialog');
const send = data => window.webkit.messageHandlers.studio.postMessage(JSON.stringify(data));
function cancelDialog(){
 if(discovering){discovering=false;busy=false;send({action:'cancel_discovery'});}
 dialog.close();
}
const esc = x => String(x ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const paths = {
 grid:'M3 4h18v16H3z M7 9l3 3-3 3m6 0h4', play:'M6 4l13 8-13 8z',
 home:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 models:'m12 2 9 5-9 5-9-5z M3 12l9 5 9-5 M3 17l9 5 9-5',
 agents:'M9 4a3 3 0 1 0 6 0 3 3 0 1 0-6 0 M2 18a3 3 0 1 0 6 0 3 3 0 1 0-6 0 M16 18a3 3 0 1 0 6 0 3 3 0 1 0-6 0 M12 7v4M5 15v-4h14v4',
 servers:'M7 2v5m6-5v5M4 7h12v3a6 6 0 1 1-12 0z M10 16v1a4 4 0 0 0 8 0v-2h3',
 skills:'M9 3l2.2 6.8L18 12l-6.8 2.2L9 21l-2.2-6.8L1 12l5.8-2.2z M19 2v6m-3-3h6m-2 12v4m-2-2h4',
 memory:'M6 3h14v18H6a3 3 0 0 1-3-3V6a3 3 0 0 1 3-3 M3 18a3 3 0 0 1 3-3h14 M8 7h7m-7 4h5',
 providers:'M3 5h18v6H3z M3 15h18v5H3z M7 8h.5 M7 17.5h.5',
 folder:'M2 6a2 2 0 0 1 2-2h5l3 3h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2z',
 reload:'M20 4v6h-6M4 20v-6h6M20 10a8 8 0 0 0-14-4M4 14a8 8 0 0 0 14 4',
 arrow:'M5 12h14m-6-6 6 6-6 6', right:'m9 6 6 6-6 6', close:'M6 6l12 12M6 18 18 6', plus:'M5 12h14M12 5v14',
 search:'M18 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0m-2 6 5 5',
 edit:'m15 5 4 4M4 20l1-5L17 3a2.8 2.8 0 0 1 4 4L9 19z',
 scout:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0m-5-4-2 6-6 2 2-6z',
 planner:'M5 4h14v17H5z M9 2h6v4H9z M9 11h6 M9 15h4',
 worker:'m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16', reviewer:'M12 2 3 6v6q0 6 9 10 9-4 9-10V6z M8 12l3 3 5-6',
};
const icon = (name,size=18) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]||paths.agents}"/></svg>`;
const orbit = `<svg class="orbit" viewBox="0 0 370 220" fill="none"><defs><radialGradient id="orb" cx=".28" cy=".24" r=".8"><stop stop-color="#fcfaff"/><stop offset=".38" stop-color="#c5c5ff"/><stop offset=".72" stop-color="#9781f7"/><stop offset="1" stop-color="#6a52e5"/></radialGradient><linearGradient id="ring"><stop stop-color="#e2ddff"/><stop offset="1" stop-color="#9383db"/></linearGradient></defs>
<g transform="rotate(-23 200 110)" stroke="url(#ring)"><ellipse cx="200" cy="110" rx="156" ry="65"/><ellipse cx="200" cy="110" rx="123" ry="46"/><ellipse cx="200" cy="110" rx="188" ry="87" stroke-dasharray="3 7"/><circle cx="200" cy="110" r="65" fill="url(#orb)" stroke="none"/><path d="M44 110a156 65 0 0 0 312 0 M77 110a123 46 0 0 0 246 0" stroke="white" stroke-width="2"/><circle cx="76" cy="109" r="10" fill="url(#orb)"/><circle cx="317" cy="153" r="6" fill="#7adcc6"/><circle cx="121" cy="54" r="5" fill="white"/></g><path d="M178 96q4-6 14-6h33l-3 9h-7l-4 20q-1 9 8 6l-2 8q-20 5-16-14l4-20h-10l-8 34h-11l10-34h-10z" fill="white"/></svg>`;
const pages = {home:'概览',grid:'批量启动',models:'模型库',agents:'子代理',servers:'MCP 服务',skills:'技能',memory:'全局记忆',providers:'供应商'};
const hints = {home:'管理这台电脑上的 Pi 配置',grid:'在一个窗口中并排运行多个 Pi 会话或普通终端。',models:'管理 models.json 中的对话模型，点击条目编辑参数。',agents:'每个角色有独立的上下文、模型、工具和任务指令。',servers:'启用状态来自本机配置，实时连接状态请在 Pi 中输入 /mcp。',skills:'管理用户目录 skills 下的技能，可自动匹配或仅通过命令调用。',memory:'独立保存在 AGENTS.md，适用于所有工作目录。',providers:'管理自定义模型接口，已保存的 API 密钥不回显。'};
const titles = {models:'模型',agents:'子代理',servers:'MCP 服务',skills:'技能',providers:'供应商'};
const nick = {scout:'代码探索',planner:'方案规划',worker:'任务执行',reviewer:'代码审查'};
const colors = {agents:'violet',worker:'violet',scout:'green',planner:'blue',reviewer:'orange',skills:'orange',servers:'green',models:'blue'};
const badge = (text,cls='') => `<span class="badge ${cls}">${esc(text)}</span>`;
const btn = (action, label, glyph='', cls='') => `<button type="button" data-act="${esc(action)}" class="${cls}" title="${esc(label)}">${glyph?icon(glyph,16):''}${esc(label)}</button>`;
const mark = k => `<span class="mark ${Object.hasOwn(colors,k)?colors[k]:'violet'}">${icon(Object.hasOwn(nick,k)?k:Object.hasOwn(pages,k)?k:'agents',21)}</span>`;
const model = key => state.models.find(m=>m.key===key);
const display = key => model(key)?.name || key || '跟随主模型';
const K = n => n>=1000000 ? `${+(n/1000000).toFixed(1)}M` : n>=1000 ? `${+(n/1000).toFixed(1)}K` : n;
let state, page='home', editing, timer, busy=false, discovering=false, discoveredModels=[], discoveryProvider='';
function toast(text){ clearTimeout(timer); $('#toast').textContent=text; $('#toast').className='show'; timer=setTimeout(()=>$('#toast').className='',3500); }
function receive({error,state:data,action,groups,directory,startPage,provider,models}){
 busy=false;
 if(action==='cancel_discovery'){
  discovering=false;
  if(data){state=data;render();}
  if(groups)gridChanged(groups);
  return;
 }
 if(action==='discovered') discovering=false;
 if($('#start-grid')) $('#start-grid').disabled=false;
 if(error){
  discovering=false;
  if(data) state=data;
  if($('#error')) $('#error').textContent=error;
  else if(dialog.open) $('#error').textContent=error;
  else if(!state) main.innerHTML=`<h2>配置读取失败</h2><p>${esc(error)}</p>${btn('reload','重试','reload')}`;
  else toast(error);
  return;
 }
 if(action==='discovered'){
  if(data) state=data;
  renderDiscovery(provider,models||[]);
  return;
 }
 if(groups) gridChanged(groups);
 if(action==='choose'){
  if(directory){grid.directory=directory; $('[name=directory]').value=directory;}
  return;
 }
 if(action==='launch'||action==='present') return;
 if(action==='load'){grid.directory=directory;page=startPage;}
 state=data; if(dialog.open) dialog.close(); render();
 if(action==='import_models') toast('已导入所选模型 · 在 Pi 中输入 /reload 加载变更');
 if(action==='save'||action==='save_discover') toast('已保存 · '+(editing.kind==='default'?'新启动的 Pi 将使用此设置':'在 Pi 中输入 /reload 加载变更'));
 if(action==='refresh') toast('已重新读取本机配置');
}
function nav(){
 $('aside').innerHTML=`<div id="brand"><b>π</b>Pi Studio</div><small>工作空间</small>`+
 Object.keys(pages).filter(k=>k!=='providers').map(k=>`<button data-act="go:${k}" class="${page===k?'active':''}">${icon(k)}${pages[k]}${state[k] instanceof Array?`<i>${state[k].length}</i>`:''}</button>`).join('')+
 `<small>连接</small><button data-act="go:providers" class="${page==='providers'?'active':''}">${icon('providers')}供应商<i>${state.providers.length}</i></button>
 <div class="bottom"><button data-act="folder" title="${esc(state.path)}">${icon('folder')}配置目录</button><div class="note">修改后在 Pi 输入 <code>/reload</code><br>默认模型在新进程生效</div></div>`;
}
function row(k,item,i){
 let title=item.name, sub=item.description, tags='';
 if(k==='agents'){
  sub=`${Object.hasOwn(nick,item.name)?nick[item.name]+'  ·  ':''}${display(item.model)}`;
  tags=(item.enabled?'':badge('停用'))+(item.alternatives.length?badge(`+${item.alternatives.length} 备选`,'blue'):'')+badge(item.thinking||'跟随')+badge(`${item.tools.length} 工具`);
 } else if(k==='models'){
  sub=item.key; tags=(state.default===item.key?badge('默认','violet'):'')+(item.image?badge('图像','green'):'')+(item.reasoning?badge('推理','blue'):'')+badge(K(item.context));
 } else if(k==='servers') tags=badge(item.http?'HTTP':'stdio')+badge(item.exposure)+badge(item.enabled?'已启用':'停用',item.enabled?'green':'');
 else if(k==='providers'){ sub=item.url;tags=badge(item.api)+badge(`${state.models.filter(m=>m.provider===title).length} 模型`); }
 else tags=badge(item.manual?'仅手动':'自动匹配',item.manual?'':'green');
 return `<button class="row" data-act="edit:${k}:${i}">${mark(k==='agents'?item.name:k)}<div class="grow"><b>${esc(title)}</b><p title="${esc(sub)}">${esc(sub)}</p></div>${tags}${icon('right',15)}</button>`;
}
function overview(){
 const m=model(state.default);
 return `<section class="hero">${orbit}<div><span class="eyebrow">默认模型</span><h2>${esc(m?.name||state.default||'尚未选择')}</h2>
 <p>${esc(m?.provider||'Pi')} &nbsp; / &nbsp; ${esc(state.thinking)}${m?` &nbsp; / &nbsp; ${K(m.context)} 上下文`:''}</p>${btn('default','切换模型','models','bright')}</div></section>
 <section class="tiles">${['models','agents','servers','skills'].map(k=>`<button data-act="go:${k}">${mark(k)}<div><strong>${state[k].length}</strong><p>${pages[k]}</p></div>${icon('right',15)}</button>`).join('')}</section>
 <div class="bar"><h3>子代理团队</h3>${btn('go:agents','管理','arrow','subtle')}</div>
 <div class="cards">${state.agents.slice(0,6).map((a,i)=>`<button data-act="edit:agents:${i}">${mark(a.name)}<div class="grow"><b>${esc(a.name)} <em>${Object.hasOwn(nick,a.name)?nick[a.name]:''}</em></b><p>${esc(display(a.model))} · ${a.tools.length} 工具</p></div>${a.enabled?icon('right',16):badge('停用')}</button>`).join('')||btn('new:agents','新建子代理','plus')}</div>`;
}
function render(){
 nav(); const list=Object.hasOwn(titles,page);
 main.innerHTML=`<header><div class="grow"><h1>${pages[page]}</h1><p>${hints[page]}</p></div>${btn('reload','刷新','reload','quiet')}${list?btn('new:'+page,'新建'+titles[page],'plus','primary'):page==='memory'?btn('memory','编辑记忆','edit','primary'):page==='home'?btn('go:grid','批量启动','grid','primary'):''}</header>`+
 state.warnings.map(t=>`<p class="warn">${esc(t)}</p>`).join('')+
 (list?`<div class="bar filter"><label>${icon('search',16)}<input placeholder="搜索${pages[page]}…" id="query"></label>${page==='models'?btn('default','设定默认模型','models'):''}</div><section id="list"></section>`:
 page==='home'?overview():page==='grid'?gridPage():`<pre>${esc(state.memory||'尚未设置全局记忆')}</pre>`);
 if(page==='grid') bindGrid();
 if(list){
  const filter=()=>{
   const q=$('#query').value.trim().toLowerCase();
   const items=state[page].map((x,i)=>[x,i]).filter(([x])=>[x.name,x.description,x.key,x.model,x.url].join(' ').toLowerCase().includes(q));
   $('#list').innerHTML=items.map(([x,i])=>row(page,x,i)).join('')||`<div class="empty">${mark(page)}<h3>${q?'没有匹配项':'还没有'+titles[page]}</h3>${q?'试试其他关键词':btn('new:'+page,'创建第一个'+titles[page],'plus','primary')}</div>`;
  };
  $('#query').oninput=filter; filter();
 }
 main.scrollTop=0;
}
const field=(key,label,val='',attrs='required')=>`<label>${label}<input name="${key}" value="${esc(val)}" ${attrs}></label>`;
const area=(key,label,val='',rows=7)=>`<label>${label}<textarea required spellcheck="false" rows="${rows}" name="${key}">${esc(val)}</textarea></label>`;
const check=(k,title,on)=>`<label class="toggle"><input type="checkbox" name="${k}" ${on?'checked':''}>${title}</label>`;
const select=(k,label,opts,v,attrs='')=>`<label>${label}<select name="${k}" ${attrs}>${opts.map(o=>{const [x,t]=Array.isArray(o)?o:[o,o];return `<option value="${esc(x)}" ${v===x?'selected':''}>${esc(t)}</option>`;}).join('')}</select></label>`;
const group=(...items)=>`<div class="group">${items.join('')}</div>`;
const note=text=>`<p class="info">${text}</p>`;
function edit(kind,i){
 const fresh=i===undefined, x=fresh?{}:state[kind][i];
 const add=fresh&&Object.hasOwn(titles,kind);
 editing={kind,new:add};
 let html='',heading=({default:'默认模型与思考等级',memory:'编辑全局记忆'})[kind]||`${add?'新建':'编辑'}${titles[kind]}`;
 const id=field('name','名称',x.name,add?'required maxlength="64"':'required readonly');
 const desc=area('description','描述',x.description,2);
 const options=state.models.map(m=>[m.key,`${m.name}  ·  ${m.provider}`]);
 const current=kind==='default'?state.default:x.model;
 if(current&&!model(current)) options.unshift([current,current]);
 if(kind==='agents'||kind==='default'){
  if(kind==='agents') html+=group(id,check('enabled','启用角色',x.enabled??true))+desc;
  else if(!options.length) return toast('请先添加供应商和模型');
  html+=select('model','模型',kind==='agents'?[['','跟随主模型'],...options]:options,current||'')+'<div id="level"></div>';
  if(kind==='default') html+=note('保存后，重新启动 Pi 使用此默认值。当前对话可通过 /model 切换。');
  else {
   const allow=x.alternatives||[];
   const models=options.concat(allow.filter(k=>!options.some(([v])=>v===k)).map(k=>[k,k]));
   html+=`<details><summary>备选模型白名单 · <span id="count"></span></summary>`+note('仅授权以下额外模型供主助手临时指定。留空时只用角色默认模型。')+
    `<div class="allow">${models.map(([key,label])=>`<label class="toggle"><input type="checkbox" name="extra" value="${esc(key)}" ${allow.includes(key)?'checked':''}>${esc(label)}</label>`).join('')}</div></details>`+
    `<div>可用工具</div><div class="checks">${state.tools.map(t=>check(t,t,(x.tools||['read','grep','find','ls']).includes(t))).join('')}</div>`+note('全不选即禁用工具。bash 可执行任意本机命令，不是只读权限。')+area('body','角色指令',x.body);
  }
 } else if(kind==='models'){
  if(!state.providers.length) return toast('请先创建一个供应商');
  html=select('provider','供应商',state.providers.map(p=>p.name),x.provider,add?'':'disabled')+field('id','模型 ID',x.id,add?'required':'readonly')+field('name','显示名称',x.name,'')+group(field('context','上下文窗口',x.contextText??x.context??128000,'inputmode="decimal" placeholder="例如 128K 或 1.5M" required'),field('tokens','最大输出',x.tokensText??x.tokens??16384,'inputmode="decimal" placeholder="例如 16K" required'))+group(check('reasoning','支持推理',x.reasoning),check('image','支持图像输入',x.image));
 } else if(kind==='providers'){
  const apis=[...state.apis];if(x.api&&!apis.includes(x.api)) apis.unshift(x.api);
  const defaultAuth=x.authHeader??(x.name==='openai'||x.name==='openrouter'||(x.api?String(x.api).startsWith('openai-'):add));
  html=id+field('url','接口地址',x.url,'placeholder="https://…/v1" required')+select('api','协议',apis,x.api)+field('key','API 密钥或 $环境变量', '',`type="password" autocomplete="new-password" placeholder="${x.hasKey?'已配置，留空保持不变':'建议使用 $环境变量'}"`)+check('authHeader','以 Authorization: Bearer 发送密钥',defaultAuth)+note('只填写你信任的地址。更改接口后，已有认证信息将发送给新的服务端。')+btn('discover-provider','获取可用模型','search','subtle');
 } else if(kind==='servers'){
  const exp=[...state.exposures];if(x.exposure&&!exp.includes(x.exposure)) exp.unshift(x.exposure);
  html=group(id,check('enabled','启用服务',x.enabled??false))+group(select('transport','连接方式',['stdio','HTTP'],x.http?'HTTP':'stdio',add?'':'disabled'),select('exposure','工具暴露方式',exp,x.exposure))+
  field('address','启动命令或 HTTP 地址',x.address)+area('args','命令参数 · JSON 数组',x.args||'[]',2)+field('timeout','超时（秒）',x.timeout??60,'type="number" min="1" required')+field('description','描述',x.description,'')+note('启用后 Pi 会运行指定程序或连接远端。原有环境变量、请求头及认证设置保留。');
 } else if(kind==='skills') html=id+desc+check('manual','仅通过 /skill:名称 手动使用',x.manual)+area('body','SKILL.md · 指令正文',x.body,11);
 else html=area('body','AGENTS.md',state.memory,19);
 dialog.className=kind;
 dialog.innerHTML=`<form autocomplete="off"><div class="bar"><h3>${heading}</h3>${btn('cancel','关闭','close','icon')}</div><div class="fields">${html}</div><div id="error" role="alert"></div><footer>${!fresh?btn('delete','移除','','danger'):''}<div class="grow"></div>${btn('cancel','取消')}<button class="primary" id="save">保存</button></footer></form>`;
 const f=$('form'),el=f.elements;
 if(el.model){
  const levels=v=>{
   const m=model(el.model.value), map=m?.mapping||{};
   const opts=state.levels.filter(l=>!m||(m.reasoning?map[l]!==null&&(!['xhigh','max'].includes(l)||map[l]):l==='off'));
   if(kind==='agents') opts.unshift(['','跟随主会话（按模型能力调整）']);
   $('#level').innerHTML=select('thinking','思考等级',opts,opts.includes(v)?v:kind==='agents'?'':'medium');
  };
  function choices(){
   if(kind!=='agents') return;
   let n=0;
   for(const input of f.querySelectorAll('[name=extra]')){
    input.disabled=input.value===el.model.value;
    if(input.disabled) input.checked=false;
    if(input.checked) n++;
   }
   $('#count').textContent=n?`已选 ${n} 个`:'未启用';
  }
  levels(kind==='default'?state.thinking:x.thinking); choices();
  el.model.onchange=()=>{levels(el.thinking.value);choices();};
  f.onchange=choices;
 }
 if(el.transport){const change=()=>{el.args.disabled=el.transport.value==='HTTP';el.args.parentElement.hidden=el.args.disabled;};el.transport.onchange=change;change();}
 if(kind==='providers'&&add&&!x.api){el.api.onchange=()=>{el.authHeader.checked=el.api.value.startsWith('openai-');};}
 f.onsubmit=e=>{e.preventDefault();save(false);};
 dialog.showModal();
 f.querySelector('.fields input:not([readonly]):not([type=checkbox]),.fields select:not([disabled]),.fields textarea')?.focus({preventScroll:true});
}
function formData(){
 const data={};
 for(const e of $('form').elements) if(e.name) data[e.name]=e.type==='checkbox'?e.checked:e.value;
 if(editing.kind==='agents'){
  data.tools=state.tools.filter(t=>data[t]);
  data.alternatives=new FormData($('form')).getAll('extra');
 }
 if(editing.kind==='servers') data.http=data.transport==='HTTP';
 return data;
}
function save(remove){
 if(busy) return;
 busy=true;send({action:'save',...editing,data:formData(),delete:remove});
}
function renderDiscovery(provider,models){
 discoveryProvider=provider;
 const existing=new Set(state.models.filter(m=>m.provider===provider).map(m=>m.id));
 discoveredModels=models;
 const rows=models.map((m,i)=>{
  const installed=existing.has(m.id);
  return `<label class="model-option ${installed?'installed':''}"><input type="checkbox" name="importModel" value="${i}" ${installed?'disabled':''}><span class="model-meta"><b>${esc(m.name)}</b><code>${esc(m.id)}</code><small>${esc(K(m.context))} 上下文 · ${esc(K(m.tokens))} 最大输出${m.reasoning?' · 推理':''}${m.image?' · 图像':''}${installed?' · 已添加':''}</small></span></label>`;
 }).join('');
 editing={kind:'discovery'};
 dialog.className='discovery';
 dialog.innerHTML=`<form autocomplete="off"><div class="bar"><h3>获取可用模型 · ${esc(provider)}</h3>${btn('cancel','关闭','close','icon')}</div><div class="fields"><label>筛选模型<input id="model-query" placeholder="按名称或模型 ID 搜索"></label><div class="discovery-actions">${btn('select-visible','选择当前结果')}<span>显示 <b id="visible-models">${models.length}</b> 个</span>${btn('clear-models','清除选择')}</div><div class="model-options">${rows||'<p>服务端没有返回模型。</p>'}</div></div><div id="error" role="alert"></div><footer><span id="selected-count" class="info"></span><div class="grow"></div>${btn('cancel','取消')}<button class="primary" id="import-selected" type="button">导入所选模型</button></footer></form>`;
 const filter=()=>{
  const q=$('#model-query').value.trim().toLowerCase();let visible=0;
  for(const row of document.querySelectorAll('.model-option')){
   const show=row.textContent.toLowerCase().includes(q);row.hidden=!show;if(show)visible++;
  }
  const count=$('#visible-models');if(count)count.textContent=String(visible);
 };
 const count=()=>{$('#selected-count').textContent=`已选择 ${document.querySelectorAll('[name=importModel]:checked').length} 个模型`;};
 $('#model-query').oninput=filter;
 dialog.querySelectorAll('[name=importModel]').forEach(e=>e.onchange=count);
 dialog.querySelector('[data-act="select-visible"]').onclick=()=>{dialog.querySelectorAll('.model-option:not([hidden]) [name=importModel]:not(:disabled)').forEach(e=>e.checked=true);count();};
 dialog.querySelector('[data-act="clear-models"]').onclick=()=>{dialog.querySelectorAll('[name=importModel]:not(:disabled)').forEach(e=>e.checked=false);count();};
 $('#import-selected').onclick=()=>{
  const selected=[...dialog.querySelectorAll('[name=importModel]:checked')].map(e=>discoveredModels[Number(e.value)]);
  if(!selected.length){$('#error').textContent='请至少选择一个尚未添加的模型。';return;}
  if(selected.length>100){$('#error').textContent='每次最多导入 100 个模型，请减少选择数量。';return;}
  busy=true;$('#import-selected').disabled=true;send({action:'import_models',provider:discoveryProvider,models:selected});
 };
 filter();count();if(!dialog.open)dialog.showModal();$('#model-query').focus();
}
dialog.addEventListener('cancel',e=>{e.preventDefault();cancelDialog();});
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-act]'); if(!b) return;
 const [action,k,i]=b.dataset.act.split(':');
 if(busy&&action!=='cancel') return;
 if(action==='go'){page=k;render();}
 if(['launch','choose','present'].includes(action)) gridAction(action,k);
 if(action==='new'||action==='edit') edit(k,i===undefined?undefined:Number(i));
 if(action==='discover-provider'){
  const data=formData();
  if(!data.name||!data.url||!data.api){$('#error').textContent='请填写供应商名称、接口地址和协议。';return;}
  busy=true;discovering=true;send({action:'save_discover',...editing,data,delete:false});
 }
 if(action==='memory'||action==='default') edit(action);
 if(action==='cancel') cancelDialog();
 if(action==='folder') send({action});
 if(action==='reload') send({action:'refresh'});
 if(action==='delete'){
  $('#error').textContent='再次点击「确认移除」将移除该配置。上一个版本保存在 studio-backup。';
  b.dataset.act='confirm';b.textContent='确认移除';
 }
 else if(action==='confirm') save(true);
});
document.addEventListener('keydown',e=>{
 if(busy&&(e.ctrlKey||e.metaKey)&&e.key==='s'&&dialog.open){e.preventDefault();return;}
 if((e.ctrlKey||e.metaKey)&&e.key==='s'&&dialog.open){e.preventDefault();$('form').requestSubmit();}
 if(!dialog.open&&e.ctrlKey&&e.key==='f') $('#query')?.focus();
});
