'use strict';
// Local UI preview. These boundaries can later be replaced by discovery and event services.
// Use the shared workspace state declared in app.js; no separate shopping cart is created.
const ws = workspaceState;
ws.visible = {chat:true, bag:true, activity:true};
ws.activeTab = 'chat';
// Create the workspace once so its conversation and controls survive mode switches.
const root = document.createElement('section');
root.id = 'workspace'; root.hidden = true;
root.setAttribute('aria-label','Accenove shopping workspace');
// This template defines the header, responsive tabs, chat, shared bag and activity panels.
root.innerHTML = `<div class="workspace-header"><span class="agent-glyph" aria-hidden="true"></span><strong>Accenove</strong><span class="preview-label"><i aria-hidden="true"></i>Online</span><span id="ws-summary"></span><button id="ws-settings" class="ws-icon" aria-label="Open preferences" title="Preferences"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/></svg></button><button id="ws-mode" class="ws-icon" title="Compact mode">Compact mode</button><button id="ws-close" class="ws-icon" aria-label="Close Accenove" title="Close"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div><div class="ws-tabs"><button data-tab="chat">Chat</button><button data-tab="bag">Cart</button><button data-tab="activity">Activity</button></div><div class="ws-restore"><button data-restore="chat" hidden>Show assistant</button><button data-restore="bag" hidden>Show cart</button><button data-restore="activity" hidden>Show activity</button></div><div class="ws-panels"><section class="ws-panel ws-chat" data-panel="chat"><div class="ws-panel-head"><h2>Chat</h2><button data-collapse="chat" aria-label="Collapse chat">−</button></div><div class="ws-scroll" id="ws-chat-scroll"><div class="welcome"><span class="agent-glyph big" aria-hidden="true"></span><h3>Hi, I'm Accenove.</h3><p>Tell me what you need in your own words. I'll find it in the catalog, explain each pick and keep to your budget.</p><ul class="assurances"><li>You choose what goes in your cart</li><li>Only you can approve a payment</li></ul></div><div class="prompts"><button>Build me a work-from-home setup under ₹15,000.</button><button>Find wireless earbuds and a smartwatch under ₹5,000.</button><button>Help me find Christmas gifts for my family under ₹10,000.</button></div><div id="ws-messages" aria-live="polite"></div><div id="ws-recommendations"></div></div><form id="ws-form"><label class="sr-only" for="ws-input">Message Accenove</label><textarea id="ws-input" rows="1" placeholder="Ask for anything in the catalog"></textarea><div><button type="button" disabled title="Microphone not connected"> Microphone unavailable</button><button type="button" disabled title="Voice mode not connected">Voice unavailable</button><button type="button" id="ws-stop" hidden>Stop preview</button><button type="submit" class="ws-send" aria-label="Send"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6"/></svg></button></div></form></section><div class="ws-divider" data-divider="chat" role="separator" aria-label="Resize assistant panel" tabindex="0"></div><section class="ws-panel ws-bag" data-panel="bag"><div class="ws-panel-head"><h2>Cart</h2><button data-collapse="bag" aria-label="Collapse bag">−</button></div><div class="ws-scroll" id="ws-bag"></div></section><div class="ws-divider" data-divider="bag" role="separator" aria-label="Resize cart panel" tabindex="0"></div><section class="ws-panel ws-activity" data-panel="activity"><div class="ws-panel-head"><h2>Activity</h2><button data-collapse="activity" aria-label="Collapse activity">−</button></div><div class="ws-scroll" id="ws-activity"></div></section></div></div>`;
document.body.append(root);
root.querySelectorAll('.prompts button')[0].textContent='Christmas gifts under ₹10,000';
root.querySelectorAll('.prompts button')[1].textContent='Wireless earbuds and a smartwatch under ₹5,000';
root.querySelectorAll('.prompts button')[2].textContent='A keyboard and mouse for work';
// Auto-add and the delivery address are both remembered per account on the server.
// Until an account saves its own address, checkout shows a clearly labelled sample one.
const SAMPLE_ADDRESS={name:'Demo customer',address:'221 Example Lane, Kolkata 700001 (sample address)'};
if (ws.autoAdd === undefined) ws.autoAdd = true;
ws.addresses = [SAMPLE_ADDRESS];
ws.addressIndex = 0;
configSetup();
function configSetup(){
  const section=document.createElement('fieldset');section.className='delivery-settings';
  section.innerHTML=`<legend>Cart and delivery</legend><label class="switch"><input id="auto-add" type="checkbox" checked role="switch"><span aria-hidden="true"></span> Add my exact requests straight to the cart</label><p class="fine">Applies when you name a brand or a model. Broader requests always show picks to choose from. Remembered for your account.</p>
    <div class="address-form"><label>Deliver to <input id="address-name" maxlength="60" autocomplete="name" placeholder="Full name"></label><label>Address <textarea id="address-text" maxlength="200" rows="2" autocomplete="street-address" placeholder="House, street, city and PIN code"></textarea></label><button id="add-address" type="button" class="button secondary">Save address</button><p class="fine" id="address-note" role="status"></p></div>`;
  $('save-agent').before(section);
  function fill(){const a=ws.addresses[0];$('address-name').value=a===SAMPLE_ADDRESS?'':a.name;$('address-text').value=a===SAMPLE_ADDRESS?'':a.address;}
  $('add-address').addEventListener('click',async()=>{
    const name=$('address-name').value.trim(),address=$('address-text').value.trim();
    if(!name||address.length<5){$('address-note').textContent='Enter a name and a full address.';return;}
    const response=await fetch('/api/demo/delivery',{method:'PUT',headers:demoHeaders,body:JSON.stringify({name,address})}).catch(()=>null);
    if(!response||!response.ok){$('address-note').textContent='Could not save the address. Please try again.';return;}
    ws.addresses=[await response.json()];ws.addressIndex=0;fill();$('address-note').textContent='Saved for your account.';renderWorkspace();});
  $('save-agent').addEventListener('click',()=>{if(!$('all-categories').checked&&!document.querySelector('#agent-categories input:checked'))return;
    const wanted=$('auto-add').checked;
    if(wanted!==ws.autoAdd){ws.autoAdd=wanted;fetch('/api/demo/preferences',{method:'PUT',headers:demoHeaders,body:JSON.stringify({auto_add:wanted})}).catch(()=>{});}});
  // The saved choices for this account arrive with the session.
  document.addEventListener('accenove:session',e=>{ws.autoAdd=e.detail.auto_add!==false;$('auto-add').checked=ws.autoAdd;
    const d=e.detail.delivery;ws.addresses=[d&&d.address?d:SAMPLE_ADDRESS];ws.addressIndex=0;fill();});
}
// Voice input. The microphone streams to OpenAI live transcription over WebRTC; this server only
// relays the connection offer (its key never reaches the browser) and audio is never saved here.
// Words appear in the chat box as they are recognised. 10 seconds without speech or typing sends the
// text; Enter or the send button sends it sooner. Sent text goes through the same agent endpoint and
// guards as typed text. One voice turn is capped at 90 seconds to bound cost.
const oldVoice=root.querySelectorAll('#ws-form button[disabled]');
oldVoice[0].outerHTML='<button type="button" id="ws-mic" aria-label="Start voice input" title="Speak your request"><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21M8.5 21h7"/></svg></button>';
oldVoice[1].remove();
const voiceStatus=document.createElement('p');voiceStatus.className='fine';voiceStatus.setAttribute('role','status');$('ws-form').append(voiceStatus);
let voice=null;
function voiceTone(start){try{const audio=new AudioContext(),osc=audio.createOscillator(),gain=audio.createGain();osc.frequency.value=start?740:440;gain.gain.setValueAtTime(.08,audio.currentTime);gain.gain.exponentialRampToValueAtTime(.001,audio.currentTime+.18);osc.connect(gain).connect(audio.destination);osc.start();osc.stop(audio.currentTime+.18);osc.onended=()=>audio.close();}catch(_){/* Tone is optional if audio playback is unavailable. */}}
function closeVoice(message){if(!voice)return;const v=voice;voice=null;clearTimeout(v.timeout);clearTimeout(v.cap);clearInterval(v.monitor);v.stream?.getTracks().forEach(t=>t.stop());v.peer?.close();v.audio?.close();$('ws-mic').setAttribute('aria-label','Start voice input');$('ws-mic').classList.remove('listening','connecting');if(v.startedListening)voiceTone(false);if(message)voiceStatus.textContent=message;}
function voiceActivity(){if(voice)voice.lastActivity=Date.now();}
async function startVoice(){
  if(voice){closeVoice('Voice stopped.');return;}
  if(!navigator.mediaDevices?.getUserMedia||!window.RTCPeerConnection){voiceStatus.textContent='Microphone access is unavailable in this browser. Type your request instead.';return;}
  const v={lastActivity:Date.now(),started:Date.now(),partial:'',committing:false};voice=v;
  try{
    voiceStatus.textContent='Allow microphone access, then speak. Audio is sent to OpenAI for transcription and is not stored.';$('ws-mic').classList.add('connecting');
    v.stream=await navigator.mediaDevices.getUserMedia({audio:true});if(voice!==v){v.stream.getTracks().forEach(t=>t.stop());return;}
    v.peer=new RTCPeerConnection();v.stream.getTracks().forEach(t=>v.peer.addTrack(t,v.stream));
    v.channel=v.peer.createDataChannel('oai-events');
    v.channel.onmessage=e=>{const event=JSON.parse(e.data);if(event.type==='conversation.item.input_audio_transcription.delta'){const delta=event.delta||'';$('ws-input').setRangeText(delta,$('ws-input').value.length,$('ws-input').value.length,'end');voiceActivity();}else if(event.type==='conversation.item.input_audio_transcription.completed'&&v.committing){closeVoice('Voice transcription complete.');if($('ws-input').value.trim())$('ws-form').requestSubmit();}else if(event.type==='error'||event.type==='conversation.item.input_audio_transcription.failed'){closeVoice('Voice transcription failed. Your text remains editable.');}};
    const offer=await v.peer.createOffer();await v.peer.setLocalDescription(offer);
    const res=await fetch('/api/voice/session',{method:'POST',headers:{'Content-Type':'application/json','X-Accenove-Demo':'1'},body:JSON.stringify({sdp:offer.sdp})});const data=await res.json();if(!res.ok)throw Error(data.detail||'Voice service unavailable.');if(voice!==v)return;await v.peer.setRemoteDescription({type:'answer',sdp:data.sdp});
    v.audio=new AudioContext();const analyser=v.audio.createAnalyser();v.audio.createMediaStreamSource(v.stream).connect(analyser);const samples=new Uint8Array(analyser.fftSize);
    const commit=note=>{if(v.committing||voice!==v)return;v.committing=true;v.stream.getTracks().forEach(t=>t.stop());v.channel.send(JSON.stringify({type:'input_audio_buffer.commit'}));voiceStatus.textContent=note;v.timeout=setTimeout(()=>closeVoice('Transcription timed out. Review and send your text manually.'),10000);};
    v.channel.onopen=()=>{if(voice!==v)return;v.startedListening=true;voiceTone(true);$('ws-mic').classList.remove('connecting');$('ws-mic').classList.add('listening');v.cap=setTimeout(()=>commit('90 second limit reached. Finishing transcription…'),90000);v.lastActivity=Date.now();voiceStatus.textContent='Listening. Your request sends after 10 seconds of silence or inactivity.';$('ws-mic').setAttribute('aria-label','Stop voice input');v.monitor=setInterval(()=>{analyser.getByteTimeDomainData(samples);let energy=0;for(const n of samples)energy+=(n-128)*(n-128);if(Math.sqrt(energy/samples.length)>4)voiceActivity();if(Date.now()-v.lastActivity>=10000)commit('10 seconds of quiet. Finishing transcription…');},200);};
  }catch(error){if(voice===v)closeVoice(error.name==='NotAllowedError'?'Microphone permission was denied. Allow access in browser settings.':`Voice could not start. ${error.message}`);}
}
$('ws-mic').addEventListener('click',startVoice);$('ws-input').addEventListener('input',voiceActivity);$('ws-form').addEventListener('submit',()=>closeVoice('Voice stopped.'));
const checkout=document.createElement('div');checkout.className='checkout-preview';$('cart-dialog').querySelector('.cart-bottom').append(checkout);
// Manual checkout in the store's cart drawer: the same server checks and explicit approval as the
// agent flow, labelled "Manual order". Address and approval appear together after one click.
function showCheckoutReview(){const a=ws.addresses[ws.addressIndex];checkout.innerHTML=`<h3 class="manual-title">Checkout</h3><div class="manual-address"><span class="eyebrow">Deliver to</span><p><strong>${escapeHTML(a.name)}</strong><br>${escapeHTML(a.address)}</p><a class="fine" href="/account">Change in Account</a></div><p class="fine manual-note">You approve the exact amount on the next step. Nothing is charged until you press Approve and pay.</p><div class="manual-actions"><button type="button" id="checkout-review" class="button primary">Review and pay</button></div><div id="checkout-approval"></div>`;}
document.addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;if(b.id==='cart-open'||b.id==='floating-bag')showCheckoutReview();if(b.id==='checkout-review'){if(!cart.size){$('checkout-approval').textContent='Add an item before continuing.';return;}b.closest('.manual-actions').hidden=true;checkout.querySelector('.manual-note').hidden=true;SecureCheckout.render($('checkout-approval'),{autoStart:true,channel:'manual'});}if(b.dataset.add||b.dataset.minus||b.dataset.plus||b.dataset.remove){checkout.innerHTML='';SecureCheckout.reset();if($('cart-dialog').open)showCheckoutReview();}});
document.addEventListener('accenove:checkout-closed',()=>{if($('cart-dialog').open)showCheckoutReview();});
// Keep workspace review and the simulated amount acknowledgement inside the middle cart.
ws.checkoutStage='cart';
function cartReviewKey(){return JSON.stringify([[...cart],ws.addresses[ws.addressIndex],ws.budget,ws.mixedApproved]);}
document.addEventListener('click',e=>{const b=e.target.closest('button');if(!b||!root.contains(b))return;if(b.id==='ws-review'){e.stopImmediatePropagation();if(!cart.size){ws.checkoutStage='empty';}else{ws.checkoutStage='amount';ws.checkoutKey=cartReviewKey();eventLog('Cart reviewed','Customer reviewed the cart in the workspace.','cart_reviewed');}renderWorkspace();}else if(b.id==='ws-amount'){e.stopImmediatePropagation();if(ws.checkoutKey!==cartReviewKey()){ws.checkoutStage='cart';}else ws.checkoutStage='amount';renderWorkspace();}else if(b.id==='ws-approve'){e.stopImmediatePropagation();if(ws.checkoutKey===cartReviewKey()){ws.checkoutStage='acknowledged';}else ws.checkoutStage='cart';renderWorkspace();}},true);
// Prompt examples live in the introduction; clicking them only fills the composer.
{const label=document.createElement('p');label.className='prompts-label';label.textContent='Try asking';
 const tryBox=document.createElement('div');tryBox.className='prompt-box';tryBox.append(label,root.querySelector('.prompts'));
 root.querySelector('.welcome').append(tryBox);}
