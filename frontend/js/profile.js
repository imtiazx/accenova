'use strict';
// Profile menu (top right of the store and the workspace): the signed-in reviewer, their
// simulated wallet and their recent orders. Orders come from the server's payment records
// (/api/demo/orders), so only payments that really settled through the secure gate appear.
(function(){
  const panel=document.createElement('div');
  panel.id='profile-panel';panel.className='profile-panel';panel.hidden=true;panel.setAttribute('role','dialog');panel.setAttribute('aria-label','Your profile and recent orders');
  document.body.append(panel);
  const buttons=[];
  function makeButton(){
    const button=document.createElement('button');
    button.type='button';button.className='profile-button';button.setAttribute('aria-haspopup','dialog');button.setAttribute('aria-expanded','false');
    button.setAttribute('aria-label','Open profile and recent orders');button.innerHTML='<span class="profile-avatar" aria-hidden="true">?</span><span class="profile-name">Profile</span>';
    button.addEventListener('click',event=>{event.stopPropagation();toggle(button);});
    buttons.push(button);return button;
  }
  document.querySelector('header .header-actions')?.append(makeButton());
  document.getElementById('ws-settings')?.before(makeButton());
  // The sign-out control moves into the menu instead of floating on the page.
  const signOut=document.getElementById('reviewer-sign-out');if(signOut)signOut.hidden=true;

  const when=seconds=>new Date(seconds*1000).toLocaleString('en-IN',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'});
  const title=id=>(typeof byId==='function'&&byId(id))?byId(id).title:id;
  function orderHTML(order){
    const lines=order.items.map(i=>`<li><a href="/product/${encodeURIComponent(i.product_id)}" target="_blank" rel="noopener">${escapeHTML(title(i.product_id))}</a> × ${i.quantity}</li>`).join('');
    return `<li class="order"><div class="order-head"><strong>${money(order.amount_paise/100)}</strong><span>${escapeHTML(when(order.paid_at))}</span></div><ul>${lines}</ul><span class="fine">Receipt ${escapeHTML(order.payment_id)} · simulated INR</span></li>`;
  }
  async function load(){
    panel.innerHTML='<p class="muted">Loading your profile…</p>';
    try{
      const response=await fetch('/api/demo/orders',{headers:demoHeaders});
      if(response.status===401){panel.innerHTML='<p>Sign in as a local reviewer to see your orders.</p>';return;}
      if(!response.ok)throw Error('unavailable');
      const data=await response.json();
      const name=data.username||'Reviewer';
      buttons.forEach(b=>{b.querySelector('.profile-avatar').textContent=name.slice(0,1).toUpperCase();b.querySelector('.profile-name').textContent=name;});
      panel.innerHTML=`<div class="profile-head"><span class="profile-avatar large" aria-hidden="true">${escapeHTML(name.slice(0,1).toUpperCase())}</span><div><strong>${escapeHTML(name)}</strong><span class="fine">Local reviewer account</span></div></div>
        <dl class="profile-wallet"><div><dt>Simulated wallet</dt><dd>${money(data.balance_paise/100)}</dd></div><div><dt>Spent so far</dt><dd>${money(data.spent_paise/100)} of ${money(data.budget_paise/100)}</dd></div></dl>
        <h3>Recent orders</h3>${data.orders.length?`<ul class="orders">${data.orders.map(orderHTML).join('')}</ul>`:'<p class="muted">No orders yet. Paid orders appear here after you approve them.</p>'}
        <button type="button" id="profile-sign-out" class="text-button">Sign out</button>`;
    }catch(_){panel.innerHTML='<p>Your profile could not load. Check that the local server is running.</p>';}
  }
  function place(button){
    const box=button.getBoundingClientRect();
    panel.style.top=`${Math.round(box.bottom+8)}px`;
    panel.style.right=`${Math.max(8,Math.round(innerWidth-box.right))}px`;
  }
  function toggle(button){
    const open=panel.hidden||panel.dataset.owner!==String(buttons.indexOf(button));
    buttons.forEach(b=>b.setAttribute('aria-expanded','false'));
    if(!open){panel.hidden=true;return;}
    panel.dataset.owner=String(buttons.indexOf(button));button.setAttribute('aria-expanded','true');
    place(button);panel.hidden=false;load();
  }
  document.addEventListener('click',event=>{
    if(event.target.closest('#profile-sign-out')){signOut?.click();return;}
    if(!panel.hidden&&!panel.contains(event.target)){panel.hidden=true;buttons.forEach(b=>b.setAttribute('aria-expanded','false'));}
  });
  document.addEventListener('keydown',event=>{if(event.key==='Escape'&&!panel.hidden){panel.hidden=true;buttons.forEach(b=>b.setAttribute('aria-expanded','false'));}});
  // Refresh the name once signed in, and the order list after each settled payment.
  document.addEventListener('accenove:paid',()=>{if(!panel.hidden)load();});
  setTimeout(()=>fetch('/api/demo/orders',{headers:demoHeaders}).then(r=>r.ok?r.json():null).then(data=>{if(!data)return;const name=data.username||'Reviewer';buttons.forEach(b=>{b.querySelector('.profile-avatar').textContent=name.slice(0,1).toUpperCase();b.querySelector('.profile-name').textContent=name;});}).catch(()=>{}),800);
})();
