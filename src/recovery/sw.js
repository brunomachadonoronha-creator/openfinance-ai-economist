"use strict";
self.addEventListener("push",event=>{
  // Discard arbitrary title/body/URL values. Lock-screen content is generic.
  let tag="recovery-review";
  try{const value=event.data?.json();if(typeof value?.tag==="string"&&/^review-[a-z0-9_-]{1,40}$/.test(value.tag))tag=value.tag;}catch{}
  event.waitUntil(self.registration.showNotification("Sinergia IA",{body:"Há uma atualização no seu plano. Abra o painel para revisar.",tag,renotify:false}));
});
self.addEventListener("notificationclick",event=>{
  event.notification.close();
  event.waitUntil((async()=>{const windows=await self.clients.matchAll({type:"window",includeUncontrolled:true});for(const client of windows){if(new URL(client.url).origin===self.location.origin){await client.focus();return;}}await self.clients.openWindow("/");})());
});