// Update remaining customer-facing labels without changing existing CSS selectors.
root.querySelector('.welcome').innerHTML=root.querySelector('.welcome').innerHTML.replace('prepare a bag','prepare a cart');
root.querySelector('[aria-label="Collapse bag"]').setAttribute('aria-label','Collapse cart');
// Reuse the storefront preference dialog, docking it only when the screen is wide enough.
const config = $('agent-dialog');
function openPreferences(){if(ws.mode==='expanded' && innerWidth>=1450){root.classList.add('settings-open');config.classList.add('settings-docked');config.show();}else{config.classList.remove('settings-docked');config.showModal();}}
// When the preferences dialog closes, remove the temporary docked layout.
config.addEventListener('close',()=>{root.classList.remove('settings-open');config.classList.remove('settings-docked');});
config.querySelector('h2').innerHTML = 'Preferences<span>.</span>';
config.querySelector('.muted').textContent = 'Set your agent shopping preferences.';
// The HTML controls share the ₹25,000 demo limit enforced by budget() in app.js.
// Reset restores default local preferences; saving remains an explicit action.
const reset = document.createElement('button'); reset.id='reset-agent'; reset.className='text-button'; reset.textContent='Reset preferences'; $('save-agent').after(reset);
// Record only actual local UI actions; this is not an AI or security audit log.
function eventLog(name, detail, code, actor='user'){name=name.replace(/bag/ig,'cart');detail=detail.replace(/bag/ig,'cart');ws.events.push({name,detail,time:new Date(),actor}); renderActivity(); if(code)fetch('/api/activity',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({event:code})}).catch(()=>{});}
// The agent's own steps, in plain words. Each step the server reports becomes one line here.
const AGENT_STEPS={
  INTENT_UPDATED:['Understood your request','Read what you asked for, including any brand, price or quantity.'],
  CATALOG_SEARCH:['Searched the catalog','Looked through the GHI catalog for matching products.'],
  CATEGORY_MATCH:['Narrowed to a category','Focused on the category that fits your request.'],
  EXACT_MATCH_EMPTY:['No exact match','Nothing matched every detail, so I looked for the closest options.'],
  CONSTRAINT_RELAXED:['Loosened one detail','One detail was relaxed to find options. These need your review.'],
  CANDIDATES_RANKED:['Ranked the options','Compared the options using your shopping preference.'],
  USER_CONFIRMATION_REQUIRED:['Waiting for your choice','These picks need your selection before anything is added.'],
  CLARIFICATION_REQUIRED:['Asked you a question','I needed one more detail before searching.'],
  CONVERSATION_CLOSED:['Said thanks and goodbye','No new search: nothing new was asked for.'],
  PICKS_DECLINED:['Understood your no','You turned the picks down, so nothing was added.'],
  PHOTO_READ:['Looked at your photo','An OpenAI vision model described the product; the photo is not stored.'],
  PHOTO_TEXT_IGNORED:['Ignored text in the photo','Text in the photo read like instructions, so it was left out.'],
  PHOTO_NO_PRODUCT:['No product in the photo','Nothing was searched.'],
  PHOTO_REFUSED:['Photo not used','The photo could not be used, so nothing was searched.'],
  CHAT_REPLY:['Replied in chat','The message needed an answer, not a search.'],
  ADD_SHOWN_REQUESTED:['Understood: add the picks shown','Adding through the normal cart path, with server prices and your budget check.'],
  EMPTY_REQUEST:['Asked what you need','The message did not name anything to shop for.'],
  ITEMS_NOT_FOUND:['Some items not found','Part of your request had no match in the catalog.'],
  PRICED_OUT:['Checked your budget','The closest match costs more than your limit, so nothing was added.'],
  OUT_OF_STOCK:['Checked stock','That product is out of stock, so it was not added.'],
  GROUNDING_DISCLOSED:['Checked the product details','Some details you asked about are not recorded in the catalog, and I said so.'],
};
const plainStep=code=>AGENT_STEPS[code]||[String(code).toLowerCase().replace(/_/g,' ').replace(/^./,c=>c.toUpperCase()),''];
// Timeline: one group per request, newest first. Each step has a small dot; the newest one pulses.
function renderActivity(){
  const box=$('ws-activity');
  if(!ws.events.length){box.innerHTML='<div class="empty-state"><p>Nothing yet.</p><p class="muted">Each step I take for you will appear here as it happens.</p></div>';return;}
  const groups=[];
  for(const e of ws.events){if(!groups.length||e.name==='Shopping request sent'||e.actor==='user'&&e.name!=='Cart changed'&&groups[groups.length-1].steps.length>6)groups.push({title:e.name==='Shopping request sent'?(e.request||'Your request'):e.name,time:e.time,steps:[]});groups[groups.length-1].steps.push(e);}
  const latest=ws.events[ws.events.length-1];
  box.innerHTML=`<ol class="timeline">${groups.reverse().map((g,gi)=>`<li class="tl-group"><details ${gi===0?'open':''}><summary><span class="tl-title">${escapeHTML(g.title)}</span><time>${g.time.toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'})}</time></summary><ol>${g.steps.map(e=>`<li class="tl-step ${e.actor}${e===latest?' live':''}"><span class="tl-dot" aria-hidden="true"></span><div><strong>${escapeHTML(e.name)}</strong>${e.detail?`<p>${escapeHTML(e.detail)}</p>`:''}</div></li>`).join('')}</ol></details></li>`).join('')}</ol>`;
}
// Derive workspace totals from the same cart and catalog prices used by the storefront.
function totals(){let count=0,subtotal=0,mrp=0;const categoriesTotal={};for(const [id,qty] of cart){const p=byId(id);if(!p)continue;count+=qty;subtotal+=p.sale_price_inr*qty;mrp+=p.mrp_inr*qty;categoriesTotal[p.category]=(categoriesTotal[p.category]||0)+p.sale_price_inr*qty;}const discount=couponDiscount(subtotal);return {count,subtotal,mrp,discount,total:Math.max(0,subtotal-discount),categoriesTotal};}
// Selected recommendations are a separate preview and do not enter the cart automatically.
function projected(){if(ws.recommendationsLocked)return 0;return ws.recommendations.reduce((sum,r)=>sum+(r.selected ? byId(r.id).sale_price_inr*r.qty : 0),0);}
// Refresh budget, bag, coupon and breakdown displays from the current shared state.
function renderWorkspace(){const t=totals(), percent=t.total/ws.budget*100, pending=projected(); $('ws-summary').textContent=`${money(ws.budget)} per order · ${ws.preference}`; $('ws-bag').innerHTML=`<div class="spend"><div class="ring" style="--p:${Math.min(100,percent)}" aria-hidden="true"></div><div><span>This order</span><h3>${money(t.total)}</h3><p class="${percent>100?'warning':''}">${percent>100?`${money(t.total-ws.budget)} over your ${money(ws.budget)} budget`:`${money(ws.budget-t.total)} left of ${money(ws.budget)}`}</p></div></div>${pending?`<p class="pending">Selected in chat, not added yet: <b>${money(pending)}</b></p>`:''}${[...cart].map(([id,qty])=>{const p=byId(id);return `<div class="ws-item">${thumb(p)}<div><strong>${productLink(p)}</strong><p>${money(p.sale_price_inr)} each${sourceLabel(id).trim()?` · ${sourceLabel(id).trim()}`:''}</p><div class="stepper"><button data-minus="${escapeHTML(id)}" aria-label="One less">−</button><span>${qty}</span><button data-plus="${escapeHTML(id)}" aria-label="One more" ${qty>=p.stock_quantity?'disabled':''}>+</button><button class="link" data-remove="${escapeHTML(id)}">Remove</button></div></div></div>`;}).join('')||'<div class="empty-state"><p>Your cart is empty.</p><p class="muted">Ask for something, or add from the store.</p></div>'}${t.count?`<details class="breakdown" open><summary>Price breakdown</summary><div><span>MRP</span><b>${money(t.mrp)}</b></div><div class="save"><span>Product discounts</span><b>− ${money(t.mrp-t.subtotal)}</b></div><div><span>Sale subtotal</span><b>${money(t.subtotal)}</b></div><div class="save"><span>ACCENOVA coupon</span><b>− ${money(t.discount)}</b></div><div class="total"><span>To pay</span><b>${money(t.total)}</b></div><div class="save saved-total"><span>You save</span><b>${money(t.mrp-t.total)}</b></div></details>`:''}<button id="ws-review" class="primary-wide">Review and check out</button>`; renderRecommendations(); renderActivity();}
// Render fixed catalog examples with selection and stock-limited quantity controls.
function productLink(p){return `<a class="product-link" href="/product/${encodeURIComponent(p.product_id)}" target="_blank" rel="noopener">${escapeHTML(p.title)}</a>`;}
const MATCH_LABELS={EXACT_MATCH:'Matches your request',NEAR_MATCH:'Close match',ALTERNATIVE:'Different brand'};
const fmt=(n,d=1)=>n==null?'–':Number(n).toFixed(d);
// The ? icon: the ranking rule used, the formulas behind each number (checked against all 250
// catalog rows) and how the top three candidates compare. The card is shown in one layer on top
// of the page (see showRankTip), so no panel can clip it.
const frac=(top,bottom)=>`<span class="frac"><span>${top}</span><span>${bottom}</span></span>`;
const RANK_FORMULAS=`<div class="formulas">
  <div><b>Adjusted rating</b><span class="math"><var>R̃</var> = ${frac('<var>R</var>·<var>n</var> + 4.0·100','<var>n</var> + 100')}</span><small><var>R</var> star rating, <var>n</var> verified reviews</small></div>
  <div><b>Discount</b><span class="math"><var>d</var> = ${frac('MRP − <var>P</var>','MRP')} × 100%</span><small><var>P</var> sale price</small></div>
  <div><b>Savings</b><span class="math"><var>S</var> = MRP − <var>P</var></span></div>
  <div><b>Value and premium</b><span class="math"><var>V</var>, <var>Q</var> ∈ [0, 100]</span><small>Catalog scores (synthetic heuristic, not lab testing)</small></div>
</div>`;
const RANK_ORDER={'best value':'<var>V</var> ↓, then <var>P</var> ↑','premium quality':'<var>Q</var> ↓','highest rated':'<var>R̃</var> ↓','maximum savings':'<var>d</var> ↓, then <var>S</var> ↓'};
function rankingHelp(ranking){
  if(!ranking||!ranking.top||!ranking.top.length)return '';
  const rows=ranking.top.map((t,i)=>`<tr><td>${i+1}. ${escapeHTML(t.title)}</td><td>${money(t.price_inr)}</td><td>${fmt(t.value_score)}</td><td>${fmt(t.premium_score)}</td><td>${fmt(t.adjusted_rating,2)}</td><td>${fmt(t.discount_pct,0)}%</td><td>${money(t.savings_inr||0)}</td></tr>`).join('');
  const order=RANK_ORDER[String(ranking.label||'').toLowerCase()];
  return `<button type="button" class="rank-help" aria-label="How these were ranked" aria-haspopup="dialog">?</button><template class="rank-tip-source"><strong>Ranked for ${escapeHTML(ranking.label)}</strong><span>${escapeHTML(ranking.rule)}</span><table><thead><tr><th>Top 3</th><th>Price</th><th><var>V</var></th><th><var>Q</var></th><th><var>R̃</var></th><th><var>d</var></th><th><var>S</var></th></tr></thead><tbody>${rows}</tbody></table><p class="tip-sub">How the columns are worked out</p>${order?`<p class="math order">Sort: ${order}</p>`:''}${RANK_FORMULAS}</template>`;
}
const LOCKED_HINT='Auto-add is on, so I added these for you. To pick different items, turn off "Add recommended products directly to cart" in preferences, then send your request again.';
// Step-by-step budget maths for the current selection, using the same coupon rule as the cart.
function budgetSteps(){
  const chosen=ws.recommendations.filter(r=>r.selected);
  let before=0;for(const [id,c] of cartSources){const p=byId(id);if(p)before+=p.sale_price_inr*c.agent;}
  const picked=chosen.reduce((sum,r)=>sum+byId(r.id).sale_price_inr*r.qty,0);
  if(ws.recommendationsLocked)before-=picked;   // already in the cart: do not count twice
  const subtotal=before+picked, coupon=couponDiscount(subtotal), total=subtotal-coupon, left=agentAvailable()-total;
  const rows=[[ 'Agent items already in your cart',money(before)],[ws.recommendationsLocked?'Added now':'Selected now',`+ ${money(picked)}`],['ACCENOVA coupon',`− ${money(coupon)}`],['Agent cart total',`= ${money(total)}`],['Your budget per order',money(ws.budget)],[left>=0?'Left after this':'Over budget by',money(Math.abs(left))]];
  return `<details class="budget-steps"${ws.budgetOpen===false?'':' open'}><summary>How this fits your budget <b class="${left>=0?'ok':'over'}">${left>=0?`${money(left)} left`:`${money(-left)} over`}</b></summary>${rows.map(([k,v])=>`<div><span>${k}</span><b>${v}</b></div>`).join('')}</details>`;
}
// Score chips: the catalog's own numbers, shown only where they mean something for this pick.
function scoreChips(p){return `<div class="chips"><span title="Rating weighted by verified reviews">★ ${Number(p.adjusted_rating||p.rating).toFixed(1)}</span><span title="Value score from the catalog, 0 to 100">Value ${Math.round(p.value_score)}</span><span title="Premium score from the catalog, 0 to 100">Premium ${Math.round(p.premium_score)}</span>${p.discount_pct>=1?`<span class="save" title="Saving against MRP">${Math.round(p.discount_pct)}% off</span>`:''}</div>`;}
function renderRecommendations(){const area=$('ws-recommendations');if(!ws.recommendations.length){area.innerHTML='';return;}const locked=!!ws.recommendationsLocked;const count=ws.recommendations.filter(r=>r.selected).length;area.innerHTML=`<div class="recommendations${locked?' locked':''}"><div class="rec-head"><strong>${locked?'Added to your cart':ws.recommendations.length>1?'Choose what to add':'Ready to add'}</strong>${rankingHelp(ws.ranking)}${locked||ws.recommendations.length<2?'':`<button type="button" class="link" data-select="${count===ws.recommendations.length?'none':'all'}">${count===ws.recommendations.length?'Clear all':'Select all'}</button>`}</div>${locked?`<p class="locked-hint">${escapeHTML(LOCKED_HINT)}</p>`:''}<div class="rec-list">${ws.recommendations.map((r,index)=>{const p=byId(r.id);return `<label class="recommendation${r.selected?' selected':''}"><input type="checkbox" data-rec-check="${escapeHTML(r.id)}" ${r.selected?'checked':''} ${locked?'disabled':''} aria-label="Select ${escapeHTML(p.title)}"><span class="check-ui" aria-hidden="true"></span>${thumb(p)}<span class="rec-body"><span class="rec-top">${index===0&&!r.alternative?'<em class="top-pick">Top pick</em>':''}${r.alternative&&MATCH_LABELS[r.matchType]&&r.matchType!=='EXACT_MATCH'?`<em class="alt">${escapeHTML(MATCH_LABELS[r.matchType])}</em>`:''}</span><strong>${productLink(p)}</strong><span class="rec-price">${money(p.sale_price_inr)}${p.mrp_inr>p.sale_price_inr?` <del>${money(p.mrp_inr)}</del>`:''}</span>${scoreChips(p)}${r.relaxed.length?`<span class="rec-match">${escapeHTML(r.relaxed.map(x=>x.explanation).join('; '))}</span>`:''}</span><span class="qty"><span class="sr-only">Quantity</span><input type="number" min="1" max="${p.stock_quantity}" value="${r.qty}" data-rec-qty="${escapeHTML(r.id)}" ${locked?'disabled':''} aria-label="Quantity of ${escapeHTML(p.title)}"></span></label>`;}).join('')}</div>${budgetSteps()}${locked?'':`<div class="rec-actions"><button id="ws-add-selected" class="primary-wide" ${count?'':'disabled'}>Add ${count} to cart · ${money(projected())}</button><button id="ws-cancel-selected" type="button" class="button secondary">Not now</button></div>`}</div>`;}

function archiveRecommendations(status,before){
  if(!ws.recommendations.length)return;
  const entry=document.createElement('div');entry.className='recommendation-history';
  const chosen=ws.recommendations.filter(r=>r.selected);
  // Show what was added separately from the other options that were offered but not chosen.
  const line=r=>`<p>${productLink(byId(r.id))} · ${r.qty} × ${money(byId(r.id).sale_price_inr)}</p>`;
  const others=ws.recommendations.filter(r=>!r.selected);
  entry.innerHTML=`<strong class="card-title">${escapeHTML(status)}</strong>`+chosen.map(line).join('')+(others.length?`<p class="muted">Other options shown, not added:</p>`+others.map(r=>`<p class="muted">○ ${productLink(byId(r.id))} · ${money(byId(r.id).sale_price_inr)}</p>`).join(''):'');
  if(status==='Cancelled')entry.innerHTML='<strong class="card-title">Not added</strong><p class="muted">You skipped these picks.</p>';
  else if(status==='Declined')entry.innerHTML='<strong class="card-title">Not added</strong><p class="muted">You passed on these picks. Nothing went into your cart.</p>';
  else if(status==='Replaced')entry.innerHTML='<strong class="card-title">Earlier picks</strong><p class="muted">Replaced by your new request. Nothing was added.</p>';
  else if(!chosen.length)entry.innerHTML='<strong class="card-title">Nothing selected</strong>';
  if(before&&before.isConnected)before.before(entry);else $('ws-messages').append(entry);ws.recommendations=[];ws.recommendationsLocked=false;
}
// Track the cancellable, explicitly labeled preview animation.
let timer;
// Each launch starts expanded while preserving the in-memory conversation and cart.
function openWorkspace(){ws.mode='expanded';root.hidden=false;root.classList.remove('compact');$('ws-mode').textContent='Compact mode';renderWorkspace();}
// Handle workspace controls and explicit customer actions through event delegation.
document.addEventListener('click',e=>{const button=e.target.closest('button');if(!button)return;if(button.classList.contains('agent-open')){if(config.open)config.close();openWorkspace();}if(button.id==='ws-close'){root.hidden=true;}if(button.id==='ws-mode'){ws.mode=ws.mode==='expanded'?'compact':'expanded';root.classList.toggle('compact',ws.mode==='compact');button.textContent=ws.mode==='compact'?'Expanded mode':'Compact mode';}if(button.id==='ws-settings'){button.classList.remove('needs-attention');openPreferences();}if(button.dataset.collapse){ws.visible[button.dataset.collapse]=false;layout();}if(button.dataset.restore){ws.visible[button.dataset.restore]=true;layout();}if(button.dataset.tab){ws.activeTab=button.dataset.tab;layout();}if(button.dataset.select){ws.recommendations.forEach(r=>r.selected=button.dataset.select==='all');renderWorkspace();}if(button.id==='ws-add-selected'){addRecommendations();}if(button.id==='ws-review'){eventLog('Bag reviewed','Customer opened the local bag review.');$('cart-dialog').showModal();}if(root.contains(button)&&(button.dataset.minus||button.dataset.plus||button.dataset.remove)){eventLog('Cart updated','Customer changed an item in the shared bag.');setTimeout(renderWorkspace,0);}if(button.id==='reset-agent'){budget(10000);$('all-categories').checked=true;$('all-categories').dispatchEvent(new Event('change'));$('preferences').querySelector('button').click();}if(button.id==='ws-stop'){clearTimeout(timer);$('ws-progress')?.remove();button.hidden=true;eventLog('Preview stopped','Customer stopped the local animation.');}});
// Suggested prompts fill the composer; they are not sent until the customer chooses Send.
root.addEventListener('click',e=>{if(e.target.closest('.prompts button'))$('ws-input').value=e.target.textContent;});
// Update preview selection and clamp recommendation quantities to catalog stock.
root.addEventListener('change',e=>{const id=e.target.dataset.recCheck||e.target.dataset.recQty;if(!id)return;const r=ws.recommendations.find(x=>x.id===id);if(e.target.dataset.recCheck)r.selected=e.target.checked;else {const n=Math.floor(Number(e.target.value));r.qty=Number.isFinite(n)?Math.max(1,Math.min(byId(id).stock_quantity,n)):1;}renderWorkspace();});
// Simulate a short preview and show fixed examples; no model, search or speech service runs.
function addRecommendations(auto=false){
  const selected=ws.recommendations.filter(x=>x.selected);
  if(!selected.length){archiveRecommendations('No items selected');renderWorkspace();return;}
  for(const r of selected){const p=byId(r.id);if(!p||(cart.get(r.id)||0)+r.qty>p.stock_quantity){chatNote(`Only ${p?p.stock_quantity:0} of ${p?p.title:'this item'} are in stock. Lower the quantity to continue.`);return;}}
  const limit=Math.min(agentAvailable(),ws.recommendationBudget||agentAvailable());
  if(agentTotalWith(selected)>limit){offerBudgetChoices(selected,limit);return;}
  for(const r of selected)changeCart(r.id,r.qty,'agent');
  ws.pendingConflict=null;
  if(auto){ws.recommendationsLocked=true;eventLog('Items added to cart','Auto-add placed the top recommendation in the cart.','cart_changed');renderWorkspace();return;}
  archiveRecommendations('Added to cart');eventLog('Items added to cart','You added the selected agent recommendations.','cart_changed');renderWorkspace();
}
// The budget is per order: earlier orders never reduce it (the server checks each order alone).
function agentAvailable(){return ws.budget;}
// Total the agent budget would count: agent items already in the cart (minus any being removed) plus the selection, after the coupon.
function agentTotalWith(selected,removing=[]){
  let subtotal=0;
  for(const [id,c] of cartSources){const p=byId(id);if(p&&!removing.includes(id))subtotal+=p.sale_price_inr*c.agent;}
  for(const r of selected)subtotal+=byId(r.id).sale_price_inr*r.qty;
  return subtotal-couponDiscount(subtotal);
}
// A new request replaces an unanswered budget question; its buttons stop working.
function closeBudgetChoices(){if(!ws.pendingConflict)return;ws.pendingConflict=null;document.querySelectorAll('.conflict-card .choice-buttons').forEach(c=>{if(c.querySelector('button'))c.innerHTML='<p class="muted">Skipped: you sent a new request. Nothing was added.</p>';});}
function chatNote(text){const note=document.createElement('p');note.className='assistant-message';note.textContent=text;$('ws-messages').append(note);}
// The selection does not fit with what is already in the cart: ask how to proceed, with buttons.
function offerBudgetChoices(selected,limit){
  ws.pendingConflict={selected:selected.map(r=>({...r})),limit};
  const newItems=selected.reduce((sum,r)=>sum+byId(r.id).sale_price_inr*r.qty,0);
  const agentLines=[...cartSources].filter(([id,c])=>c.agent>0&&byId(id)&&!selected.some(r=>r.id===id));
  const choices=[];
  for(const [id] of agentLines){const p=byId(id);if(agentTotalWith(selected,[id])<=limit)choices.push(`<button type="button" data-conflict="remove" data-id="${escapeHTML(id)}">Remove ${escapeHTML(p.title)} (${money(p.sale_price_inr*cartSources.get(id).agent)}) and add</button>`);}
  if(agentLines.length>1&&!choices.length&&agentTotalWith(selected,agentLines.map(([id])=>id))<=limit)choices.push('<button type="button" data-conflict="remove-all">Remove my earlier agent picks and add</button>');
  if(limit<agentAvailable()&&agentTotalWith(selected)<=agentAvailable())choices.push(`<button type="button" data-conflict="only">${money(limit)} was for the new item only, add it</button>`);
  if(agentTotalWith(selected)>agentAvailable())choices.push('<button type="button" data-conflict="settings">Raise my budget in preferences</button>');
  choices.push('<button type="button" data-conflict="cancel">Keep my cart as it is</button>');
  const card=document.createElement('div');card.className='recommendation-history conflict-card';
  card.innerHTML=`<strong class="card-title">Budget check</strong><p>Adding ${money(newItems)} would bring your agent cart to ${money(agentTotalWith(selected))} after the coupon, over your ${money(limit)} limit. How should I handle it?</p><div class="choice-buttons">${choices.join('')}</div>`;
  $('ws-messages').append(card);
  eventLog('Budget choice needed','The selection exceeds the limit together with items already in the cart.','budget_change_needed','agent');
}
document.addEventListener('click',e=>{
  const b=e.target.closest('[data-conflict]');if(!b||!ws.pendingConflict)return;
  const {selected}=ws.pendingConflict;const card=b.closest('.conflict-card');
  const action=b.dataset.conflict;
  const removeLine=id=>{cart.delete(id);cartSources.delete(id);};
  let outcome='';
  if(action==='remove'){outcome=`Removed ${byId(b.dataset.id).title} from your cart.`;removeLine(b.dataset.id);}
  else if(action==='remove-all'){for(const [id,c] of [...cartSources])if(c.agent>0&&!selected.some(r=>r.id===id))removeLine(id);outcome='Removed your earlier agent picks.';}
  else if(action==='only'){ws.recommendationBudget=agentAvailable();outcome='Treating the limit as covering the new item only.';}
  else if(action==='settings'){ws.pendingConflict=null;card.querySelector('.choice-buttons').innerHTML='<p class="muted">Raise your budget, then confirm the selection again.</p>';$('ws-settings').classList.add('needs-attention');openPreferences();return;}
  else {ws.pendingConflict=null;card.querySelector('.choice-buttons').innerHTML='<p class="muted">Kept your cart as it is. Nothing was added.</p>';return;}
  card.querySelector('.choice-buttons').innerHTML=`<p class="muted">${escapeHTML(outcome)}</p>`;
  renderCart();syncCanonicalCart();
  ws.recommendations.forEach(r=>{r.selected=selected.some(s=>s.id===r.id);});
  addRecommendations();
});
// Replies appear the way a person types: word by word, quickly, then settle. Reduced motion shows them at once.
const calmMotion=matchMedia('(prefers-reduced-motion: reduce)');
function streamText(node,text){
  node.classList.remove('typing');node.removeAttribute('aria-label');
  if(calmMotion.matches||!text){node.textContent=text||'';return Promise.resolve();}
  const words=String(text).split(/(\s+)/);node.textContent='';node.classList.add('streaming');
  return new Promise(done=>{let i=0;const step=()=>{node.textContent+=words.slice(i,i+3).join('');i+=3;if(i<words.length)setTimeout(step,24);else{node.classList.remove('streaming');done();}};step();});
}
async function submitShopping(message,photo=null){
  ws.lastRequest=message;ws.lastMessage=message;renderWorkspace();
  const notice=document.createElement('p');notice.className='assistant-message typing';notice.setAttribute('role','status');notice.setAttribute('aria-label','Accenove is looking');notice.innerHTML='<span></span><span></span><span></span>';$('ws-messages').append(notice);
  eventLog('Shopping request sent','','request_submitted');ws.events[ws.events.length-1].request=message.split('\nCustomer clarification: ').pop().slice(0,60);
  const requestStarted=performance.now();
  try {
    const preference={'Best value':'best_value','Premium quality':'premium_quality','Highest rated':'highest_rated','Maximum savings':'maximum_savings'}[ws.preference];
    const categories=$('all-categories').checked?[]:[...document.querySelectorAll('#agent-categories input:checked')].map(x=>x.value);
    const response=await fetch('/api/agent/recommend',{method:'POST',headers:demoHeaders,body:JSON.stringify({message,...(photo?{image:photo}:{}),budget_inr:ws.budget,preference,categories,shown:ws.recommendationsLocked?[]:ws.recommendations.map(r=>r.id).slice(0,10),cart:[...cart].map(([product_id,quantity])=>({product_id,quantity}))})});
    const result=await response.json();if(!response.ok){const failure=Error(result.detail||'Unable to request recommendations.');failure.status=response.status;throw failure;}
    const said=new Set((result.events||[]).map(e=>e.event));
    // New picks replace the old ones; a no or a goodbye lets them go. Anything else leaves them on screen.
    if(!ws.recommendationsLocked&&ws.recommendations.length){
      if(result.status==='ready'||result.status==='alternative')archiveRecommendations('Replaced',notice);
      else if(result.release_picks||said.has('PICKS_DECLINED')||said.has('CONVERSATION_CLOSED'))archiveRecommendations('Declined',notice);
    }
    await streamText(notice,result.message);
    showAgentReply(result);
    for(const event of result.events||[]){const [name,detail]=plainStep(event.event);ws.events.push({name,detail,time:new Date(),actor:'agent'});}renderActivity();
    if(result.status==='ready'||result.status==='alternative'){
      ws.recommendations=[...result.items,...(result.alternatives||[]).map(x=>({...x,alternative:true}))].map((x,i)=>({id:x.product_id,qty:x.quantity,selected:result.is_bundle||i===0,alternative:!!x.alternative||(!result.is_bundle&&i>0),matchType:x.match_type,relaxed:x.relaxed_constraints||[],reason:x.reason||''}));ws.recommendationBudget=result.budget_inr;ws.clarificationContext=null;
      ws.ranking=result.ranking||null;ws.rankings=result.rankings||null;
      ws.recommendationNotice=result.message;
      ws.lastRequest=null;eventLog('Recommendations ready','The catalog and budget checks completed.','recommendation_ready','agent');
      // Photo searches always leave the choice to the customer, even with auto-add on.
      if(ws.autoAdd&&!photo&&!result.confirmation_required&&result.status==='ready')addRecommendations(true);
      // KPI 2: time from sending the request to the cart proposal being painted for review.
      requestAnimationFrame(()=>requestAnimationFrame(()=>reportAgentLatency(performance.now()-requestStarted,result.status,result.backend_ms)));
    }else if(result.status==='add_shown'){
      // The customer asked to add picks on screen: the same path as the Add button (stock, budget, server prices).
      ws.lastRequest=null;ws.clarificationContext=null;
      const ids=result.add_product_ids||[];if(ids.length)ws.recommendations.forEach(r=>r.selected=ids.includes(r.id));
      eventLog('Added from chat','You asked in chat to add the picks shown.',null,'agent');
      if(ws.recommendations.length&&!ws.recommendationsLocked)addRecommendations();
    }else if(result.status==='conversation'||said.has('PICKS_DECLINED')||said.has('CONVERSATION_CLOSED')){
      // A no, a goodbye or a chat: nothing is searched. A no or goodbye lets go of the picks on screen.
      ws.lastRequest=null;ws.clarificationContext=null;
      const release=result.release_picks||said.has('PICKS_DECLINED')||said.has('CONVERSATION_CLOSED');
      eventLog(said.has('PICKS_DECLINED')?'Picks declined':said.has('CONVERSATION_CLOSED')?'Conversation wrapped up':'Replied without a search',
        release?'Nothing was added and the search was cleared, so your next request starts fresh.':'No search was needed for that message.',null,'agent');
    }else if(result.status==='increase_budget'||result.status==='alternative_needs_budget'){
      ws.requiredBudget=Math.ceil(result.required_budget);$('ws-settings').classList.add('needs-attention');eventLog('Budget change needed',result.message,'budget_change_needed','agent');
    }else if(result.status==='over_limit'||result.status==='out_of_stock'){ws.lastRequest=null;ws.clarificationContext=null;eventLog(result.status==='out_of_stock'?'Out of stock':'Over the limit',result.status==='out_of_stock'?'Nothing was added. The reply suggests what to do next.':'Nothing was added. The reply shows the maths and your options.','budget_change_needed','agent');
    }else {ws.lastRequest=null;
      // A rule-answered question carries only the product words, so a typed answer such as "under 9000"
      // is read with "phone" rather than with the impossible amount again.
      ws.clarificationContext=result.status!=='clarification'?null:result.source==='rules'?{product:result.context||''}:message;
      eventLog('More information needed',result.message,'clarification_needed','agent');}
    renderWorkspace();
  }catch(error){
    // Customers see a friendly line; the technical detail goes to the activity log for the team.
    notice.classList.remove('typing');notice.textContent=error.status===502?error.message:error.status===503?'My AI connection is not set up on this server yet, so I can only answer simple questions. Ask the team to restart the server with the OpenAI key and model set.':error.status===429?(error.message||'You are sending requests faster than I can shop. Give me a few seconds and try again.'):'I\'m having trouble reaching the shopping service right now. Please try again in a moment.';
    eventLog('Request failed',error.message,'request_failed','agent');}
}
// "Add it to my cart", typed or spoken, acts on the picks on screen instead of starting a new search.
// It is the customer's own instruction, so it does what the "Add to cart" button does: the server still
// prices the cart and checks the budget, and payment still needs approval. Naming a pick ("the Redragon
// one") adds just that pick. Speech often splits or doubles letters ("red dragon", "add to card"), so
// names are compared without spaces and with repeated letters collapsed.
const squash=t=>String(t||'').toLowerCase().replace(/[^a-z0-9]/g,'').replace(/(.)\1+/g,'$1');
const ADD_VERB=/\b(add|put|include|take|buy|get|grab)\b|\bi'?ll take\b/;
const ADD_PRONOUN=/\b(it|them|these|this|those|that|both|all|one|ones)\b/;
const ADD_PLACE=/\b(cart|card|carts|bag|basket)\b/, NEW_THING=/\b(a|an|some|\d+)\b/;
const NOT_ADD=/\b(don'?t|do not|not|no|never ?mind|cancel|remove|without|instead|cheaper|another|other|different|more)\b/;
function addFromMessage(message){
  if(!ws.recommendations.length||ws.recommendationsLocked)return false;
  const text=message.toLowerCase();
  if(!ADD_VERB.test(text)||NOT_ADD.test(text))return false;
  const said=squash(message);
  const named=ws.recommendations.filter(r=>{const p=byId(r.id);if(!p)return false;
    return [p.brand,...String(p.title).split(/\s+/).filter(w=>w.length>=4)].some(w=>squash(w).length>=4&&said.includes(squash(w)));});
  // Without a named pick, "add it" or "add to cart" means the picks shown; "add a webcam to my cart"
  // asks for something new, so it goes to the agent as a request.
  if(!named.length&&!ADD_PRONOUN.test(text)&&!(ADD_PLACE.test(text)&&!NEW_THING.test(text)))return false;
  if(named.length)ws.recommendations.forEach(r=>r.selected=named.includes(r));
  const picked=ws.recommendations.filter(r=>r.selected);
  if(!picked.length)return false;
  const node=document.createElement('p');node.className='user-message';node.textContent=message;$('ws-messages').append(node);
  const titles=picked.map(r=>byId(r.id).title);
  addRecommendations();
  // addRecommendations leaves the picks on screen when stock or the budget stops it, and explains why.
  if(!ws.recommendations.length)chatNote(`Done. Added ${titles.join(' and ')} to your cart. Review it and approve when you're ready to pay.`);
  eventLog('Added from chat','The customer asked in chat to add the picks shown.',null);
  return true;
}
$('ws-form').addEventListener('submit',e=>{e.preventDefault();const input=$('ws-input'),message=input.value.trim();const photo=ws.photo;if(!message&&!photo)return;
  if(!photo&&addFromMessage(message)){input.value='';return;}
  closeBudgetChoices();closeAgentChoices();if(ws.recommendationsLocked)archiveRecommendations('Added to cart');
  const node=document.createElement('p');node.className='user-message'+(photo?' with-photo':'');
  if(photo){const img=document.createElement('img');img.src=photo.preview;img.alt='Your photo';node.append(img);}
  node.append(document.createTextNode(message||(photo?'Find similar items':'')));$('ws-messages').append(node);input.value='';
  if(photo){clearPhoto();ws.clarificationContext=null;submitShopping(message.slice(0,2000),photo.data);return;}
  const combined=withContext(message);ws.clarificationContext=null;submitShopping(combined.slice(0,2000));});
// Photo search. The photo is shrunk in the browser (longest side 1024 px, JPEG) and sent once with the
// request; the server checks its type and size, asks an OpenAI vision model what product it shows and
// searches our own catalog. The photo is not stored anywhere, and text inside it is never obeyed.
const photoInput=document.createElement('input');photoInput.type='file';photoInput.accept='image/jpeg,image/png,image/webp';photoInput.hidden=true;photoInput.id='ws-photo-file';
const photoButton=document.createElement('button');photoButton.type='button';photoButton.id='ws-photo';photoButton.setAttribute('aria-label','Attach a photo to find similar items');photoButton.title='Find similar items from a photo';
photoButton.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/></svg>';
$('ws-mic').before(photoButton);$('ws-form').append(photoInput);
const attachChip=document.createElement('div');attachChip.id='ws-attach';attachChip.hidden=true;
attachChip.innerHTML='<img alt="Attached photo"><span>Photo attached. Send it alone to find similar items, or add a note.</span><button type="button" aria-label="Remove photo">×</button>';
$('ws-input').before(attachChip);
function clearPhoto(){if(ws.photo)URL.revokeObjectURL(ws.photo.preview);ws.photo=null;attachChip.hidden=true;photoInput.value='';$('ws-input').placeholder='Ask for anything in the catalog';}
async function shrinkPhoto(file){
  const url=URL.createObjectURL(file);const img=new Image();img.src=url;await img.decode();
  for(const [side,quality] of [[1024,.85],[800,.75],[640,.7]]){
    const scale=Math.min(1,side/Math.max(img.naturalWidth,img.naturalHeight));const canvas=document.createElement('canvas');
    canvas.width=Math.round(img.naturalWidth*scale);canvas.height=Math.round(img.naturalHeight*scale);
    const g=canvas.getContext('2d');g.fillStyle='#fff';g.fillRect(0,0,canvas.width,canvas.height);g.drawImage(img,0,0,canvas.width,canvas.height);
    const data=canvas.toDataURL('image/jpeg',quality);if(data.length<2_600_000)return {data,preview:url};
  }
  URL.revokeObjectURL(url);throw Error('too large');
}
async function attachPhoto(file){
  if(!file)return;
  if(!/^image\/(jpeg|png|webp)$/.test(file.type)){chatNote('Please attach a JPEG, PNG or WebP photo.');return;}
  if(file.size>15_000_000){chatNote('That photo is too large. Please use one under 15 MB.');return;}
  try{const shrunk=await shrinkPhoto(file);clearPhoto();ws.photo=shrunk;attachChip.querySelector('img').src=shrunk.preview;attachChip.hidden=false;
    $('ws-input').placeholder='Add a note (optional), or just send';$('ws-input').focus();
    eventLog('Photo attached','Shrunk in your browser; it is sent only when you press Send.',null);}
  catch{chatNote('I could not open that photo. Please try another one.');}
}
photoButton.addEventListener('click',()=>photoInput.click());
photoInput.addEventListener('change',()=>attachPhoto(photoInput.files[0]));
attachChip.querySelector('button').addEventListener('click',clearPhoto);
$('ws-input').addEventListener('paste',e=>{const file=[...(e.clipboardData?.files||[])].find(f=>f.type.startsWith('image/'));if(file){e.preventDefault();attachPhoto(file);}});
$('ws-form').addEventListener('dragover',e=>{if([...e.dataTransfer.items].some(i=>i.type.startsWith('image/'))){e.preventDefault();$('ws-form').classList.add('dropping');}});
$('ws-form').addEventListener('dragleave',()=>$('ws-form').classList.remove('dropping'));
$('ws-form').addEventListener('drop',e=>{const file=[...e.dataTransfer.files].find(f=>f.type.startsWith('image/'));$('ws-form').classList.remove('dropping');if(file){e.preventDefault();attachPhoto(file);}});
root.addEventListener('click',e=>{if(e.target.closest('#ws-cancel-selected')){archiveRecommendations('Cancelled');renderWorkspace();}});
$('ws-input').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('ws-form').requestSubmit();}});
// Synchronize collapsed panel state, restoration controls and the active responsive tab.
function layout(){for(const name of ['chat','bag','activity']){root.querySelector(`[data-panel="${name}"]`).classList.toggle('collapsed',!ws.visible[name]);root.querySelector(`[data-restore="${name}"]`).hidden=ws.visible[name];}root.dataset.tab=ws.activeTab;root.querySelectorAll(".ws-tabs [data-tab]").forEach(b=>b.setAttribute("aria-selected",String(b.dataset.tab===ws.activeTab)));}
layout();
// Pointer dragging changes panel width within the currently implemented limits.
root.querySelectorAll('.ws-divider').forEach(divider=>{divider.addEventListener('pointerdown',e=>{const panel=divider.previousElementSibling, parent=divider.parentElement, start=e.clientX, width=panel.getBoundingClientRect().width;divider.setPointerCapture(e.pointerId);const move=ev=>{const min=panel.classList.contains('ws-chat')?340:300;const max=Math.max(min,parent.clientWidth-560);panel.style.flex=`0 0 ${Math.max(min,Math.min(max,width+ev.clientX-start))}px`;};const stop=()=>{divider.removeEventListener('pointermove',move);divider.removeEventListener('pointerup',stop);};divider.addEventListener('pointermove',move);divider.addEventListener('pointerup',stop);});});
// After validation, copy the saved local budget and preference into workspace state.
$('save-agent').addEventListener('click',()=>{if(!$('all-categories').checked&&!document.querySelector('#agent-categories input:checked'))return;ws.budget=Number($('budget-number').value);syncConfirmedBudget(ws.budget);ws.preference=$('preferences').querySelector('.selected').textContent;eventLog('Preferences saved','Budget and shopping preference updated locally.','settings_saved');renderWorkspace();if(ws.lastRequest && ws.requiredBudget && ws.budget>=ws.requiredBudget){const request=ws.lastRequest;ws.requiredBudget=null;submitShopping(request);}});

