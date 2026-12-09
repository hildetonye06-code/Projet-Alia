// =====================================================================
//  Alia – Tableau de bord (relié au serveur FastAPI : api/serveur.py)
// =====================================================================
{
const $ = id => document.getElementById(id);
const root = document.documentElement;
const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
const store = {
  get(k, d) { try { const v = localStorage.getItem('alia-' + k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem('alia-' + k, JSON.stringify(v)); } catch (e) {} }
};
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// Appel au serveur
async function api(chemin, options = {}) {
  const r = await fetch(chemin, { headers: { 'Content-Type': 'application/json' }, ...options });
  if (!r.ok) throw new Error('Erreur serveur ' + r.status);
  return r.json();
}

// ---------- Outils (planètes) ----------
const ICONS = {
  fichiers: 'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
  mail: 'M3 6h18v12H3zM3 7l9 6 9-6',
  agenda: 'M4 6h16v14H4zM4 10h16M9 3v5M15 3v5',
  voix: 'M9 3h6v10H9zM5 11a7 7 0 0 0 14 0M12 18v3',
  llm: 'M12 3l2.2 5.3L20 9l-4.4 3.8L17 19l-5-3-5 3 1.4-6.2L4 9l5.8-.7z'
};
// serveur = true : l'outil s'active/désactive dans config.json (outils_actifs)
const TOOLS = [
  { id: 'fichiers', label: 'Fichiers', c: '#6B3CF6', serveur: true, desc: 'Créer, lister et retrouver vos dossiers.', exemple: 'Crée un dossier Cours' },
  { id: 'mail', label: 'Mail', c: '#2C7BFF', serveur: true, desc: 'Rédiger des mails, après confirmation.', exemple: 'Écris un mail à mon prof pour le rapport' },
  { id: 'agenda', label: 'Agenda', c: '#9B5CF6', serveur: true, desc: 'Ajouter et lister vos rendez-vous.', exemple: 'Quels sont mes rendez-vous ?' },
  { id: 'voix', label: 'Voix', c: '#3B9CFF', serveur: false, desc: 'Écouter vos demandes et répondre à voix haute.', exemple: null },
  { id: 'llm', label: 'Rédaction', c: '#7B4BFF', serveur: false, desc: 'Rédiger, modifier et résumer des textes avec le modèle d’IA.', exemple: 'Écris-moi un message de remerciement pour mon équipe' }
];
const ACTION_OUTIL = { creer_dossier: 'fichiers', lister_fichiers: 'fichiers', rechercher: 'fichiers', ouvrir: 'fichiers', renommer: 'fichiers', resumer: 'llm', ecrire_texte: 'llm', modifier_texte: 'llm', creer_fichier: 'fichiers', rediger_mail: 'mail', ajouter_rdv: 'agenda', lister_rdv: 'agenda' };
let actifs = { fichiers: true, mail: true, agenda: true };   // mis à jour depuis le serveur
const estActif = id => { const t = TOOLS.find(x => x.id === id); return !t.serveur || actifs[id] !== false; };

// ---------- Thème ----------
const isDark = () => root.dataset.theme ? root.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
function applyTheme(v) {
  if (v === 'auto') delete root.dataset.theme; else root.dataset.theme = v;
  store.set('theme', v);
  $('themeTxt').textContent = isDark() ? 'Mode clair' : 'Mode sombre';
  document.querySelectorAll('#themeSeg button').forEach(b => b.setAttribute('aria-pressed', b.dataset.v === v));
}
applyTheme(store.get('theme', 'auto'));
$('themeBtn').onclick = () => applyTheme(isDark() ? 'light' : 'dark');
document.querySelectorAll('#themeSeg button').forEach(b => b.onclick = () => { applyTheme(b.dataset.v); flash(); });

// ---------- Navigation ----------
function route() {
  const v = (location.hash || '#accueil').slice(1);
  const page = ['accueil', 'historique', 'outils'].includes(v) ? v : 'accueil';
  document.querySelectorAll('.view').forEach(s => s.classList.toggle('on', s.id === 'v-' + page));
  document.querySelectorAll('.tabs a').forEach(a => a.classList.toggle('on', a.dataset.v === page));
  if (page === 'historique') chargerHistorique();
  if (page === 'outils') chargerOutils();
  if (page === 'accueil') layout();
}
addEventListener('hashchange', route);

// ---------- Orbite ----------
const stage = $('stage'), sky = $('sky'), orbEl = stage.querySelector('.orb'), pl = $('planets');
let G = { W: 0 }, ang = 0, cible = null, barres = [], rayon = null, chaud = null, etatOrbe = 'repos', tt = 0;

function construirePlanetes() {
  pl.innerHTML = TOOLS.filter(t => estActif(t.id)).map(t =>
    `<button class="planet" type="button" data-id="${t.id}" style="--c:${t.c}" aria-label="${t.label}">
       <span class="p"><svg viewBox="0 0 24 24" fill="none" stroke="${t.c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="${ICONS[t.id]}"/></svg></span><b>${t.label}</b>
     </button>`).join('');
  pl.querySelectorAll('.planet').forEach(b => b.onclick = () => {
    const t = TOOLS.find(x => x.id === b.dataset.id);
    if (t.id === 'voix') ecouter(); else if (t.exemple) envoyer(t.exemple);
  });
}
function layout() {
  const W = stage.clientWidth, H = stage.clientHeight; if (!W) return;
  const cy = H * 0.45, rx = Math.min(W * 0.41, 300), ry = rx * 0.44, R = orbEl.clientWidth / 2;
  G = { W, H, cx: W / 2, cy, rx, ry, R }; orbEl.style.top = cy + 'px';
  let s = `<ellipse cx="${G.cx}" cy="${cy}" rx="${rx}" ry="${ry}" fill="none" stroke="var(--orbit)" stroke-width="1.5"/>
           <ellipse cx="${G.cx}" cy="${cy}" rx="${rx * 0.62}" ry="${ry * 0.62}" fill="none" stroke="var(--orbit)" stroke-width="1" stroke-dasharray="3 7"/>
           <defs><linearGradient id="bm" x1="0" x2="1"><stop offset="0" stop-color="#6B3CF6"/><stop offset="1" stop-color="#2C7BFF"/></linearGradient></defs>
           <line id="beam" stroke="url(#bm)" stroke-width="3" stroke-linecap="round" opacity="0"/>
           <circle id="spark" r="5" fill="#fff" stroke="#2C7BFF" stroke-width="3" opacity="0"/><g id="viz">`;
  for (let i = 0; i < 64; i++) s += `<line stroke="${i % 2 ? '#2C7BFF' : '#6B3CF6'}" stroke-width="3" stroke-linecap="round"/>`;
  sky.innerHTML = s + '</g>';
  barres = [...sky.querySelectorAll('#viz line')]; rayon = $('beam');
  if (!pl.children.length) construirePlanetes();
}
const ro = new ResizeObserver(layout); ro.observe(stage);

function animer(ts) {
  tt = ts / 1000;
  if (G.W) {
    const list = [...pl.children], n = list.length || 1;
    if (cible !== null) { let d = cible - ang; d = Math.atan2(Math.sin(d), Math.cos(d)); ang += d * 0.08; }
    else if (!reduce) ang += 0.0025;
    list.forEach((b, i) => {
      const a = ang + i * 2 * Math.PI / n, x = G.cx + G.rx * Math.cos(a), y = G.cy + G.ry * Math.sin(a);
      const p = (Math.sin(a) + 1) / 2, sc = 0.78 + p * 0.34;
      b.style.transform = `translate(${x - b.offsetWidth / 2}px,${y - 30 * sc}px) scale(${sc})`;
      b.style.zIndex = Math.sin(a) > 0 ? 4 : 2; b.style.opacity = 0.55 + p * 0.45;
      b._x = x; b._y = y; b.classList.toggle('hot', b.dataset.id === chaud);
    });
    const amp = { repos: 0.12, ecoute: 1, reflechit: 0.35, parle: 0.7 }[etatOrbe];
    barres.forEach((l, i) => {
      const a = i / barres.length * 2 * Math.PI;
      let f = etatOrbe === 'reflechit' ? Math.max(0, Math.cos(a - tt * 4)) ** 6
            : (Math.sin(tt * (etatOrbe === 'ecoute' ? 9 : 6) + i * 1.7) * 0.5 + 0.5) * (0.5 + 0.5 * Math.sin(tt * 2.3 + i * 0.6));
      if (reduce) f = 0.3;
      const r1 = G.R + 10, len = 4 + amp * f * (etatOrbe === 'repos' ? 14 : 34);
      l.setAttribute('x1', G.cx + Math.cos(a) * r1); l.setAttribute('y1', G.cy + Math.sin(a) * r1);
      l.setAttribute('x2', G.cx + Math.cos(a) * (r1 + len)); l.setAttribute('y2', G.cy + Math.sin(a) * (r1 + len));
      l.setAttribute('opacity', etatOrbe === 'repos' ? 0.35 : 0.9);
    });
    const h = chaud && list.find(b => b.dataset.id === chaud), sp = $('spark');
    if (h && rayon) {
      rayon.setAttribute('x1', G.cx); rayon.setAttribute('y1', G.cy); rayon.setAttribute('x2', h._x); rayon.setAttribute('y2', h._y); rayon.setAttribute('opacity', .85);
      const k = (tt * 1.2) % 1; sp.setAttribute('cx', G.cx + (h._x - G.cx) * k); sp.setAttribute('cy', G.cy + (h._y - G.cy) * k); sp.setAttribute('opacity', 1);
    } else if (rayon) { rayon.setAttribute('opacity', 0); sp.setAttribute('opacity', 0); }
  }
  requestAnimationFrame(animer);
}
requestAnimationFrame(animer);

const LEGENDE = { repos: ['Au repos', 'Touchez le micro ou écrivez une demande'], ecoute: ['J’écoute…', 'Touchez le micro quand vous avez fini'], reflechit: ['Je réfléchis', 'Le modèle prépare la réponse'], parle: ['Je parle', 'Alia vous répond'] };
function etat(s) { etatOrbe = s; stage.dataset.s = s; $('capT').textContent = LEGENDE[s][0]; $('capS').textContent = LEGENDE[s][1]; }
function viser(id) { const list = [...pl.children], i = list.findIndex(b => b.dataset.id === id); chaud = i < 0 ? null : id; cible = i < 0 ? null : Math.PI / 2 - i * 2 * Math.PI / list.length; }
function relacher() { chaud = null; cible = null; }

// ---------- Voix (navigateur : Chrome / Edge) ----------
const voixOn = () => store.get('voix', 'oui') === 'oui';
function parler(texte) {
  return new Promise(fin => {
    if (!voixOn() || !('speechSynthesis' in window)) { setTimeout(fin, reduce ? 200 : 1800); return; }
    const u = new SpeechSynthesisUtterance(texte); u.lang = 'fr-FR'; u.rate = Number(store.get('speed', 1));
    const v = speechSynthesis.getVoices().find(v => v.lang && v.lang.startsWith('fr')); if (v) u.voice = v;
    u.onend = fin; u.onerror = fin; speechSynthesis.cancel(); speechSynthesis.speak(u);
  });
}
let ecouteEnCours = null;
function ecouter() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) { bulle('al', 'La reconnaissance vocale n’est pas disponible dans ce navigateur. Utilisez Chrome ou Edge, ou écrivez votre demande.'); return; }
  if (ecouteEnCours) { ecouteEnCours.arreter(); return; }   // 2e clic sur le micro : on arrête et on envoie
  if (occupe) return;
  // Écoute « talkie-walkie » : 1er clic = j'écoute, 2e clic = j'arrête et j'envoie (30 s maximum)
  const champ = $('q'), mic = $('mic'), debut = Date.now();
  let acquis = '', final = '', envoye = false, arretDemande = false, rec = null;
  const session = { arreter() { arretDemande = true; if (rec) rec.stop(); } };
  ecouteEnCours = session;
  mic.classList.add('live'); etat('ecoute'); viser('voix');
  bulle('al', 'Je vous écoute… Touchez à nouveau le micro quand vous avez fini.');
  const terminer = () => {
    if (envoye) return; envoye = true;
    const txt = (acquis + ' ' + final).trim() || champ.value.trim();
    if (!txt) { bulle('al', 'Je n’ai rien entendu. Touchez le micro, parlez, puis touchez-le à nouveau.'); return; }
    if (store.get('verif', 'auto') === 'verif') {            // l'utilisateur relit, corrige, puis Entrée
      champ.value = txt; champ.focus();
      bulle('al', 'J’ai compris : « ' + txt + ' ». Corrigez si besoin, puis appuyez sur Entrée.');
    } else { champ.value = ''; envoyer(txt); }
  };
  const demarrer = () => {
    rec = new SR(); rec.lang = 'fr-FR'; rec.interimResults = true; rec.continuous = true; rec.maxAlternatives = 1;
    rec.onresult = e => {
      let provisoire = ''; final = '';
      for (const r of e.results) { if (r.isFinal) final += r[0].transcript + ' '; else provisoire += r[0].transcript; }
      champ.value = (acquis + ' ' + final + provisoire).trim();
    };
    rec.onerror = ev => {
      if (ev.error === 'not-allowed' || ev.error === 'service-not-allowed') { arretDemande = true; bulle('al', 'Le navigateur bloque le micro : cliquez sur le cadenas à gauche de l’adresse → Microphone → Autoriser.'); }
      else if (ev.error === 'network') { arretDemande = true; bulle('al', 'La reconnaissance du navigateur a besoin d’internet. Utilisez l’orbe (double-clic) pour parler hors ligne.'); }
    };
    rec.onend = () => {
      acquis = (acquis + ' ' + final).trim(); final = '';
      if (!arretDemande && Date.now() - debut < 30000) { try { demarrer(); return; } catch (e) {} }   // le navigateur a coupé tout seul : on continue
      ecouteEnCours = null; mic.classList.remove('live');
      terminer();
      if (!occupe) { etat('repos'); relacher(); }
    };
    rec.start();
  };
  demarrer();
  setTimeout(() => { if (ecouteEnCours === session) session.arreter(); }, 30000);   // sécurité : 30 s maximum
}
$('mic').onclick = ecouter;

