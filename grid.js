// Keep launch choices separate from the editable Pi configuration.
const grid = {rows:2, cols:2, mode:'pi', directory:'', model:'', groups:[]};
const presets = [[2,2],[1,3],[3,3],[1,2],[2,1],[3,1],[2,3],[3,2],[1,4]];
function miniature(r,c){
 return `<span aria-hidden="true" class="mini" style="grid-template-columns:repeat(${c},1fr)">${'<span></span>'.repeat(r*c)}</span>`;
}
function gridPage(){
 if(!model(grid.model)) grid.model='';
 const sizes=[1,2,3,4];
 const choices=[['',`跟随默认设置${state.default?' · '+display(state.default):''}`],...state.models.map(m=>[m.key,`${m.name} · ${m.provider}`])];
 return `<section class="launch-grid">
  <div class="panel layout-panel"><div class="bar"><h3>分屏布局</h3><span class="badge violet" id="layout-size"></span></div>
   <div class="presets">${presets.map(([r,c])=>`<button data-size="${r}x${c}" title="${r} 行 ${c} 列，共 ${r*c} 格">${miniature(r,c)}${r} × ${c}</button>`).join('')}</div>
   <div class="dimensions"><b>自定义</b>${select('rows','行',sizes,grid.rows)}${select('cols','列',sizes,grid.cols)}</div>
  </div>
  <div class="panel launch-panel"><h3>启动设置</h3>
   <div class="modes"><button data-mode="pi">${icon('grid',16)}Pi 会话</button><button data-mode="shell">普通终端</button></div>
   <div class="dir-row">${field('directory','工作目录',grid.directory,'spellcheck="false" placeholder="~/项目目录"')}${btn('choose','浏览','folder')}</div>
   <div id="grid-model">${select('gridModel','本组模型',choices,grid.model)}</div>
   <p id="grid-note"></p><button class="primary" id="start-grid" data-act="launch"></button>
  </div>
 </section><div class="grid-tips"><span><kbd>Ctrl ⇧ 方向键</kbd> 切换</span><span><kbd>Ctrl ⇧ Enter</kbd> 放大或还原</span><span><kbd>F11</kbd> 全屏</span></div>
 <section id="groups"></section>`;
}
function updateGrid(){
 const {rows,cols,mode}=grid, pi=mode==='pi';
 for(const b of document.querySelectorAll('[data-size]')) b.setAttribute('aria-pressed',b.dataset.size===`${rows}x${cols}`);
 for(const b of document.querySelectorAll('[data-mode]')) b.setAttribute('aria-pressed',b.dataset.mode===mode);
 $('[name=rows]').value=rows; $('[name=cols]').value=cols;
 $('#layout-size').textContent=`${rows} 行 × ${cols} 列`;
 $('#grid-model').hidden=!pi;
 $('#grid-note').textContent=pi?'各会话共用工作目录，独立对话。模型选择仅用于本组。':'各格在所选目录打开系统默认 Shell。';
 $('#start-grid').innerHTML=`${icon('play',17)}启动 ${rows*cols} 个${pi?' Pi 会话':'终端'}`;
}
function gridChanged(items){
 grid.groups=items;
 if(!$('#groups')) return;
 $('#groups').innerHTML=items.length?`<h3>已打开的分屏 · ${items.length}</h3><div class="cards">`+items.map(item=>
  `<button data-act="present:${item.id}" title="${esc(item.folder)}">${mark('grid')}<div class="grow"><b>${esc(item.title)}</b><p>${item.live} / ${item.total} 运行中</p></div>${icon('arrow',16)}</button>`).join('')+'</div>':'';
}
function bindGrid(){
 for(const b of document.querySelectorAll('[data-size]')) b.onclick=()=>{
  [grid.rows,grid.cols]=b.dataset.size.split('x').map(Number); updateGrid();
 };
 for(const b of document.querySelectorAll('[data-mode]')) b.onclick=()=>{grid.mode=b.dataset.mode;updateGrid();};
 for(const key of ['rows','cols']) $(`[name=${key}]`).onchange=e=>{grid[key]=Number(e.target.value);updateGrid();};
 $('[name=directory]').oninput=e=>{grid.directory=e.target.value;};
 $('[name=gridModel]').onchange=e=>{grid.model=e.target.value;};
 updateGrid();gridChanged(grid.groups);
}
function openGrid(){
 if(dialog.open||busy||!state) return;
 page='grid'; render();
}
function gridAction(action,k){
 busy=true;
 if(action==='present') send({action,id:Number(k)});
 else if(action==='choose') send({action,directory:grid.directory});
 else {
  $('#start-grid').disabled=true;
  send({action,layout:`${grid.rows}x${grid.cols}`,directory:grid.directory,mode:grid.mode,model:grid.mode==='pi'?grid.model:''});
 }
}
send({action:'load'});