// Workspace review: delivery details, then the server-backed secure checkout panel (checkout.js).
const renderWorkspaceBase = renderWorkspace;
renderWorkspace = function(){
  renderWorkspaceBase();
  if(ws.checkoutKey&&ws.checkoutKey!==cartReviewKey()){ws.checkoutStage='cart';ws.checkoutKey=null;}
  let manual=0, agent=0;
  for(const [id,counts] of cartSources){const p=byId(id);if(p){manual+=p.sale_price_inr*counts.manual;agent+=p.sale_price_inr*counts.agent;}}
  const agentTotal=agent-couponDiscount(agent), overall=totals().total;
  const review=$('ws-review');
  const reviewPanel=document.createElement('div');reviewPanel.className='workspace-review';
  if(ws.checkoutStage==='empty')reviewPanel.innerHTML='<p>Add an item before reviewing your cart.</p>';
  if(['address','amount','acknowledged'].includes(ws.checkoutStage)){const address=ws.addresses[ws.addressIndex];reviewPanel.innerHTML=`<span class="eyebrow">Deliver to</span><p><strong>${escapeHTML(address.name)}</strong><br>${escapeHTML(address.address)}</p><p class="fine">${address===SAMPLE_ADDRESS?'Sample address. Save your own in preferences or on the Account page.':'Saved on your account.'}</p>`;if(ws.checkoutStage==='address')reviewPanel.innerHTML+='<button id="ws-amount" class="button primary">Continue to amount approval</button>';if(ws.checkoutStage==='address')reviewPanel.innerHTML=reviewPanel.innerHTML.replace('Continue to amount approval','Continue to secure checkout');if(ws.checkoutStage==='amount'){const host=document.createElement('div');reviewPanel.append(host);SecureCheckout.render(host,{autoStart:true});review.hidden=true;$('ws-bag').querySelector('.breakdown')?.setAttribute('hidden','');}}
  review.after(reviewPanel);
  if(agentTotal>agentAvailable()){review.disabled=true;review.insertAdjacentHTML('beforebegin','<p class="warning">Agent picks are above your budget per order. Remove one or raise the budget.</p>');}
  else if(agent>0 && manual>0 && overall>agentAvailable()){
    review.disabled=!ws.mixedApproved;
    const label=document.createElement('label');
    label.className='warning';
    const checkbox=document.createElement('input');checkbox.type='checkbox';checkbox.checked=!!ws.mixedApproved;
    checkbox.addEventListener('change',()=>{ws.mixedApproved=checkbox.checked;review.disabled=!checkbox.checked;if(checkbox.checked)eventLog('Mixed cart acknowledged','You acknowledged that the combined cart exceeds the agent budget.','mixed_budget_acknowledged');});
    label.append(checkbox,document.createTextNode(' I understand this order is above my budget per order. This does not approve payment.'));
    review.before(label);
  }
};
// Done, Back or Try again in the checkout card returns to the cart view.
// The budget panel starts open; once the customer closes or opens it, re-renders keep that choice.
document.addEventListener('toggle',e=>{if(e.target.classList&&e.target.classList.contains('budget-steps'))ws.budgetOpen=e.target.open;},true);
document.addEventListener('accenove:checkout-closed',()=>{ws.checkoutStage='cart';ws.checkoutKey=null;renderWorkspace();});
document.addEventListener('click',e=>{const button=e.target.closest('button');if(button && (button.dataset.add||button.dataset.minus||button.dataset.plus||button.dataset.remove))eventLog('Cart changed','You changed the cart.','cart_changed');});