// ---------- Conversation ----------
const log = $('log');
function bulle(qui, texte, sous) {
  const d = document.createElement('div'); d.className = 'b ' + qui; d.textContent = texte;
  if (sous) { const s = document.createElement('small'); s.textContent = sous; d.appendChild(s); }
  log.appendChild(d); while (log.children.length > 6) log.firstChild.remove(); return d;
}
function outilDepuisTexte(q) {
  const s = q.toLowerCase();
  if (/mail|courriel|écris|ecris/.test(s)) return 'mail';
  if (/dossier|fichier|range|cherche/.test(s)) return 'fichiers';
  if (/rendez|rdv|agenda|réunion/.test(s)) return 'agenda';
  return 'llm';
}
let occupe = false;
const mesIds = new Set();      // commandes envoyées depuis ce tableau de bord
async function envoyer(q) {
  if (occupe || !q.trim()) return; occupe = true;
  bulle('me', q); etat('reflechit'); viser('llm');
  let r;
  try { r = await api('/api/commande', { method: 'POST', body: JSON.stringify({ texte: q }) }); }
  catch (e) { bulle('al', 'Je n’arrive pas à joindre le serveur. Vérifiez que « python main.py » est lancé.'); etat('repos'); relacher(); occupe = false; return; }
  if (r.id) mesIds.add(r.id);
  const outil = ACTION_OUTIL[r.action] || (r.statut === 'reponse' ? 'llm' : outilDepuisTexte(q));
  viser(outil); etat('parle');
  const b = bulle('al', r.message || '…', r.resultat ? '→ ' + r.resultat : '');
  if (r.statut === 'en_attente') {
    if (r.parametres && r.parametres.texte) { const s = document.createElement('small'); s.textContent = r.parametres.texte; b.appendChild(s); }
    if (r.parametres && r.parametres.piece_jointe) { const s = document.createElement('small'); s.textContent = '📎 Pièce jointe : ' + r.parametres.piece_jointe; b.appendChild(s); }
    const box = document.createElement('div'); box.className = 'act';
    box.innerHTML = '<button class="go" type="button">Je confirme</button><button class="no" type="button">Annuler</button>';
    b.appendChild(box);
    const repondre = async ok => {
      box.remove();
      try { const c = await api('/api/confirmer', { method: 'POST', body: JSON.stringify({ id: r.id, accepte: ok }) }); bulle('al', c.message); parler(c.message); }
      catch (e) { bulle('al', 'Le serveur ne répond pas.'); }
      majStatut();
    };
    box.querySelector('.go').onclick = () => repondre(true);
    box.querySelector('.no').onclick = () => repondre(false);
  }
  await parler(r.message || '');
  etat('repos'); relacher(); occupe = false; majStatut();
}
$('ask').addEventListener('submit', e => { e.preventDefault(); if (occupe) return; const f = $('q'), q = f.value.trim(); f.value = ''; envoyer(q); });
document.querySelectorAll('#sug button').forEach(b => b.onclick = () => envoyer(b.textContent));

