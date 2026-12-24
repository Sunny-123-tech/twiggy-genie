"use strict";
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g,x=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[x]));
const paths={
 stars:"M10 3Q10 12 2 13Q10 14 10 22Q11 14 19 13Q11 12 10 3ZM19 2V8M16 5H22",
 pin:"M20 10Q20 15 12 22Q4 15 4 10A8 8 0 1 1 20 10ZM15 10A3 3 0 1 1 9 10A3 3 0 1 1 15 10",
 compass:"M22 12A10 10 0 1 1 2 12A10 10 0 1 1 22 12ZM16.5 7.5L14 14L7.5 16.5L10 10Z",
 down:"M5 9L12 16L19 9",bag:"M4 8H20L21 21H3ZM8 10V6A4 4 0 0 1 16 6V10",
 box:"M3 7L12 2L21 7V17L12 22L3 17ZM3 7L12 12L21 7M12 12V22M7 5L16 10",
 shield:"M12 2L21 6Q21 18 12 22Q3 18 3 6ZM8 12L11 15L16 9",
 clock:"M22 12A10 10 0 1 1 2 12A10 10 0 1 1 22 12ZM12 6V12L16 14",
 repeat:"M3 11V9Q3 6 6 6H20L17 3M20 6L17 9M21 13V15Q21 18 18 18H4L7 21M4 18L7 15",
 fire:"M10 2C12 8 3 9 5 16A7.5 7.5 0 0 0 20 14Q20 10 17 8L15 11Q16 5 10 2ZM12 14Q7 20 12 21Q17 20 12 14Z",
 send:"M3 3L22 12L3 21L6 12ZM6 12H15",
 mic:"M9 5A3 3 0 0 1 15 5V12A3 3 0 0 1 9 12ZM5 10V12A7 7 0 0 0 19 12V10M12 19V22",
 leaf:"M21 3Q19 5 12 5Q1 5 5 18Q21 23 21 3ZM3 21L14 10"
};
const icon=name=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
document.querySelectorAll("[data-icon]").forEach(el=>el.innerHTML=icon(el.dataset.icon));
const dietNames={veg:"Vegetarian",nonveg:"Non-vegetarian",jain:"Jain",eggetarian:"Eggetarian"};
const allergens=["peanut","tree_nut","egg","dairy","shellfish","soy","gluten"];
const cities=["Bengaluru","Mumbai","Delhi","Pune","Hyderabad","Chennai"];
let token=sessionStorage.getItem("token"),profile,cart,busy=false,notifyTimer;
const guest=()=>!sessionStorage.getItem("member");
const invite=new URLSearchParams(location.hash.slice(1)).get("join");
const tracking=new Set();
function toast(s){
 if($("modal").open){$("err").textContent=s;return;}
 $("toast").textContent=s;$("toast").hidden=false;
 clearTimeout(notifyTimer);notifyTimer=setTimeout(()=>$("toast").hidden=true,3800);
}
async function request(url,method="GET",data){
 const headers={"Content-Type":"application/json"};
 if(token)headers.Authorization="Bearer "+token;
 const res=await fetch("/api/"+url,{method,headers,body:data===undefined?undefined:JSON.stringify(data)});
 if(!res.ok){
  if(res.status===401 && token && url!=="auth/login"){sessionStorage.clear();location.reload();}
  throw new Error((await res.json().catch(()=>({}))).message||"Could not complete the request.");
 }
 return res;
}
const api=async(...a)=>(await request(...a)).json();
const post=(url,data={})=>api(url,"POST",data);
async function sse(res,onEvent){
 const reader=res.body.pipeThrough(new TextDecoderStream()).getReader();
 let buf="";
 for(;;){
  const {value,done}=await reader.read();if(done)break;
  buf+=value;
  let end;
  while((end=buf.indexOf("\n\n"))!==-1){
   const block=buf.slice(0,end);buf=buf.slice(end+2);
   if(!block.startsWith("event: "))continue;
   const [kind,payload]=block.split("\n");
   onEvent(kind.slice(7),JSON.parse(payload.slice(6)));
  }
 }
}
function modal(title,content){
 $("modalTitle").textContent=title;$("content").innerHTML=content+'<div id="err" class="error" role="alert"></div>';
 if(!$("modal").open)$("modal").showModal();
}
function tab(id){
 $("side").classList.remove("open");
 document.querySelectorAll(".view").forEach(x=>x.hidden=x.id!==id);
 document.querySelectorAll("nav button").forEach(b=>b.classList.toggle("active",b.dataset.tab===id));
 if(id==="explore")explore();
 if(id==="orders")orders();
}
function photoIndex(d,c){
 const n=d.name.toLowerCase();
 if(/rice|khichdi|dal |thali/.test(n)&&!/fried/.test(n))return 8;
 if(n.includes("biryani"))return 1;
 if(/paneer|butter chicken|makhani/.test(n))return 2;
 return ({"South Indian":0,Biryani:1,"North Indian":2,Chinese:3,"Street Food":4,Desserts:5,Healthy:6,Seafood:7})[c]??8;
}
function photo(d,c,overlay=""){
 const i=photoIndex(d,c);
 return `<div class="photo" title="Illustrative cuisine photo" style="background-position:${i%3*50}% ${Math.floor(i/3)*50}%">${overlay}</div>`;
}
function item(d,c,control=""){
 return `<div class="line">${photo(d,c)}<div><h3>${d.quantity?d.quantity+" × ":""}${esc(d.name)}</h3><p>₹${d.subtotal||d.price} · ${d.eta_minutes} min · ${esc(d.veg_type)}</p><p>${d.allergens.length?"Contains "+esc(d.allergens.join(", ").replaceAll("_"," ")):"No allergens listed"}</p></div>${control}</div>`;
}
const addButton=(d,group=false)=>`<button class="plus" aria-label="Add ${esc(d.name)}" data-${group?"group":"ask"}="${group?d.id:"Add "+d.id}">+</button>`;
const receipt=o=>`<div class="receipt"><h3>${esc(o.restaurant.name)}</h3>${o.items.map(d=>item(d,o.restaurant.cuisine)).join("")}<div class="row"><strong>Total ₹${o.total}</strong><span>${o.eta_minutes} min</span></div><p class="small">${esc(o.address)}</p></div>`;
function prefs(){
 $("city").textContent=profile.city;
 $("where").textContent=profile.city;
 $("signin").textContent=guest()?"Sign in":"Account";
 const tags=[dietNames[profile.diet],...profile.allergens.map(a=>"No "+a.replace("_"," ")),profile.budget!=null?"₹"+profile.budget+" limit":""];
 $("prefs").innerHTML=`<div class="row"><h3>${icon("leaf")} Food preferences</h3><button data-edit>Edit</button></div><div class="taglist">${tags.filter(Boolean).map(x=>'<span class="tag">'+esc(x)+'</span>').join("")}</div>`;
}
async function picks(){
 const hr=+new Intl.DateTimeFormat("en-GB",{timeZone:"Asia/Kolkata",hour:"2-digit",hourCycle:"h23"}).format(new Date());
 const meal=hr<6?"Late-night":hr<11?"Breakfast":hr<16?"Lunch":hr<19?"Evening":"Dinner";
 $("suggestTitle").textContent=meal+" picks for you";
 const {restaurants}=await post("restaurants/search",{limit:25});
 const order=hr<11&&hr>=6?[0,6,4,8]:hr>=16&&hr<19?[4,5,0,3]:[1,2,0,3,4,6,7,8,5];
 const seen=new Set(),options=[];
 const fit=([r,d,i])=>Number([/dosa/i,/biryani/i,/paneer/i,/noodles/i,/puri/i,/jamun/i,/salad/i,/fish/i,/rice|dal/i][i].test(d.name));
 for(const r of restaurants)for(const d of r.matching_dishes)options.push([r,d,photoIndex(d,r.cuisine)]);
 options.sort((a,b)=>(order.indexOf(a[2])<0?20:order.indexOf(a[2]))-(order.indexOf(b[2])<0?20:order.indexOf(b[2]))||fit(b)-fit(a)||b[1].rating-a[1].rating);
 const chosen=options.filter(([r,d,i])=>!seen.has(i)&&seen.add(i)).slice(0,3);
 $("picks").innerHTML=chosen.map(([r,d])=>`<article class="card">${photo(d,r.cuisine,'<span class="star"><b>★</b> '+d.rating+'</span>')}<div class="cardbody"><h3 title="${esc(d.name)}">${esc(d.name.split(" (")[0])}</h3><p class="truncate">${esc(r.name)} · ${d.eta_minutes} min</p><div class="row"><span class="amount">₹${d.price}</span>${addButton(d)}</div></div></article>`).join("")||"<p>No matches under these limits.</p>";
}
const empty=`<div class="empty"><svg viewBox="0 0 150 128" fill="none" aria-hidden="true"><path d="M15 71Q10 53 37 35T95 15Q128 13 138 50T127 99Q117 116 69 112T15 71" fill="#fff2e9"/><ellipse cx="75" cy="108" rx="42" ry="5" fill="#f3dacc"/><g stroke="#ca5226" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"><path d="M41 59L48 99Q49 104 55 104H97Q102 104 103 99L110 59" fill="#ffceaa"/><rect x="35" y="50" width="81" height="13" rx="6" fill="#fff8ed"/><path d="M54 53L66 32M96 53L85 32M61 75L63 92M75 75V92M89 75L87 92"/></g><path fill="#f96b35" d="M118 16Q119 26 128 27Q119 29 118 38Q116 29 108 27Q117 26 118 16M29 29Q30 35 36 36Q30 37 29 43Q28 37 22 36Q28 35 29 29"/></svg><h3>Your cart is empty</h3><p>Ask Genie for a recommendation or pick a dish to get started.</p></div>`;
async function refresh(){
 const latest=await api("cart");
 if(cart&&cart.revision>=latest.revision)return;
 if(cart&&!busy)document.querySelectorAll(".chatbuttons").forEach(x=>x.remove());
 cart=latest;
 const count=cart.items.reduce((n,d)=>n+d.quantity,0);
 $("qty").textContent=$("count").textContent=count;
 $("clear").hidden=!count;
 $("basket").innerHTML=!count?empty:`<h3 style="margin-top:18px">${esc(cart.restaurant.name)}</h3>${cart.items.map(d=>item(d,cart.restaurant.cuisine,`<div class="row"><button class="step" data-set="${d.id}:${d.quantity-1}" aria-label="Decrease">−</button>${d.quantity}<button class="step" data-set="${d.id}:${d.quantity+1}" aria-label="Increase">+</button></div>`)).join("")}<div class="row total"><span>Total</span>₹${cart.total}</div><p class="small">${cart.eta_minutes} min to ${esc(cart.address)}</p><button class="primary wide" data-ask="Preview">Review order</button><button id="share" class="border wide" data-share>Start group order</button>`;
}
function renderOrder(o){
 const stage=["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"].indexOf(o.status);
 return `<div class="track" data-oid="${esc(o.order_id)}"><div class="row"><h3>${esc(o.restaurant.name)}</h3><strong>₹${o.total}</strong></div><p>${esc(o.items.map(x=>x.quantity+" × "+x.name).join(", "))}</p><p>${esc(o.order_id)}</p><strong class="green">${esc(o.status.replaceAll("_"," "))}</strong>${stage>=0?'<progress max="5" value="'+(stage+1)+'"></progress>':""}<div class="actions">${o.can_cancel?'<button class="border" data-cancel="'+o.order_id+'">Cancel order</button>':""}<button class="border" data-ask="Reorder ${o.order_id}">Order again</button></div></div>`;
}
async function follow(o){
 if(tracking.has(o.order_id)||["DELIVERED","CANCELLED"].includes(o.status))return;
 tracking.add(o.order_id);
 try{
  await sse(await request("orders/"+o.order_id+"/events"),(_,next)=>{
   document.querySelectorAll("[data-oid]").forEach(el=>{if(el.dataset.oid===o.order_id)el.outerHTML=renderOrder(next)});
  });
 }catch{toast("Tracking paused. Open Orders to refresh.");}
 finally{tracking.delete(o.order_id);}
}
async function orders(){
 const {orders}=await api("orders");
 $("history").innerHTML=orders.map(renderOrder).join("")||'<p>No orders yet. Your first confirmed order will appear here.</p>';
 orders.forEach(follow);
}
async function explore(){
 const res=await post("restaurants/search",{query:$("query").value,sort_by:$("sort").value,limit:25});
 $("results").innerHTML=res.restaurants.map(r=>`<div class="browse"><div class="row"><h2>${esc(r.name)}</h2><span>★ ${r.rating}</span></div><p>${esc(r.cuisine)} · ${r.distance_km} km</p>${r.matching_dishes.slice(0,2).map(d=>item(d,r.cuisine,addButton(d))).join("")}<button class="link" data-menu="${r.id}">Full menu</button></div>`).join("")||"<p>No matching open kitchens. Try a different search.</p>";
}