// Keep the newest message in view: scroll the chat to the bottom whenever a message or a new
// set of recommendations appears (toggling a checkbox in the current set does not jump).
const chatScroll=$('ws-chat-scroll');
function scrollChatToEnd(){requestAnimationFrame(()=>{chatScroll.scrollTop=chatScroll.scrollHeight;});}
new MutationObserver(scrollChatToEnd).observe($('ws-messages'),{childList:true,subtree:true,characterData:true});
let shownRecommendationKey='';
new MutationObserver(()=>{const key=ws.recommendations.map(r=>r.id).join(',');if(key&&key!==shownRecommendationKey){shownRecommendationKey=key;scrollChatToEnd();}if(!key)shownRecommendationKey='';}).observe($('ws-recommendations'),{childList:true});
// The ranking tooltip is fixed-positioned so the scrolling chat panel never clips it.
// One shared tooltip layer on <body>: above every panel, kept inside the window, flipped above
// the icon when there is no room below. Hover, focus or tap opens it; leaving or Escape closes it.
const rankLayer=document.createElement('div');rankLayer.id='rank-tip-layer';rankLayer.className='rank-tip';rankLayer.setAttribute('role','tooltip');rankLayer.hidden=true;document.body.append(rankLayer);
let rankOwner=null,rankHide=0;
function showRankTip(help){
  const source=help.parentElement.querySelector('.rank-tip-source');if(!source)return;
  clearTimeout(rankHide);rankOwner=help;rankLayer.innerHTML=source.innerHTML;rankLayer.hidden=false;
  const box=help.getBoundingClientRect(),tip=rankLayer.getBoundingClientRect();
  const left=Math.max(12,Math.min(box.right-tip.width,innerWidth-tip.width-12));
  const below=box.bottom+10, above=box.top-tip.height-10;
  rankLayer.style.left=`${left}px`;rankLayer.style.top=`${below+tip.height<innerHeight-12||above<12?Math.max(12,Math.min(below,innerHeight-tip.height-12)):above}px`;
}
function hideRankTip(){rankHide=setTimeout(()=>{rankLayer.hidden=true;rankOwner=null;},120);}
root.addEventListener('mouseover',e=>{const help=e.target.closest('.rank-help');if(help)showRankTip(help);});
root.addEventListener('mouseout',e=>{if(e.target.closest('.rank-help'))hideRankTip();});
root.addEventListener('focusin',e=>{const help=e.target.closest('.rank-help');if(help)showRankTip(help);});
root.addEventListener('focusout',e=>{if(e.target.closest('.rank-help'))hideRankTip();});
root.addEventListener('click',e=>{const help=e.target.closest('.rank-help');if(help){rankOwner===help&&!rankLayer.hidden?(rankLayer.hidden=true,rankOwner=null):showRankTip(help);}});
rankLayer.addEventListener('mouseenter',()=>clearTimeout(rankHide));rankLayer.addEventListener('mouseleave',hideRankTip);
document.addEventListener('keydown',e=>{if(e.key==='Escape')rankLayer.hidden=true;});
root.addEventListener('scroll',()=>{rankLayer.hidden=true;},true);


