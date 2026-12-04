"use strict";
const $=s=>document.querySelector(s), f=$("#auth"), params=new URLSearchParams(location.search);
let mode=params.get("mode") || (location.pathname==="/register"?"register":"login");
if(!["login","register","forgot","verify","reset"].includes(mode))mode="login";
const config={login:["Welcome back.","Sign in to your image intelligence workspace.","Sign in →"],register:["Create your account.","A private space for your photographs and discoveries.","Create account →"],forgot:["Recover your account.","Enter your email to request a secure reset link.","Send reset link"],verify:["Verify your email.","Confirm your email address to enable eligible AI features.","Verify email"],reset:["Choose a new password.","Your recovery link expires after one hour.","Reset password"]}[mode];
$("#heading").textContent=config[0];$("#subtitle").textContent=config[1];$("#submit").textContent=config[2];
const fields={name:["register"],email:["login","register","forgot"],password:["login","register","reset"],confirm:["register","reset"]};
for(const [k,modes] of Object.entries(fields)){const visible=modes.includes(mode);$("#"+k+"-wrap").hidden=!visible;const x=f.elements[k];x.disabled=!visible;x.required=visible;}
$("#show-wrap").hidden=!fields.password.includes(mode);$("#remember-wrap").hidden=mode!=="login";$("#forgot").hidden=mode!=="login";$("#switch").textContent=mode==="login"?"Create an account":"Back to sign in";$("#switch").href=mode==="login"?"/register":"/login";
if(mode==="register"||mode==="reset")f.elements.password.autocomplete="new-password";
$("#show").onchange=e=>{for(const name of ["password","confirm"])f.elements[name].type=e.target.checked?"text":"password";};
const verificationToken=params.get("token")||"";
if(verificationToken)history.replaceState(null,"","/?mode="+encodeURIComponent(mode));
f.onsubmit=async e=>{e.preventDefault();$("#submit").disabled=true;$("#feedback").textContent="Working…";try{let data=Object.fromEntries(new FormData(f));data.remember=f.elements.remember.checked;if(mode==="verify"||mode==="reset")data.token=verificationToken;const r=await fetch("/api/auth/"+mode,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});const d=await r.json();if(!r.ok)throw Error(typeof d.detail==="string"?d.detail:"Request failed");if(mode==="login"||mode==="register")location.href="/";else{$("#feedback").textContent=d.message||"Success. You can now sign in.";}}catch(err){$("#feedback").textContent=err.message;}finally{$("#submit").disabled=false;}};