// ---------- Commandes données à l'orbe : elles s'affichent aussi ici ----------
let dernierId = null;
async function suivreOrbe() {
  if (occupe) return;
  let h;
  try { h = await api('/api/historique'); } catch (e) { return; }
  const max = h.length ? h[0].id : 0;
  if (dernierId === null) { dernierId = max; return; }       // au démarrage : on ne rejoue pas l'ancien
  const nouvelles = h.filter(c => c.id > dernierId && !mesIds.has(c.id)).reverse();
  dernierId = Math.max(dernierId, max);
  for (const c of nouvelles) {
    bulle('me', c.texte, 'via l\u2019orbe');
    const rep = c.statut === 'en_attente' ? (c.reponse || '') + ' (confirmez sur l\u2019orbe)' : (c.reponse || c.resultat || '');
    if (rep) bulle('al', rep, c.reponse && c.resultat && c.statut !== 'en_attente' ? '\u2192 ' + c.resultat : '');
  }
  if (nouvelles.length) { majStatut(); if (location.hash === '#historique') chargerHistorique(); }
}
setInterval(suivreOrbe, 1500);

// ---------- Statut du serveur ----------
async function majStatut() {
  const el = $('etat');
  try {
    const s = await api('/api/statut');
    el.className = 'etat' + (s.llm_disponible ? ' ok' : '');
    el.querySelector('span').textContent = s.llm_disponible ? `${s.modele} connecté · ${s.aujourdhui} commande(s) aujourd’hui` : 'Ollama n’est pas lancé';
  } catch (e) { el.className = 'etat'; el.querySelector('span').textContent = 'Serveur arrêté'; }
}