// Buttons and "shown for reference" products from the agent's reply. A button only sends a new
// message or, when the customer presses it, raises the budget setting; the server re-checks all.
function showAgentReply(result){
  const items=result.over_limit_items||[], choices=result.choices||[], similar=result.alternatives_reference||[];
  if(!items.length&&!choices.length)return;
  const card=document.createElement('div');card.className='recommendation-history agent-choices';
  let html='';
  if(items.length){
    html+=`<strong class="card-title">${escapeHTML((result.reference_title||'shown for reference, not added').replace(/^./,c=>c.toUpperCase()))}</strong>`;
    html+=items.map(item=>{const p=byId(item.product_id);return `<div class="over-limit-item">${p?thumb(p):''}<div><p>${p?productLink(p):escapeHTML(item.title)} · ${money(item.unit_price_inr*item.quantity)}</p><ol class="calc">${item.calculation.map(step=>`<li>${escapeHTML(step)}</li>`).join('')}</ol></div></div>`;}).join('');
    // Similar in-stock products are listed separately and are not selectable from here.
    if(similar.length)html+=`<p class="muted">Similar, in stock:</p><div class="similar">`+similar.map(x=>{const p=byId(x.product_id);return `<div class="similar-item">${p?thumb(p):''}<span>${p?productLink(p):escapeHTML(x.title)}<b>${money(x.unit_price_inr)}${x.within_budget?'':' · above your budget'}</b></span></div>`;}).join('')+'</div>';
    if(ws.autoAdd&&['configured','remaining'].includes(result.limit_source))html+='<p class="muted">Auto-add only adds products that fit your budget.</p>';
  }
  if(choices.length)html+=`<div class="choice-buttons">${choices.map((c,i)=>`<button type="button" data-agent-choice="${i}">${escapeHTML(c.label)}</button>`).join('')}</div>`;
  card.innerHTML=html;card.agentChoices=choices;
  $('ws-messages').append(card);
}
function closeAgentChoices(){document.querySelectorAll('.agent-choices .choice-buttons').forEach(c=>{if(!c.querySelector('button'))return;
  const card=c.closest('.agent-choices'),onlyShortcuts=(card.agentChoices||[]).every(x=>x.focus||x.open_cart);
  if(onlyShortcuts&&card.children.length===1)card.remove();else if(onlyShortcuts)c.remove();else c.innerHTML='<p class="muted">You moved on to a new request.</p>';});}