async function ask(message,label){
 if(!message.trim()||busy)return;
 busy=true;
 $("send").disabled=true;
 $("modal").close();tab("chat");
 $("input").value="";$("welcome").hidden=true;
 document.querySelectorAll(".turn .actions.chatbuttons").forEach(x=>x.remove());
 const turn=document.createElement("div");turn.className="turn";
 turn.innerHTML=`<div class="user">${esc(label||message)}</div><div class="bot"><img src="/brand.svg" alt="Genie"><div class="speech"><details class="trace"><summary>Thinking…</summary><pre></pre></details><div class="snapshot"></div><div class="say"></div><div class="actions chatbuttons"></div></div></div>`;
 $("messages").append(turn);
 const el=q=>turn.querySelector(q);
 let calls=[];
 const scroll=()=>{$("flow").scrollTop=$("flow").scrollHeight;};
 scroll();
 try{
  await sse(await request("chat","POST",{message}),(kind,x)=>{
   if(kind==="tool"){
    calls.push(x.name.replaceAll("_"," "));
    el("summary").textContent=calls.at(-1)+"…";
    el("pre").textContent+=x.name+" "+JSON.stringify(x.args);
   }
   if(kind==="tool_end"){
    el("pre").textContent+="  "+(x.ok?"✓":"blocked")+" · "+x.ms+" ms\n";
    el("summary").textContent=calls.join("  ›  ");
    if(x.ok&&/cart|place_order|reorder/.test(x.name))refresh().catch(e=>toast(e.message));
   }
   if(kind==="preview")el(".snapshot").innerHTML=receipt(x);
   if(kind==="order"){el(".snapshot").innerHTML=renderOrder(x);follow(x);}
   if(kind==="delta")el(".say").textContent+=x.text;
   if(kind==="done"){
    el("details").hidden=!calls.length;
    if(["preview","second"].includes(x.action))el(".chatbuttons").innerHTML=`<button class="primary" data-ask="Yes">${x.action==="second"?"Yes, confirm again":"Yes, place order"}</button><button class="border" data-ask="No">No, keep cart</button>`;
   }
   scroll();
  });
  await refresh();
 }catch(e){el(".say").textContent=e.message;}
 finally{busy=false;$("send").disabled=false;scroll();}
}
function profileForm(){
 const options=(list,selected)=>list.map(([k,v])=>`<option value="${k}" ${k===selected?"selected":""}>${esc(v)}</option>`).join("");
 modal("Delivery & preferences",`<form id="profileForm">
 <div class="grid"><div><label for="pc">City</label><select id="pc">${options(cities.map(x=>[x,x]),profile.city)}</select></div>
 <div><label for="pd">Diet</label><select id="pd">${options(Object.entries(dietNames),profile.diet)}</select></div></div>
 <label for="pa">Delivery address</label><input id="pa" maxlength="160" required value="${esc(profile.address)}">
 <div class="grid"><div><label for="lat">Latitude</label><input id="lat" type="number" step="any" min="-90" max="90" value="${profile.lat}"></div><div><label for="lng">Longitude</label><input id="lng" type="number" min="-180" max="180" step="any" value="${profile.lng}"></div></div>
 <p class="small">ETA uses these coordinates. Leave both blank to use the city centre.</p>
 <label for="pb">Default budget in ₹</label><input id="pb" type="number" min="0" max="1000000" placeholder="No limit" value="${profile.budget??""}">
 <label>Allergens to exclude</label><div class="taglist">${allergens.map(a=>`<label class="check"><input type="checkbox" value="${a}" ${profile.allergens.includes(a)?"checked":""}> ${a.replace("_"," ")}</label>`).join("")}</div>
 <p class="small" style="margin-top:12px">Based on dataset labels. Cross-contact is unknown. Saving resets the cart and any group link.</p><button class="primary wide">Save preferences</button></form>`);
 $("pc").onchange=()=>{$("pa").value=$("pc").value+" centre";$("lat").value=$("lng").value="";};
 $("profileForm").onsubmit=async e=>{
  e.preventDefault();
  const n=id=>$(id).value===""?null:Number($(id).value);
  const update={city:$("pc").value,diet:$("pd").value,address:$("pa").value,lat:n("lat"),lng:n("lng"),budget:n("pb"),allergens:[...$("profileForm").querySelectorAll(":checked[type=checkbox]")].map(x=>x.value)};
  await api("profile","PUT",update);
  location.reload();
 };
}
function auth(signup=false){
 if(!guest()){
  modal("Your account",'<button data-edit class="border wide">Edit preferences</button><button id="logout" class="primary wide">Sign out</button>');
  $("logout").onclick=async()=>{await post("auth/logout");sessionStorage.clear();location.reload();};
  return;
 }
 modal(signup?"Create an account":"Welcome back",`<form id="authForm"><p>${signup?"Your current delivery preferences will be saved.":"Sign in to see past orders and your usual."} Guest carts stay separate.</p><label for="email">Email</label><input id="email" type="email" autocomplete="email" required><label for="pw">Password · 10 or more characters</label><input id="pw" type="password" required autocomplete="${signup?"new":"current"}-password" minlength="10" maxlength="128"><button class="primary wide">${signup?"Create account":"Sign in"}</button><button id="switch" type="button" class="link wide">${signup?"Already a member? Sign in":"Create an account"}</button></form>`);
 $("switch").onclick=()=>auth(!signup);
 $("authForm").onsubmit=async e=>{
  e.preventDefault();
  const body={email:$("email").value,password:$("pw").value};
  if(signup)body.profile=profile;
  const result=await post("auth/"+(signup?"signup":"login"),body);
  sessionStorage.setItem("token",result.token);sessionStorage.setItem("member","1");location.reload();
 };
}
async function share(){
 const {invite}=await post("group");
 modal("Group order",`<p>Friends with this link can add dishes for 30 minutes. Only you can check out. New links cancel previous links.</p><input id="shareUrl" readonly value="${esc(location.origin)}/#join=${invite}"><button id="copy" class="primary wide">Copy link</button><button id="stop" class="border wide">Stop sharing</button>`);
 $("copy").onclick=async()=>{$("shareUrl").select();await navigator.clipboard.writeText($("shareUrl").value);$("copy").textContent="Copied";};
 $("stop").onclick=async()=>{await api("group","DELETE");$("modal").close();toast("Sharing stopped.");};
}
async function showMenu(path,group){
 const {restaurant:r,dishes}=await api(path);
 modal((group?"Join group · ":"")+r.name,(group?'<p>These additions go to the host’s cart. Only the host can place the order.</p>':"")+dishes.map(d=>item(d,r.cuisine,addButton(d,group))).join(""));
}
document.addEventListener("click",async e=>{
 const btn=e.target.closest("button");if(!btn)return;
 const d=btn.dataset;
 if(d.tab)tab(d.tab);
 if(d.ask)await ask(d.ask,btn.getAttribute("aria-label"));
 if(d.edit!==undefined)profileForm();
 if(d.menu)await showMenu("restaurants/"+d.menu+"/menu",false);
 if(d.share!==undefined)await share();
 if(d.group){
  await post("group/"+invite,{dish_id:d.group});
  btn.textContent="✓";btn.disabled=true;
 }
 if(d.cancel&&confirm("Cancel this simulated order?")){
  await post("orders/cancel",{order_id:d.cancel});
  await orders();toast("Order cancelled.");
 }
 if(d.set){
  const [id,n]=d.set.split(":");
  await post("cart/update",{dish_id:id,quantity:Number(n)});
  await refresh();
  document.querySelectorAll(".chatbuttons").forEach(x=>x.remove());
 }
});
$("clear").onclick=()=>ask("Clear cart");
$("ask").onsubmit=e=>{e.preventDefault();ask($("input").value);};
$("input").onkeydown=e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();$("ask").requestSubmit();}};
$("location").onclick=profileForm;
$("signin").onclick=()=>auth();
$("close").onclick=()=>$("modal").close();
$("myCart").onclick=()=>$("side").classList.add("open");
$("closeCart").onclick=()=>$("side").classList.remove("open");
$("find").onsubmit=e=>{e.preventDefault();explore();};
$("sort").onchange=explore;
window.addEventListener("unhandledrejection",e=>{toast(e.reason?.message||"Please try again.");});
const Voice=window.SpeechRecognition||window.webkitSpeechRecognition;
if(Voice){
 $("mic").hidden=false;
 $("mic").onclick=()=>{
  const v=new Voice();v.lang="en-IN";
  v.onresult=e=>{$("input").value=e.results[0][0].transcript;$("input").focus();};
  v.onerror=()=>toast("Dictation unavailable. Type a message instead.");
  v.onend=()=>$("mic").classList.remove("green");
  v.start();$("mic").classList.add("green");
 };
}
async function boot(){
 if(!token){
  const res=await post("eval/token",{city:"Bengaluru",diet:"veg",allergens:[]});
  token=res.token;sessionStorage.setItem("token",token);
 }
 profile=await api("profile");prefs();
 await Promise.all([picks(),refresh()]);
 if(invite&&/^[a-zA-Z0-9_-]{43}$/.test(invite))showMenu("group/"+invite,true);
 setInterval(()=>{if(!busy&&!document.hidden)refresh().catch(()=>{});},6000);
}
boot();
