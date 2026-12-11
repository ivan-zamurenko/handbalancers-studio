export const paths={
  grid:'<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  plan:'<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h4"/>',
  report:'<path d="M14 2H5v20h14V7Zm0 0v5h5M8 12h8M8 16h5"/>',
  progress:'<path d="M4 4v16h16M8 15l4-5 4 2 4-7"/>',
  user:'<circle cx="12" cy="8" r="4"/><path d="M4 21v-2a8 8 0 0 1 16 0v2"/>',
  card:'<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 10h18M7 15h4"/>',
  sun:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5 19 19M5 19l1.5-1.5M17.5 6.5 19 5"/>',
  menu:'<path d="M4 7h16M4 12h16M4 17h16"/>',
  close:'<path d="m6 6 12 12M18 6 6 18"/>',
  check:'<path d="m5 12 4 4L19 6"/>',
  play:'<path d="m9 5 10 7-10 7Z"/>',
  pause:'<path d="M8 5v14M16 5v14"/>',
  camera:'<rect x="3" y="6" width="13" height="13" rx="2"/><path d="m16 10 5-3v11l-5-3"/>',
  clock:'<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
  layers:'<path d="m12 3 9 5-9 5-9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5"/>',
  lock:'<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V6a4 4 0 0 1 8 0v4"/>',
};
export const icon=name=>`<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${paths[name]||paths.plan}</svg>`;
export function pose(kind=1,{overlay=false,previous=false}={}){
  const hip=previous?267:246;
  let drawing;
  if(kind===0)drawing='<path class="body back" d="M205 205 188 250 209 311M229 205 257 248 276 311"/><path class="body" d="M230 209 212 258 229 312M230 209 257 254 278 311M230 210 230 157 194 190 188 229M230 157 264 185 273 228"/><circle class="head" cx="230" cy="132" r="15"/>';
  else if(kind===3)drawing='<path class="body back" d="M270 279 308 251 357 241"/><path class="body" d="M130 240 174 265 230 285 273 279 311 251 357 241M170 265 139 232 114 230"/><circle class="head" cx="157" cy="255" r="14"/>';
  else drawing=`${kind===1?'<path class="wall" d="M277 42V325"/>':''}<path class="body back" d="M250 318 259 267 250 222 ${hip+11} 154 253 99 251 48 262 42"/><path class="body" d="M224 318 232 269 235 221 ${hip} 154 241 99 237 48 248 42"/><path class="body neck" d="M235 221 256 233"/><ellipse class="head" cx="263" cy="246" rx="11" ry="14" transform="rotate(-20 263 246)"/><path class="body hand" d="M223 319h18M251 319h17"/>`;
  return `<svg class="pose-art" viewBox="0 0 460 360" fill="none" aria-hidden="true"><circle class="orbit" cx="230" cy="181" r="139"/><circle class="orbit" cx="230" cy="181" r="105"/><path class="ground" d="M97 325H363M97 322v6M363 322v6"/><ellipse cx="235" cy="330" rx="76" ry="4" class="shadow"/><g class="figure">${drawing}</g>${overlay&&kind>0&&kind<3?`<g class="overlay"><path class="guide" d="M224 39V322"/><path d="M224 318 232 269 235 221 ${hip} 154 241 99 237 48"/>${[[224,318],[232,269],[235,221],[hip,154],[241,99],[237,48]].map(([x,y])=>`<circle cx="${x}" cy="${y}" r="4"/>`).join('')}<path class="leader" d="M253 217h65"/><rect class="label-box" x="318" y="199" width="65" height="34" rx="5"/><text x="330" y="222">${previous?'162°':'171°'}</text></g>`:''}</svg>`;
}