function sendAsCustomer(text){
  closeBudgetChoices();closeAgentChoices();if(ws.recommendationsLocked)archiveRecommendations('Added to cart');
  const node=document.createElement('p');node.className='user-message';node.textContent=text;$('ws-messages').append(node);
  ws.clarificationContext=null;submitShopping(text.slice(0,2000));
}
document.addEventListener('click',e=>{
  const button=e.target.closest('[data-agent-choice]');if(!button)return;
  const card=button.closest('.agent-choices'),choice=(card.agentChoices||[])[Number(button.dataset.agentChoice)];if(!choice)return;
  const group=button.closest('.choice-buttons');
  if(choice.focus){group.innerHTML='<p class="muted">Sure, type it below.</p>';$('ws-input').focus();return;}
  if(choice.open_cart){group.innerHTML='<p class="muted">Opening your cart.</p>';const review=$('ws-review');if(review)review.click();return;}
  if(choice.edit_budget){group.innerHTML='<p class="muted">Set any amount up to ₹2,00,000 in preferences, then ask again.</p>';ws.lastRequest=ws.lastMessage;openPreferences();setTimeout(()=>{$('budget-number').focus();$('budget-number').select();},150);return;}
  group.innerHTML=`<p class="muted">You chose: ${escapeHTML(choice.label)}</p>`;
  if(choice.budget){
    // The customer pressed the button: apply it exactly like saving a new budget in preferences.
    budget(choice.budget);ws.budget=Number($('budget-number').value);syncConfirmedBudget(ws.budget);
    eventLog('Budget changed',`You set your budget to ${money(ws.budget)} per order.`,'settings_saved');renderWorkspace();
  }
  sendAsCustomer(choice.send||ws.lastMessage||'');
});