// ---------- Historique ----------
const STATUT = { executee: ['ok', 'Exécutée'], reponse: ['rep', 'Réponse'], en_attente: ['wait', 'En attente'], annulee: ['bad', 'Annulée'], erreur: ['bad', 'Erreur'] };
let historique = [], filtre = 'tout';
async function chargerHistorique() {
  try { historique = await api('/api/historique'); } catch (e) { $('list').innerHTML = '<p class="empty">Le serveur ne répond pas.</p>'; return; }
  afficherHistorique();
}
function afficherHistorique() {
  const auj = new Date().toDateString(), hier = new Date(Date.now() - 864e5).toDateString();
  const n = st => historique.filter(h => h.statut === st).length;
  const k = [['Commandes', historique.length, 'var(--ink)'], ['Exécutées', n('executee'), 'var(--ok)'], ['En attente', n('en_attente'), 'var(--wait)'], ['Aujourd’hui', historique.filter(h => new Date(h.date).toDateString() === auj).length, 'var(--vit)']];
  $('kpis').innerHTML = k.map(([l, v, c]) => `<div class="kpi"><b style="color:${c}">${v}</b><span>${l}</span></div>`).join('');
  const f = [['tout', 'Tout'], ['fichiers', 'Fichiers'], ['mail', 'Mails'], ['agenda', 'Agenda'], ['llm', 'Réponses']];
  $('fchips').innerHTML = f.map(([v, l]) => `<button class="chip" type="button" data-v="${v}" aria-pressed="${filtre === v}">${l}</button>`).join('');
  $('fchips').querySelectorAll('.chip').forEach(b => b.onclick = () => { filtre = b.dataset.v; afficherHistorique(); });
  const s = $('search').value.toLowerCase().trim();
  const lignes = historique.filter(h => { const o = ACTION_OUTIL[h.outil] || 'llm'; return (filtre === 'tout' || o === filtre) && (!s || (h.texte || '').toLowerCase().includes(s)); });
  if (!lignes.length) { $('list').innerHTML = '<p class="empty">Aucune commande pour l’instant. Parlez à Alia depuis l’accueil !</p>'; return; }
  let html = '', dernier = '';
  lignes.forEach((h, i) => {
    const d = new Date(h.date), cle = d.toDateString(), t = TOOLS.find(x => x.id === (ACTION_OUTIL[h.outil] || 'llm')), [cls, lib] = STATUT[h.statut] || ['rep', h.statut];
    if (cle !== dernier) { dernier = cle; html += `<div class="day">${cle === auj ? 'Aujourd’hui' : cle === hier ? 'Hier' : esc(d.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' }))}</div>`; }
    html += `<div class="item" style="--c:${t.c};animation-delay:${Math.min(i, 8) * 40}ms">
      <span class="ico"><svg viewBox="0 0 24 24" fill="none" stroke="${t.c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="${ICONS[t.id]}"/></svg></span>
      <div><p>${esc(h.texte)}</p><small>${t.label} · ${esc(d.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' }))}${h.resultat ? ' · ' + esc(h.resultat) : ''}</small></div>
      <span class="st ${cls}">${lib}</span></div>`;
  });
  $('list').innerHTML = html;
}
$('search').addEventListener('input', afficherHistorique);

