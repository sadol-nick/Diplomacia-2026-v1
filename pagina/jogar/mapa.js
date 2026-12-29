// Mapa na tela: fundo, donos, castelos, unidades e setas em um <canvas>, com arrastar, pinça e toque.

const entre = (v, a, b) => Math.min(Math.max(v, a), b);
const escurecer = (cor, t = .45) => '#' + [1, 3, 5].map(i => Math.round(parseInt(cor.slice(i, i + 2), 16) * (1 - t)).toString(16).padStart(2, '0')).join('');
const PERGAMINHO = '#efe5c9', TINTA = '#2b2118', NOVO = '#fbf3e4';

export class Mapa {
  constructor(tela, T, aoTocar) {
    this.tela = tela; this.T = T; this.aoTocar = aoTocar;
    this.c = tela.getContext('2d');
    this.z = .2; this.x = 0; this.y = 0;             // (x, y): canto do mapa na tela, em pixels de CSS
    this.cena = null; this.geo = null; this.pastas = {}; this.icones = new Map();
    this._dedos = new Map();
    this._gestos();
    new ResizeObserver(() => this._medir()).observe(tela);
    this._medir();
  }

  async abrir(pasta) {
    if (this.pasta === pasta) return false;
    this.pastas[pasta] ||= (async () => {
      const [geo, fundo] = await Promise.all([
        window.DIP_DENTRO?.[`geo_${pasta}.json`] ?? fetch(`geo_${pasta}.json`).then(r => { if (!r.ok) throw new Error('mapa'); return r.json(); }),
        new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = window.DIP_DENTRO?.[`fundo_${pasta}.webp`] ?? `fundo_${pasta}.webp`; })]);
      for (const r of Object.values(geo.regioes)) r.p = new Path2D(r.d);
      return { geo, fundo };
    })();
    const { geo, fundo } = await this.pastas[pasta].catch(e => { delete this.pastas[pasta]; throw e; });
    this.pasta = pasta; this.geo = geo; this.fundo = fundo; this.M = this.T.mapas[pasta];
    return true;
  }

  // cena: {estado, setas, opcoes: Set, selecao, pilhados, desalojadas}
  mostrar(cena) { this.cena = cena; this.pedir(); }
  pedir() { this._q ||= requestAnimationFrame(() => { this._q = 0; this._desenhar(); }); }

  // -------------------------------------------------------------- enquadramento
  _medir() {
    const r = this.tela.getBoundingClientRect(), d = Math.min(window.devicePixelRatio || 1, 3);
    if (!r.width || !r.height) return;
    const meio = this.geo && this.W ? this._mapaDe(this.W / 2, this.H / 2) : null;
    this.W = r.width; this.H = r.height; this.d = d;
    this.tela.width = Math.round(r.width * d); this.tela.height = Math.round(r.height * d);
    if (meio) { this.x = this.W / 2 - meio[0] * this.z; this.y = this.H / 2 - meio[1] * this.z; this._prender(); }
    this._desenhar();
  }
  _mapaDe(px, py) { return [(px - this.x) / this.z, (py - this.y) / this.z]; }
  _zmin() { return Math.min(this.W / this.geo.w, this.H / this.geo.h); }
  _prender() {
    this.z = entre(this.z, this._zmin(), 3);
    const { x, y, w, h } = this.geo, z = this.z;
    const eixo = (pos, ini, tam, tela) => tam * z <= tela ? (tela - tam * z) / 2 - ini * z : entre(pos, tela - (ini + tam) * z, -ini * z);
    this.x = eixo(this.x, x, w, this.W); this.y = eixo(this.y, y, h, this.H);
  }
  ampliar(f, px = this.W / 2, py = this.H / 2) {
    const [mx, my] = this._mapaDe(px, py);
    this.z = entre(this.z * f, this._zmin(), 3);
    this.x = px - mx * this.z; this.y = py - my * this.z;
    this._prender(); this.pedir();
  }
  enquadrar(regioes, folga = 170) {
    if (!this.geo || !this.W) return;
    const ps = (regioes || []).map(r => this.geo.regioes[r]).filter(Boolean);
    const g = this.geo;
    let [x0, y0, x1, y1] = [g.x, g.y, g.x + g.w, g.y + g.h];
    if (ps.length) {
      x0 = Math.min(...ps.map(p => p.x)) - folga; x1 = Math.max(...ps.map(p => p.x)) + folga;
      y0 = Math.min(...ps.map(p => p.y)) - folga; y1 = Math.max(...ps.map(p => p.y)) + folga;
    }
    this.z = entre(Math.min(this.W / (x1 - x0), this.H / (y1 - y0)), this._zmin(), 1.4);
    this.x = this.W / 2 - (x0 + x1) / 2 * this.z; this.y = this.H / 2 - (y0 + y1) / 2 * this.z;
    this._prender(); this.pedir();
  }
  // primeira vista: a largura toda do mapa, na altura em que estão as unidades (no celular, o mapa inteiro fica miúdo)
  abrirVista(regioes) {
    if (!this.geo || !this.W) return;
    const g = this.geo, ys = regioes.map(r => g.regioes[r]?.y).filter(y => y !== undefined), meio = ys.length ? (Math.min(...ys) + Math.max(...ys)) / 2 : g.y + g.h / 2;
    this.z = Math.max(this._zmin(), Math.min(this.W / g.w, .6));
    this.x = this.W / 2 - (g.x + g.w / 2) * this.z; this.y = this.H / 2 - meio * this.z;
    this._prender(); this.pedir();
  }
  trazer(regiao) {                                   // só move se a região estiver fora da tela ou pequena demais
    const p = this.geo?.regioes[regiao];
    if (!p) return;
    const px = p.x * this.z + this.x, py = p.y * this.z + this.y;
    if (px > 40 && px < this.W - 40 && py > 40 && py < this.H - 50 && this.z > .3) return;
    this.z = Math.max(this.z, .42);
    this.x = this.W / 2 - p.x * this.z; this.y = this.H / 2 - p.y * this.z;
    this._prender(); this.pedir();
  }

  // -------------------------------------------------------------- gestos
  _gestos() {
    const t = this.tela, d = this._dedos;
    const em = ev => { const r = t.getBoundingClientRect(); return { x: ev.clientX - r.left, y: ev.clientY - r.top }; };
    t.addEventListener('pointerdown', ev => {
      if (!this.geo) return;
      try { t.setPointerCapture(ev.pointerId); } catch { /* ponteiro já solto */ }
      d.set(ev.pointerId, em(ev));
      if (d.size === 1) this._ini = { ...em(ev), t: Date.now(), moveu: false }; else if (this._ini) this._ini.moveu = true;
    });
    t.addEventListener('pointermove', ev => {
      const a = d.get(ev.pointerId);
      if (!a || !this.geo) return;
      const b = em(ev);
      if (d.size === 1) {
        if (!this._ini.moveu && Math.hypot(b.x - this._ini.x, b.y - this._ini.y) < 7) return;
        if (!this._ini.moveu) { this._ini.moveu = true; Object.assign(a, { x: this._ini.x, y: this._ini.y }); }
        this.x += b.x - a.x; this.y += b.y - a.y;
      } else {
        const o = [...d].find(([k]) => k !== ev.pointerId)[1];
        const antes = Math.hypot(a.x - o.x, a.y - o.y) || 1, depois = Math.hypot(b.x - o.x, b.y - o.y) || 1;
        const [mx, my] = this._mapaDe((a.x + o.x) / 2, (a.y + o.y) / 2);
        this.z = entre(this.z * depois / antes, this._zmin(), 3);
        this.x = (b.x + o.x) / 2 - mx * this.z; this.y = (b.y + o.y) / 2 - my * this.z;
      }
      d.set(ev.pointerId, b);
      this._prender(); this.pedir();
    });
    const fim = ev => {
      if (!d.delete(ev.pointerId) || ev.type === 'pointercancel' || d.size || !this._ini || this._ini.moveu) return;
      const p = em(ev), agora = Date.now();
      if (agora - this._ini.t > 700) return;
      if (this._ult && agora - this._ult.t < 320 && Math.hypot(p.x - this._ult.x, p.y - this._ult.y) < 30) {
        this._ult = null;
        return this.ampliar(1.9, p.x, p.y);
      }
      this._ult = { ...p, t: agora };
      this.aoTocar(this.regiaoEm(p.x, p.y));
    };
    t.addEventListener('pointerup', fim);
    t.addEventListener('pointercancel', fim);
    t.addEventListener('wheel', ev => { if (!this.geo) return; ev.preventDefault(); const p = em(ev); this.ampliar(Math.exp(-ev.deltaY * .0016), p.x, p.y); }, { passive: false });
  }

  regiaoEm(px, py) {
    // a peça é maior que a região quando o mapa está longe: primeiro o que o dedo vê, depois a terra embaixo dele
    const alvo = this._pecas?.filter(p => Math.hypot(p.x - px, p.y - py) < Math.max(p.t * .5, 12))
      .sort((a, b) => Math.hypot(a.x - px, a.y - py) - Math.hypot(b.x - px, b.y - py))[0];
    const [mx, my] = this._mapaDe(px, py), op = this.cena?.opcoes;
    let achou = null;
    this.c.save(); this.c.setTransform(1, 0, 0, 1, 0, 0);
    for (const [r, g] of Object.entries(this.geo.regioes)) if (this.c.isPointInPath(g.p, mx, my)) { achou = r; break; }
    this.c.restore();
    if (achou && op?.has(achou)) return achou;         // com uma ordem em andamento, o destino marcado ganha da peça ao lado
    return alvo && !(achou && this.z > .55) ? alvo.r : achou || alvo?.r || null;
  }

  // -------------------------------------------------------------- desenho
  icone(svg, cor, halo) {
    const k = svg.length + cor + halo + svg.slice(200, 260);
    if (this.icones.has(k)) return this.icones.get(k);
    const base = svg.replaceAll('{F}', cor).replaceAll('{K}', TINTA);
    let corpo = base.replace(/^<svg[^>]*>|<\/svg>$/g, '');
    if (halo) corpo = `<g opacity=".9">${corpo.replace(/(fill|stroke)="#[0-9a-fA-F]{6}"/g, `$1="${halo}"`).replaceAll('stroke-width="7"', 'stroke-width="17"').replaceAll('fill="none"', `fill="${halo}"`)}</g>${corpo}`;
    const img = new Image(), out = { ok: null };
    img.onload = () => {
      const o = document.createElement('canvas'); o.width = o.height = 176;
      o.getContext('2d').drawImage(img, 0, 0, 176, 176); out.ok = o; this.pedir();
    };
    img.src = 'data:image/svg+xml,' + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="176" height="176" viewBox="-14 -14 128 128">${corpo}</svg>`);
    this.icones.set(k, out);
    return out;
  }
  cor(reino) { return reino === null || reino === undefined ? this.T.neutro : (this.M.reinos[reino]?.cor || this.T.neutro); }
  escura(reino) { return reino === 'Portugal' ? '#4f4a3e' : reino === null || reino === undefined ? '#3b352b' : escurecer(this.cor(reino)); }

  _ponto(r) {                                          // onde a peça fica na tela; ao lado do Castelo, sem cobri-lo
    const g = this.geo.regioes[r], t = this.M.territorios[r];
    if (!t?.castelo) return [g.x * this.z + this.x, g.y * this.z + this.y];
    // a peça sai do Castelo na direção escolhida no mapa (quase sempre à direita), e de longe se afasta o bastante para não o cobrir
    const [cx, cy] = this.geo.castelos[t.feudo], dx = g.x - cx, dy = g.y - cy, n = Math.hypot(dx, dy) || 1, k = Math.max(this.z, (this.tu + this.tc) * .36 / n);
    return [cx * this.z + this.x + dx * k, cy * this.z + this.y + dy * k];
  }

  _desenhar() {
    const { c, geo, cena, W, H, z } = this;
    if (!W) return;
    c.setTransform(this.d, 0, 0, this.d, 0, 0);
    c.fillStyle = '#9cbdcc'; c.fillRect(0, 0, W, H);
    if (!geo) return;
    if (!this._enq) { this._enq = true; this._prender(); }
    this.tu = entre(44 * this.z + 4, 11, 50); this.tc = entre(34 * this.z + 3, 8, 40);
    const M = this.M, e = cena?.estado;
    const noMapa = () => c.setTransform(this.d * this.z, 0, 0, this.d * this.z, this.d * this.x, this.d * this.y);
    const naTela = () => c.setTransform(this.d, 0, 0, this.d, 0, 0);
    noMapa();
    c.lineJoin = 'round';
    for (const [f, d] of Object.entries(M.feudos)) {
      const dono = e?.donos[f];
      c.fillStyle = c.strokeStyle = !dono ? PERGAMINHO : dono === 'Portugal' ? '#faf7ee' : misturar(this.cor(dono), PERGAMINHO, .18);
      c.lineWidth = 2.5;
      for (const t of d.territorios) { c.fill(geo.regioes[t].p); c.stroke(geo.regioes[t].p); }
    }
    for (const [t, r] of Object.entries(cena?.pilhados || {})) if (geo.regioes[t]) { c.fillStyle = this._hachura(r); c.fill(geo.regioes[t].p); }
    c.imageSmoothingQuality = 'high';
    c.drawImage(this.fundo, geo.x, geo.y, geo.w, geo.h);
    const op = cena?.opcoes;
    if (op?.size) {
      c.fillStyle = 'rgba(255,236,150,.42)'; c.strokeStyle = '#b8860b'; c.lineWidth = Math.max(3, 1.6 / z);
      for (const r of op) if (geo.regioes[r]) { c.fill(geo.regioes[r].p); c.stroke(geo.regioes[r].p); }
    }
    if (cena?.selecao && geo.regioes[cena.selecao]) {
      c.strokeStyle = '#7a2e1d'; c.lineWidth = Math.max(5, 2.6 / z); c.stroke(geo.regioes[cena.selecao].p);
    }
    naTela();
    this._pecas = [];
    if (!e) return;
    for (const [f, [cx, cy]] of Object.entries(geo.castelos)) {
      const i = this.icone(this.T.castelos[e.niveis[f] || 0], this.cor(e.donos[f]), ''), t = this.tc * 1.27;
      const px = cx * this.z + this.x, py = cy * this.z + this.y + 7 * this.z;
      if (px < -30 || py < -30 || px > W + 30 || py > H + 30) continue;
      if (i.ok) c.drawImage(i.ok, px - t / 2, py - t * .87, t, t);
    }
    for (const s of cena.setas || []) this._seta(s);
    for (const u of e.unidades) if (geo.regioes[u.local]) this._peca(u, ...this._ponto(u.local), this.tu, u.local);
    for (const p of cena.desalojadas || []) {
      const [px, py] = this._ponto(p.local), t = this.tu * .8, dx = this.tu * .62, dy = this.tu * .55;
      c.beginPath(); c.arc(px + dx, py + dy, t * .62, 0, 7); c.fillStyle = 'rgba(251,243,228,.8)'; c.fill();
      c.strokeStyle = '#b3261e'; c.lineWidth = 2.5; c.stroke();
      this._peca(p, px + dx, py + dy, t, p.local);
    }
  }

  _peca(u, px, py, t, r) {
    const c = this.c, i = this.icone(this.T.pecas[u.tipo], this.cor(u.reino), '#f6efdc'), k = t * 1.27;
    this._pecas.push({ x: px, y: py, t, r });
    if (px < -40 || py < -40 || px > this.W + 40 || py > this.H + 40) return;
    if (u.passagem) c.globalAlpha = .62;
    if (i.ok) c.drawImage(i.ok, px - k / 2, py - k / 2, k, k);
    c.globalAlpha = 1;
    if (u.merc) {
      const m = Math.max(t * .19, 5), mx = px + t * .4, my = py - t * .4;
      c.beginPath(); c.arc(mx, my, m, 0, 7); c.fillStyle = '#f3d36b'; c.fill(); c.strokeStyle = TINTA; c.lineWidth = 1.2; c.stroke();
      c.fillStyle = TINTA; c.font = `700 ${m * 1.35}px Georgia, serif`; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText('M', mx, my + .5);
    }
  }

  _hachura(reino) {
    const cor = this.escura(reino); this._h ||= {};
    if (!this._h[cor]) {
      const o = document.createElement('canvas'); o.width = o.height = 12; const k = o.getContext('2d');
      k.strokeStyle = cor; k.globalAlpha = .6; k.lineWidth = 3; k.beginPath();
      for (const i of [-12, 0, 12]) { k.moveTo(i, 12); k.lineTo(i + 12, 0); } k.stroke();
      this._h[cor] = this.c.createPattern(o, 'repeat');
    }
    return this._h[cor];
  }

  // s: {de, para, tipo: 'M'|'S'|'C', reino, falhou, passagem, entre: [de, para]}
  _seta(s) {
    if (!this.geo.regioes[s.de] || !this.geo.regioes[s.para]) return;
    const c = this.c, cor = s.falhou ? '#6a6157' : this.escura(s.reino);
    let [x0, y0] = this._ponto(s.de), [x1, y1] = this._ponto(s.para);
    if (s.entre) { const a = this._ponto(s.entre[0]), b = this._ponto(s.entre[1]); x1 = (a[0] + b[0]) / 2; y1 = (a[1] + b[1]) / 2; }
    const n = Math.hypot(x1 - x0, y1 - y0) || 1, ux = (x1 - x0) / n, uy = (y1 - y0) / n, r = this.tu * .5;
    if (n < r * 1.4) return;
    const chega = s.entre ? 2 : Math.min(r, n * .35);
    x0 += ux * r * .7; y0 += uy * r * .7; x1 -= ux * chega; y1 -= uy * chega;
    const larg = entre(this.tu * .11, 2.2, 4.5);
    c.lineCap = 'round';
    c.setLineDash([]); c.strokeStyle = NOVO; c.globalAlpha = .85; c.lineWidth = larg + 3;
    c.beginPath(); c.moveTo(x0, y0); c.lineTo(x1, y1); c.stroke();
    c.globalAlpha = 1; c.strokeStyle = c.fillStyle = cor; c.lineWidth = s.tipo === 'M' ? larg : larg * .7;
    c.setLineDash(s.tipo === 'S' ? [larg * 2.2, larg * 2] : s.tipo === 'C' ? [1, larg * 2.2] : s.falhou ? [larg * 3, larg * 2] : []);
    const ponta = s.tipo === 'M' ? larg * 3.4 : 0;
    c.beginPath(); c.moveTo(x0, y0); c.lineTo(x1 - ux * ponta * .7, y1 - uy * ponta * .7); c.stroke();
    c.setLineDash([]);
    if (s.tipo === 'M' && !s.falhou) {
      c.beginPath(); c.moveTo(x1, y1);
      c.lineTo(x1 - ux * ponta - uy * ponta * .55, y1 - uy * ponta + ux * ponta * .55);
      c.lineTo(x1 - ux * ponta + uy * ponta * .55, y1 - uy * ponta - ux * ponta * .55); c.closePath(); c.fill();
    } else if (s.falhou && s.tipo === 'M') {
      const k = larg * 1.7; c.lineWidth = larg; c.beginPath();
      c.moveTo(x1 - k, y1 - k); c.lineTo(x1 + k, y1 + k); c.moveTo(x1 + k, y1 - k); c.lineTo(x1 - k, y1 + k); c.stroke();
    } else { c.beginPath(); c.arc(x1, y1, larg * 1.1, 0, 7); c.fill(); }
  }
}

function misturar(a, b, t) {
  return '#' + [1, 3, 5].map(i => Math.round(parseInt(a.slice(i, i + 2), 16) * (1 - t) + parseInt(b.slice(i, i + 2), 16) * t).toString(16).padStart(2, '0')).join('');
}