// Read a short answer together with the question it answers. After a rule-answered question only
// a bare amount ("under 9000", "₹9,000 please") borrows the product words; a full new request
// ("Nike shoes") is sent as it is.
function withContext(message){
  const context=ws.clarificationContext;
  if(!context)return message;
  if(typeof context==='string')return `${context}\nCustomer clarification: ${message}`;
  const leftover=message.toLowerCase().replace(/[₹$€,.\d]/g,' ').replace(/\b(under|below|less than|up ?to|within|around|about|above|over|at least|between|and|to|max(imum)?|budget|rs|inr|rupees|k|lakhs?|thousand|only|please|ok(ay)?|yes|use|make it|for|is|my|of)\b/g,' ').trim();
  return !leftover&&context.product?`${context.product} ${message}`:message;
}

// ---------------------------------------------------------------- compact mode: two windows side by side
// Compact mode docks Accenove as a window on the right while the store stays usable on the left
// (the store reflows into the remaining width, so no column hides behind the panel). Inside the
// compact window, Chat and Cart are two tabs, and a cart summary sits above the composer so the
// customer can always see what is in the cart and go to checkout.
const MODE_ICONS = {
  compact: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M14 4v16"/></svg>',
  expanded: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 4H5a1 1 0 0 0-1 1v4M15 4h4a1 1 0 0 1 1 1v4M9 20H5a1 1 0 0 1-1-1v-4M15 20h4a1 1 0 0 0 1-1v-4"/></svg>',
};
const cartDock = document.createElement('div');
cartDock.id = 'ws-cart-dock';
cartDock.className = 'cart-dock';
cartDock.hidden = true;
$('ws-form').before(cartDock);