// ---------- Outils et paramètres ----------
async function chargerOutils() {
  try {
    const p = await api('/api/parametres');
    actifs = Object.assign({ fichiers: true, mail: true, agenda: true }, p.outils_actifs || {});
    $('modele').value = p.modele || ''; $('dossier').value = p.dossier_travail || ''; $('email').value = p.email_expediteur || '';
    $('contacts').value = Object.entries(p.contacts || {}).map(([n, a]) => n + ' = ' + a).join('\n');
    $('mdpEtat').textContent = p.mot_de_passe_defini ? '(enregistré)' : '(pas encore enregistré)';
  } catch (e) { /* serveur arrêté : on garde les valeurs actuelles */ }
  afficherOutils();
}
function afficherOutils() {
  $('tools').innerHTML = TOOLS.map(t => {
    const on = estActif(t.id);
    return `<div class="tool ${on ? '' : 'off'}" style="border-color:${on ? 'color-mix(in srgb,' + t.c + ' 45%,var(--line))' : 'var(--line)'}">
      <div class="top"><span class="ico" style="--c:${t.c}"><svg viewBox="0 0 24 24" fill="none" stroke="${t.c}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="${ICONS[t.id]}"/></svg></span>
      ${t.serveur ? `<button class="sw" type="button" role="switch" aria-checked="${on}" aria-label="${t.label}" data-id="${t.id}"></button>` : '<span class="note">Toujours actif</span>'}</div>
      <h3>${t.label}</h3><p>${t.desc}</p><span class="note">${on ? 'Activé : dans l’orbite' : 'Désactivé'}</span></div>`;
  }).join('');
  $('tools').querySelectorAll('.sw').forEach(b => b.onclick = async () => {
    actifs[b.dataset.id] = !estActif(b.dataset.id);
    try { await api('/api/parametres', { method: 'PUT', body: JSON.stringify({ outils_actifs: actifs }) }); flash(); } catch (e) {}
    pl.innerHTML = ''; construirePlanetes(); afficherOutils();
  });
}
$('formMail').addEventListener('submit', async e => {
  e.preventDefault();
  const contacts = {};
  $('contacts').value.split('\n').forEach(l => { const [n, ...a] = l.split('='); if (n && a.length && a.join('=').trim()) contacts[n.trim()] = a.join('=').trim(); });
  try {
    await api('/api/parametres', { method: 'PUT', body: JSON.stringify({ email_expediteur: $('email').value.trim(), contacts }) });
    if ($('mdp').value.trim()) { await api('/api/secret', { method: 'PUT', body: JSON.stringify({ mot_de_passe: $('mdp').value.trim() }) }); $('mdp').value = ''; }
    flash(); chargerOutils();
  } catch (err) {}
});
$('formParams').addEventListener('submit', async e => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(e.target));
  try { await api('/api/parametres', { method: 'PUT', body: JSON.stringify(data) }); flash(); majStatut(); } catch (err) {}
});
const setVerif = v => { store.set('verif', v); document.querySelectorAll('#verifSeg button').forEach(b => b.setAttribute('aria-pressed', b.dataset.v === v)); };
setVerif(store.get('verif', 'auto'));
document.querySelectorAll('#verifSeg button').forEach(b => b.onclick = () => { setVerif(b.dataset.v); flash(); });
const setVoix = v => { store.set('voix', v); document.querySelectorAll('#voiceSeg button').forEach(b => b.setAttribute('aria-pressed', b.dataset.v === v)); };
setVoix(store.get('voix', 'oui'));
document.querySelectorAll('#voiceSeg button').forEach(b => b.onclick = () => { setVoix(b.dataset.v); flash(); });
$('speed').value = store.get('speed', 1);
const vitesse = () => { $('speedV').textContent = Number($('speed').value).toFixed(1).replace('.', ',') + '×'; }; vitesse();
$('speed').oninput = () => { vitesse(); store.set('speed', Number($('speed').value)); };
function flash() { $('saved').textContent = 'Enregistré'; clearTimeout(flash.t); flash.t = setTimeout(() => $('saved').textContent = '', 1500); }

// ---------- Démarrage ----------
const maintenant = new Date();
$('hello').textContent = maintenant.getHours() < 18 ? 'Bonjour, Hilde' : 'Bonsoir, Hilde';
$('date').textContent = maintenant.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' });
bulle('al', 'Bonjour ! Je suis Alia. Que puis-je faire pour vous ?');
route();
majStatut(); setInterval(majStatut, 15000);
api('/api/parametres').then(p => { actifs = Object.assign(actifs, p.outils_actifs || {}); pl.innerHTML = ''; construirePlanetes(); }).catch(() => {});
}

// Si on ouvre directement le tableau de bord, l'orbe apparaît aussi
fetch("/api/demarrer", { method: "POST" }).catch(() => {});