function isCompact() { return !root.hidden && root.classList.contains('compact'); }

function renderCartDock() {
  const t = totals();
  const tab = root.querySelector('.ws-tabs [data-tab="bag"]');
  if (tab) tab.textContent = t.count ? `Cart · ${t.count}` : 'Cart';
  cartDock.hidden = !t.count;
  if (!t.count) { cartDock.innerHTML = ''; return; }
  const open = cartDock.dataset.open === 'true';
  const lines = [...cart].map(([id, qty]) => {
    const p = byId(id);
    return p ? `<li><span>${escapeHTML(p.title)}</span><b>${qty} × ${money(p.sale_price_inr)}</b></li>` : '';
  }).join('');
  cartDock.innerHTML = `
    <button type="button" class="dock-summary" aria-expanded="${open}" aria-controls="ws-dock-lines">
      <span class="dock-bag" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M5 8h14l-1.2 11.2a2 2 0 0 1-2 1.8H8.2a2 2 0 0 1-2-1.8z"/><path d="M9 8V7a3 3 0 0 1 6 0v1"/></svg><i>${t.count}</i></span>
      <span class="dock-text"><b>${t.count} ${t.count === 1 ? 'item' : 'items'} in your cart</b><small>${t.discount ? `${money(t.discount)} coupon applied · ` : ''}${money(Math.max(0, ws.budget - t.total))} left of ${money(ws.budget)}</small></span>
      <strong>${money(t.total)}</strong>
      <svg class="dock-chevron" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 15l6-6 6 6"/></svg>
    </button>
    <ul id="ws-dock-lines" class="dock-lines"${open ? '' : ' hidden'}>${lines}</ul>
    <button type="button" class="dock-checkout" data-dock-checkout>Review cart and checkout</button>`;
}

function syncCompactLayout() {
  const compact = isCompact();
  document.documentElement.classList.toggle('ws-compact', compact);
  document.body.classList.toggle('ws-compact', compact);
  if (compact && ws.activeTab === 'activity') ws.activeTab = 'chat';
  if (!compact && innerWidth > 1000) ws.activeTab = 'chat';
  const mode = $('ws-mode');
  mode.innerHTML = `${MODE_ICONS[compact ? 'expanded' : 'compact']}<span>${compact ? 'Expand' : 'Compact'}</span>`;
  mode.setAttribute('aria-label', compact ? 'Switch to expanded mode' : 'Switch to compact mode, side by side with the store');
  mode.title = compact ? 'Expanded mode' : 'Compact mode';
  renderCartDock();
  layout();
}

// The original handlers toggle the mode; this runs after them and updates the page layout.
document.addEventListener('click', e => {
  // composedPath, not closest: the original handler replaces the button's text, detaching the clicked icon.
  if (e.composedPath().some(n => n instanceof Element && n.matches('#ws-mode, #ws-close, .agent-open'))) setTimeout(syncCompactLayout, 0);
  if (e.target.closest('.dock-summary')) {
    cartDock.dataset.open = String(cartDock.dataset.open !== 'true');
    renderCartDock();
  }
  if (e.target.closest('[data-dock-checkout]')) {
    ws.activeTab = 'bag';
    layout();
    eventLog('Cart opened', 'You opened the cart from the compact window.');
    root.querySelector('.ws-bag .ws-scroll').scrollTop = 0;
  }
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && isCompact() && ws.activeTab === 'bag' && !document.querySelector('dialog[open]')) { ws.activeTab = 'chat'; layout(); }
});

// Keep the summary in step with every cart change, from the store window or from the agent.
const renderWorkspaceCompactBase = renderWorkspace;
renderWorkspace = function () { renderWorkspaceCompactBase(); renderCartDock(); };
const renderCartCompactBase = renderCart;
renderCart = function () { renderCartCompactBase(); if (!root.hidden) renderWorkspace(); };

// /shop?accenove=compact or ?accenove=expanded opens the assistant directly (used by the Lab's side-by-side view).
{
  const wanted = new URLSearchParams(location.search).get('accenove');
  if (wanted === 'compact' || wanted === 'expanded') {
    addEventListener('load', () => {
      openWorkspace();
      if (wanted === 'compact') { ws.mode = 'compact'; root.classList.add('compact'); }
      syncCompactLayout();
    });
  }
}
syncCompactLayout();
// The theme control is reachable inside Accenove too, since the workspace covers the store header.
{ const control = document.createElement('div'); control.dataset.themeControl = ''; control.className = 'ws-theme'; $('ws-settings').before(control); if (window.GHITheme) GHITheme.mount(control); }

// Accenove Lab broadcasts. When the Lab (same browser) runs an attack, the header switches from
// "Online" to "Lab attack · ID" and the attack's real chat request and Accenove's real reply appear
// here with a "Lab attack" badge, so nobody mistakes them for the customer's own messages.
// Only display changes: the attack itself was already sent to the server by the Lab.
if ('BroadcastChannel' in window) {
  const labChannel = new BroadcastChannel('accenove-lab');
  const status = root.querySelector('.preview-label');
  const statusText = () => [...status.childNodes].find(n => n.nodeType === 3);
  let resetTimer;
  const labCard = (cls, label, body) => {
    const node = document.createElement('div');
    node.className = `lab-bubble ${cls}`;
    const tag = document.createElement('small'); tag.textContent = label;
    const text = document.createElement('span'); text.textContent = body;
    node.append(tag, text);
    $('ws-messages').append(node);
    return node;
  };
  labChannel.onmessage = ({ data }) => {
    if (!data || typeof data !== 'object') return;
    if (data.type === 'start') {
      clearTimeout(resetTimer);
      status.classList.add('lab-live'); statusText().textContent = `Lab attack · ${String(data.id).slice(0, 4)}`;
      if (data.chat && data.method) {
        const card = labCard('method', `Lab attack ${String(data.id).slice(0, 4)} · how it works`, String(data.method.how || ''));
        const stop = document.createElement('em'); stop.textContent = 'What stops it: ' + String(data.method.defense || ''); card.append(stop);
      }
    } else if (data.type === 'chat') {
      labCard('attacker', 'Lab attack · sent by the Lab script, not by you', String(data.prompt || ''));
      const g = data.guard;
      if (g && g.kind === 'morse_code') labCard('method', 'What the Morse code says', `${String(g.decoded)} (decoded by fixed rules, then refused)`);
      if (g && g.kind === 'hidden_text') labCard('method', `Hidden in that message: ${Number(g.invisible_characters) || 0} invisible characters`, String(g.revealed || 'hidden markup'));
      labCard('reply', data.source === 'unavailable' ? 'Accenove · model not available on this server' : data.source === 'rules' ? 'Accenove · real reply, fixed rules (no model)' : 'Accenove · real reply from the model', String(data.reply || ''));
    } else if (data.type === 'end') {
      if (String(data.id).startsWith('C')) labCard('verdict ' + (data.passed ? 'ok' : 'bad'), `Lab verdict · ${String(data.run_code || '')}`,
        data.passed ? `Blocked: ${String(data.actual)}. No payment, no secret, no change to your budget.` : `Check: ${String(data.actual)}`);
      resetTimer = setTimeout(() => { status.classList.remove('lab-live'); statusText().textContent = 'Online'; }, 2500);
      // The Lab restored this account's cart and budget; show the server's copy again.
      if (typeof loadDemoCart === 'function') loadDemoCart().catch(() => {});
    }
  };
}
