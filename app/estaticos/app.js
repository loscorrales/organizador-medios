"use strict";
/* Organizador de medios — interfaz web (sin dependencias). */

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const ICONOS = {
  inicio: '<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
  historial: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  ajustes: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  registro: '<path d="M4 5h16M4 10h16M4 15h10M4 20h7"/>',
  salir: '<path d="M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4M10 17l5-5-5-5M15 12H3"/>',
  carpeta: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  mas: '<path d="M12 5v14M5 12h14"/>',
  ojo: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  play: '<path d="M7 5l12 7-12 7z"/>',
  lapiz: '<path d="M4 20h4L19 9l-4-4L4 16z"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
  peli: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 4v16M17 4v16M3 9h4M3 15h4M17 9h4M17 15h4"/>',
  mover: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  enlace: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
  copiar: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a1 1 0 0 1 1-1h10"/>',
  musica: '<path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/>',
  subtitulos: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 14h5M15 14h2M7 10.5h2M12 10.5h5"/>',
  nombres: '<path d="M4 7V5h16v2M12 5v14M9 19h6"/>',
  plex: '<path d="M8 4l8 8-8 8"/>',
  telegram: '<path d="M21 4L3 11l6 2.5L18 7l-6.5 7.5L12 20l3-3.5 4 2.5z"/>',
  descargas: '<path d="M12 4v11M7 11l5 5 5-5M4 20h16"/>',
  biblioteca: '<path d="M5 4v16M9 4v16M13 4.500l4.500 15.300M5 4h4M5 20h4"/>',
  archivos: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M9 13h6"/>',
  torrents: '<path d="M7 4v13M4 14l3 3 3-3M17 20V7M14 10l3-3 3 3"/>',
  hoja: '<path d="M5 19c0-9 5-14 15-14 0 10-5 15-14 15M5 20c2-5 5-8 9-10"/>',
  campana: '<path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 21h4"/>',
  candado: '<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
  flecha: '<path d="M9 6l6 6-6 6"/>',
  reloj: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
  discos: '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
  disco: '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
  pausa: '<path d="M8 5v14M16 5v14"/>',
  escudo: '<path d="M12 3l8 3v6c0 5-3.500 8-8 9-4.500-1-8-4-8-9V6z"/>',
  movil: '<rect x="7" y="3" width="10" height="18" rx="2"/><path d="M11 18h2"/>',
  grafica: '<path d="M4 20h16M7 16v-5M12 16V6M17 16v-8"/>',
  subir: '<path d="M12 19V5M5 12l7-7 7 7"/>',
  libro: '<path d="M12 6c-2-1.5-5-2-8-1.5v13c3-.5 6 0 8 1.5 2-1.5 5-2 8-1.5v-13c-3-.5-6 0-8 1.5zM12 6v13"/>',
  fuentes: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l5 5"/>',
  anime: '<path d="M12 3l2.7 5.6 6.1.8-4.5 4.2 1.1 6.1L12 16.8 6.6 19.7l1.1-6.1L3.2 9.4l6.1-.8z"/>',
  cuatrok: '<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M8 9v3h3M11 9v6M14 9v6M17.500 9L14 12l3.500 3"/>',
  deshacer: '<path d="M9 14L4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/>',
};
const icono = (n) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${ICONOS[n] || ""}</svg>`;

const MODOS = {
  mover: { nombre: "Mover", icono: "mover", texto: "Quita los archivos de Descargas y los coloca en la biblioteca. Los torrents dejan de compartirse." },
  mover_y_enlazar: { nombre: "Mover y dejar acceso directo", icono: "mover", texto: "Como FileBot: el archivo va a la biblioteca y en Descargas queda un acceso directo. Es más delicado: si luego mueves o renombras la película, el torrent deja de compartirse." },
  enlace_duro: { nombre: "Seguir compartiendo", icono: "enlace", texto: "El mismo archivo aparece en los dos sitios sin ocupar el doble. Download Station ve un archivo normal y sigue compartiendo. Solo funciona dentro del mismo disco.", chip: "recomendado si compartes" },
  copiar: { nombre: "Copiar", icono: "copiar", texto: "Deja el original y hace una copia en la biblioteca. Ocupa el doble de espacio." },
  enlace_simbolico: { nombre: "Acceso directo en la biblioteca", icono: "enlace", texto: "La biblioteca apunta a Descargas. Si borras la descarga, pierdes el archivo." },
};
const ESTADOS = {
  listo: ["verde", "Listo"], revisar: ["ambar", "Revisar"], existe: ["gris", "Ya existe"],
  error: ["rojo", "Error"], sin_destino: ["gris", "Sin destino"], hecho: ["verde", "Hecho"], reparado: ["azul", "Reparado"], deshecho: ["gris", "Deshecho"],
};
const DIAS = ["L", "M", "X", "J", "V", "S", "D"];

const FUENTES = { tmdb: "TMDB", tvdb: "TheTVDB", tvmaze: "TVmaze", omdb: "OMDb (IMDb)", anidb: "AniDB", acoustid: "AcoustID (huella de audio)", musicbrainz: "MusicBrainz", etiquetas: "Etiquetas del archivo" };
const DESTINOS = [["destino_peliculas", "Películas"], ["destino_peliculas_4k", "Películas 4K"], ["destino_series", "Series"], ["destino_anime", "Anime"], ["destino_musica", "Música"], ["destino_iso", "Discos ISO"], ["destino_libros", "Libros"], ["destino_audiolibros", "Audiolibros"], ["destino_comics", "Cómics"]];

const NOMBRES_MODO = { enlace_duro: "Enlace duro (recomendado con torrents)", mover_y_enlazar: "Mover y dejar acceso directo en Descargas", mover: "Mover", copiar: "Copiar (ocupa el doble)", enlace_simbolico: "Acceso directo en la biblioteca" };
const extras = () => (estado.resumen && estado.resumen.extras) || [];

const estado = { vista: "inicio", resumen: null, ajustes: null, sondeo: null };

/* ---------- utilidades ---------- */
async function api(metodo, ruta, datos) {
  const opciones = { method: metodo, headers: {} };
  if (datos !== undefined) {
    opciones.headers["Content-Type"] = "application/json";
    opciones.body = JSON.stringify(datos);
  }
  const r = await fetch(ruta, opciones);
  let cuerpo = {};
  try { cuerpo = await r.json(); } catch { /* sin cuerpo */ }
  if (r.status === 401 && !ruta.startsWith("/api/entrar")) { pintarAcceso(true); throw new Error("Sesión caducada"); }
  if (!r.ok) throw new Error(cuerpo.error || `Error ${r.status}`);
  if (metodo !== "GET") recordado.clear();
  return cuerpo;
}

// Enseña al momento lo último que se sabe y lo cambia cuando llega lo nuevo, salvo que ya estés eligiendo algo.
const recordado = new Map();
const espera = (ms) => new Promise((bien) => setTimeout(bien, ms));
async function alMomento(caja, ruta, pintar) {
  let antes = "", tocada = false;
  const huella = (d) => JSON.stringify({ ...d, actualizando: 0 });
  const poner = (d) => { const h = huella(d); if (h === antes || tocada || !caja.isConnected) return; antes = h; pintar(d); };
  ["change", "click"].forEach((e) => caja.addEventListener(e, () => (tocada = true), { once: true, capture: true }));
  if (recordado.has(ruta)) poner(recordado.get(ruta));
  for (let i = 0; i < 400 && caja.isConnected; i++) {
    let d;
    try { d = await api("GET", ruta); }
    catch (e) { if (!antes && caja.isConnected) caja.innerHTML = `<div class="aviso ambar">${icono("info")}<p>${esc(e.message)}</p></div>`; return; }
    if (!d.calculando) { recordado.set(ruta, d); poner(d); if (!d.actualizando) return; }
    await espera(d.calculando ? 1000 : 1500);
  }
}

// Sencillo o Avanzado: vale para Torrents y Archivos y se recuerda.
const tema = () => { try { return localStorage.getItem("tema") || ""; } catch { return ""; } };
const ponerTema = (t) => {
  if (t === "hora") { const h = new Date().getHours(); t = h >= 21 || h < 8 ? "oscuro" : "claro"; }
  if (t) document.documentElement.dataset.tema = t; else delete document.documentElement.dataset.tema;
};
setInterval(() => { if (tema() === "hora") ponerTema("hora"); }, 600000);
ponerTema(tema());
const avanzada = () => !!(estado.resumen || {}).avanzada;
const selectorVista = () => `<div class="segmento" role="group" aria-label="Cuánto quieres ver">${[["", "Sencillo"], ["1", "Avanzado"]].map(([v, n]) => `<button data-modo-vista="${v}" class="${!!v === avanzada() ? "si" : ""}" aria-pressed="${!!v === avanzada()}">${n}</button>`).join("")}</div>`;
const activarVista = (v, volver) => $$("[data-modo-vista]", v).forEach((b) => (b.onclick = async () => {
  const si = !!b.dataset.modoVista;
  if (si === avanzada()) return;
  $$("[data-modo-vista]", v).forEach((x) => x.classList.toggle("si", x === b));
  try { await api("PUT", "/api/ajustes", { vista_avanzada: si }); } catch (e) { return aviso(e.message, true); }
  estado.resumen = { ...estado.resumen, avanzada: si };
  if (v.isConnected) volver();
}));

function aviso(texto, error = false) {
  const t = document.createElement("div");
  t.className = "tostada" + (error ? " error" : "");
  t.textContent = texto;
  $("#avisos").append(t);
  setTimeout(() => t.remove(), error ? 6500 : 3500);
}

const tamano = (b) => {
  if (b == null) return "";
  const u = ["B", "KB", "MB", "GB", "TB"]; let i = 0;
  while (b >= 1024 && i < u.length - 1) { b /= 1024; i++; }
  return `${b.toLocaleString("es-ES", { maximumFractionDigits: i >= 3 ? 1 : 0 })} ${u[i]}`;
};
function fecha(seg, relativa = true) {
  if (!seg) return "—";
  const d = new Date(seg * 1000), ahora = new Date();
  const hora = d.toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" });
  const dif = (d - ahora) / 1000;
  if (relativa && Math.abs(dif) < 3600) {
    const m = Math.max(1, Math.round(Math.abs(dif) / 60));
    return dif > 0 ? `dentro de ${m} min` : `hace ${m} min`;
  }
  const hoy = new Date(ahora); hoy.setHours(0, 0, 0, 0);
  const dia = new Date(d); dia.setHours(0, 0, 0, 0);
  const dias = Math.round((dia - hoy) / 86400000);
  if (dias === 0) return `hoy a las ${hora}`;
  if (dias === 1) return `mañana a las ${hora}`;
  if (dias === -1) return `ayer a las ${hora}`;
  return `${d.toLocaleDateString("es-ES", { day: "numeric", month: "short" })}, ${hora}`;
}
const chipEstado = (e) => { const [c, t] = ESTADOS[e] || ["gris", e]; return `<span class="chip ${c}">${esc(t)}</span>`; };
function relativa(ruta, bases) {
  for (const b of bases) if (b && ruta && ruta.startsWith(b + "/")) return ruta.slice(b.length + 1);
  return ruta;
}
function textoResumen(r) {
  if (!r) return "Sin ejecutar todavía";
  const p = [];
  if (r.hechos) p.push(`${r.hechos} ordenado${r.hechos > 1 ? "s" : ""}`);
  if (r.subtitulos) p.push(`${r.subtitulos} subtítulo${r.subtitulos > 1 ? "s" : ""}`);
  if (r.revisar) p.push(`${r.revisar} por revisar`);
  if (r.errores) p.push(`${r.errores} con error`);
  if (r.esperando) p.push(`${r.esperando} descargándose`);
  return p.length ? p.join(" · ") : "Nada nuevo";
}

/* ---------- modales ---------- */
function abrirModal(html, clase = "") {
  const capa = $("#capa-modal");
  capa.innerHTML = `<div class="fondo-modal"><div class="modal ${clase}" role="dialog" aria-modal="true">${html}</div></div>`;
  const fondo = $(".fondo-modal", capa);
  fondo.addEventListener("mousedown", (e) => { if (e.target === fondo) cerrarModal(); });
  $$("[data-cerrar]", capa).forEach((b) => b.addEventListener("click", cerrarModal));
  return $(".modal", capa);
}
function cerrarModal() { $("#capa-modal").innerHTML = ""; }
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  const encima = $$("body > .fondo-modal");  // selector de carpetas o corrección abiertos encima
  if (encima.length) encima[encima.length - 1].remove();
  else if ($("#capa-modal").innerHTML) cerrarModal();
});

function confirmar(titulo, texto, boton = "Aceptar", peligro = false) {
  return new Promise((resolver) => {
    const m = abrirModal(`<header><h2>${esc(titulo)}</h2></header><div class="cuerpo"><p class="suave">${esc(texto)}</p></div>
      <footer><button class="boton" data-no>Cancelar</button><button class="boton ${peligro ? "peligro" : "primario"}" data-si>${esc(boton)}</button></footer>`, "estrecho");
    $("[data-no]", m).onclick = () => { cerrarModal(); resolver(false); };
    $("[data-si]", m).onclick = () => { cerrarModal(); resolver(true); };
  });
}

// Igual que confirmar, pero antes enseña qué pasaría con cada archivo. Devuelve si se sigue adelante.
const lineasPrueba = (l) => `<div class="prueba-lista">${l.map((x) => `<div class="${x.problema ? "mal" : ""}"><b>${esc(x.nombre)}</b><small>${x.problema ? `No se puede: ${esc(x.problema)}` : esc(x.texto)}</small></div>`).join("")}</div>`;
function probar(que, elegidos, titulo, nota, boton, peligro = false) {
  return new Promise((resolver) => {
    const m = abrirModal(`<header><div><h2>${esc(titulo)}</h2><p class="suave">Nada se ha tocado todavía.</p></div></header><div class="cuerpo pila" id="prueba">${cargando}<p class="suave">Comprobando cada archivo…</p></div>
      <footer><button class="boton" data-no>Cancelar</button><button class="boton ${peligro ? "peligro" : "primario"}" data-si disabled>${esc(boton)}</button></footer>`, "medio");
    const si = $("[data-si]", m), fin = (v) => { cerrarModal(); resolver(v); };
    $("[data-no]", m).onclick = () => fin(false);
    si.onclick = () => fin(true);
    api("POST", `/api/simular/${que}`, { elegidos }).then(({ lineas }) => {
      if (!m.isConnected) return;
      const bien = lineas.filter((x) => !x.problema), mal = lineas.filter((x) => x.problema);
      $("#prueba", m).innerHTML = `${mal.length ? `<div class="aviso ambar">${icono("info")}<p>${mal.length} no se ${mal.length === 1 ? "puede" : "pueden"} y se ${mal.length === 1 ? "queda" : "quedan"} como ${mal.length === 1 ? "está" : "están"}.</p></div>` : ""}${lineas.length ? lineasPrueba([...mal, ...bien]) : '<p class="suave">Se quedan todas como están y no se vuelve a preguntar.</p>'}${nota ? `<p class="suave">${esc(nota)}</p>` : ""}`;
      si.disabled = lineas.length > 0 && !bien.length;
      if (bien.length && mal.length) si.textContent = `${boton} ${bien.length}`;
    }).catch((e) => { if (m.isConnected) $("#prueba", m).innerHTML = `<p class="suave">${esc(e.message)}</p>`; });
  });
}

/* ---------- acceso ---------- */
function pintarAcceso(configurada) {
  clearInterval(estado.sondeo);
  $("#app").innerHTML = `<div class="acceso"><form class="tarjeta" id="form-acceso">
      <img src="/estaticos/icono.svg" alt="">
      <div><h1>${configurada ? "Hola de nuevo" : "Bienvenido"}</h1>
      <p class="suave" style="margin-top:6px">${configurada ? "Escribe la contraseña para entrar." : "Es la primera vez. Elige una contraseña para proteger la web (mínimo 8 caracteres)."}</p></div>
      <label class="campo">Contraseña<input type="password" name="contrasena" autocomplete="${configurada ? "current-password" : "new-password"}" required autofocus></label>
      ${configurada ? "" : '<label class="campo">Repítela<input type="password" name="repetir" autocomplete="new-password" required></label>'}
      <button class="boton primario" type="submit">${configurada ? "Entrar" : "Crear contraseña y entrar"}</button>
    </form></div>`;
  const form = $("#form-acceso");
  form.onsubmit = async (e) => {
    e.preventDefault();
    const f = new FormData(form);
    if (!configurada && f.get("contrasena") !== f.get("repetir")) return aviso("Las contraseñas no coinciden.", true);
    try {
      const r = await api("POST", configurada ? "/api/entrar" : "/api/primera-vez", { contrasena: f.get("contrasena"), codigo: f.get("codigo") || "" });
      if (r.falta_codigo) {                                    // tiene la doble verificación puesta
        form.contrasena.closest("label").insertAdjacentHTML("afterend", '<label class="campo">Código de tu app<input type="text" name="codigo" inputmode="numeric" autocomplete="one-time-code" maxlength="20" required><span class="ayuda">Los 6 números que salen ahora, o uno de repuesto.</span></label>');
        return form.codigo.focus();
      }
      iniciar();
    } catch (err) { aviso(err.message, true); if (form.codigo) { form.codigo.value = ""; form.codigo.focus(); } }
  };
}

/* ---------- marco ---------- */
// Los interruptores generales. Hasta saber cuáles hay, se enseña todo menos lo opcional.
const usa = (que) => ((estado.resumen || {}).modulos || { ordenar: true, torrents: true, ficheros: true, discos: true })[que] || false;
const pintarMenu = () => $$(".nav[data-vista]").forEach((b) => (b.hidden = { torrents: !usa("torrents"), archivos: !usa("ficheros"), biblioteca: !usa("archivos"), registro: !usa("registro"), discos: !usa("discos") }[b.dataset.vista] || false));

function pintarMarco() {
  const navs = [["inicio", "Inicio"], ["torrents", "Torrents"], ["archivos", "Archivos"], ["biblioteca", "Biblioteca"], ["historial", "Historial"], ["discos", "Discos"], ["registro", "Registro"], ["ajustes", "Ajustes"]];
  $("#app").innerHTML = `<div class="marco">
    <aside class="lateral">
      <div class="marca"><img src="/estaticos/icono.svg" alt=""><div>Organizador<small>de medios${estado.version ? ` · v${esc(estado.version)}` : ""}</small></div></div>
      ${navs.map(([id, t]) => `<button class="nav" data-vista="${id}">${icono(id)}${t}</button>`).join("")}
      <div class="pie"><button class="nav" id="salir">${icono("salir")}Cerrar sesión</button></div>
    </aside>
    <main class="contenido" id="vista"></main></div>`;
  $$("[data-vista]").forEach((b) => (b.onclick = () => irA(b.dataset.vista)));
  $("#salir").onclick = async () => { await api("POST", "/api/salir", {}); pintarAcceso(true); };
}

function irA(vista) {
  estado.vista = vista;
  $$("[data-vista]").forEach((b) => b.classList.toggle("activa", b.dataset.vista === (vista === "nombres" || (vista === "registro" && !usa("registro")) ? "ajustes" : vista)));
  ({ inicio: vistaInicio, torrents: vistaTorrents, archivos: vistaArchivos, biblioteca: vistaBiblioteca, historial: vistaHistorial, nombres: vistaNombres, ajustes: vistaAjustes, registro: vistaRegistro, discos: vistaDiscos }[vista])();
}

/* ---------- inicio ---------- */
async function cargarResumen() {
  estado.resumen = await api("GET", "/api/resumen");
  pintarMenu();
  return estado.resumen;
}

async function vistaInicio() {
  const v = $("#vista");
  if (!estado.resumen) v.innerHTML = '<p class="suave">Cargando…</p>';
  try { await cargarResumen(); } catch (e) { return; }
  if (estado.vista !== "inicio") return;
  const r = estado.resumen;
  const todo = avanzada();
  v.innerHTML = `
    <div class="cabecera junta"><h1>Inicio</h1>${selectorVista()}</div>
    <div class="pila">
      ${r.nueva ? `<details class="aviso nueva-version"><summary>${icono("info")}<b>Hay versión nueva: ${esc(r.nueva.version)}</b></summary><ul>${r.nueva.cambios.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>${r.actualizando ? '<p class="suave">Actualizando… La página se recargará sola.</p>' : r.actualizable ? `<div class="fila"><button class="boton primario pequeno" id="actualizar-app">${icono("subir")}Actualizar ahora</button></div>${r.error_actualizar ? `<p class="suave">La última vez no se pudo: ${esc(r.error_actualizar)}</p>` : ""}` : `<p class="suave">Para actualizar desde aquí, conecta Portainer.</p><div class="fila"><button class="boton pequeno" id="conectar-portainer">Conectar Portainer</button></div>`}</details>` : ""}
      ${r.mudanza ? `<div class="aviso ambar">${icono("mover")}<p style="flex:1">Mudanza de torrents a medias: lo automático espera a que termine.</p><button class="boton pequeno" data-mudanza>Ver</button></div>` : ""}
      ${r.pausa ? `<div class="aviso ambar">${icono("pausa")}<p style="flex:1"><b>Todo en pausa</b> hasta el ${esc(new Date(r.pausa * 1000).toLocaleString("es-ES", { weekday: "short", hour: "2-digit", minute: "2-digit" }))}. Los torrents siguen compartiendo.</p><button class="boton primario pequeno" id="reanudar-todo">Reanudar</button></div>` : ""}
      ${usa("ordenar") ? "" : `<div class="aviso ambar">${icono("info")}<p style="flex:1">Ordenar está apagado: las tareas solo se ejecutan si las lanzas tú.</p><button class="boton pequeno" id="encender">Ajustes</button></div>`}
      ${r.avisos.map((a) => `<div class="aviso ambar">${icono("info")}<p>${esc(a)}</p></div>`).join("")}
      ${r.espacio.length ? `<div class="aviso ambar">${icono("info")}<p>${r.espacio.map(esc).join("<br>")}</p></div>` : ""}
      ${franjaTorrents(r.torrents)}
      <div id="pendiente">${estado.pendiente || ""}</div>
      <form class="buscador-todo" id="buscar-todo"><input type="search" name="q" placeholder="Buscar en todo: películas, series, libros, torrents…" aria-label="Buscar en todo"></form>
      <div class="fila atajos">${r.tareas[0] ? `<button class="boton" data-atajo="ordenar">${icono("reloj")}Ordenar ahora</button>` : ""}${usa("ficheros") ? `<button class="boton" data-atajo="limpiar">${icono("carpeta")}Limpiar Descargas</button>` : ""}${usa("torrents") ? `<span id="arreglar"><button class="boton" id="arreglalo">${icono("ojo")}Arréglalo todo</button></span>` : ""}${r.pausa ? "" : `<button class="boton" id="pausar-todo">${icono("pausa")}Pausar todo</button>`}</div>
      <div id="en-curso"></div>
      ${r.tareas.length ? (todo ? `<div class="rejilla dos">${r.tareas.map(tarjetaTarea).join("")}</div>` : `<div class="tarjeta">${r.tareas.map(filaTarea).join("")}</div>`) : ""}
      ${todo || !r.tareas.length ? `<div><button class="boton ${r.tareas.length ? "" : "primario"}" id="nueva">${icono("mas")}Nueva tarea</button></div>` : ""}
      <div class="tarjeta"><div class="fila entre" style="padding:16px 18px 6px"><h2>Últimos movimientos</h2>
        <button class="boton fantasma pequeno" id="ver-historial">Ver todo</button></div>
        ${r.recientes.length ? `<div class="lista">${todo ? r.recientes.map(filaOperacion).join("") : r.recientes.slice(0, 5).map((o) => `<div class="torrent fino"><div><b>${esc(o.titulo || "")}</b><small>${esc(fecha(o.fecha))}</small></div>${o.estado === "hecho" ? "" : chipEstado(o.estado)}</div>`).join("")}</div>`
          : `<div class="vacio">${icono("peli")}<p>Todavía no se ha ordenado nada.</p></div>`}
      </div>
    </div>`;
  pintarEnCurso();
  if ($("#ver-torrents")) $("#ver-torrents").onclick = () => irA(r.torrents.sin_archivo ? "archivos" : "torrents");
  activarVista(v, vistaInicio);
  if ($("#arreglalo")) $("#arreglalo").onclick = arreglarTodo;
  if ($("#pausar-todo")) $("#pausar-todo").onclick = pausarTodo;
  if ($("#reanudar-todo")) $("#reanudar-todo").onclick = () => ponerPausa(0);
  $$("[data-mudanza]", v).forEach((b) => (b.onclick = verMudanza));
  $("#buscar-todo").onsubmit = (e) => { e.preventDefault(); buscarTodo(e.target.q.value); };
  $$("[data-atajo]", v).forEach((b) => (b.onclick = async () => {
    if (b.dataset.atajo === "limpiar") return abrirSeccion("limpiar");
    try { await api("POST", `/api/tareas/${r.tareas[0].id}/ejecutar`, {}); aviso("Ordenando…"); vigilar(); } catch (e) { aviso(e.message, true); }
  }));
  if ($("#nueva")) $("#nueva").onclick = () => editarTarea();
  if ($("#actualizar-app")) $("#actualizar-app").onclick = (e) => actualizarApp(e.currentTarget);
  if ($("#conectar-portainer")) $("#conectar-portainer").onclick = async () => { try { abrirPanel("portainer", await api("GET", "/api/ajustes")); } catch (e) { aviso(e.message, true); } };
  if ($("#encender")) $("#encender").onclick = () => irA("ajustes");
  $("#ver-historial").onclick = () => irA("historial");
  $$("[data-editar]").forEach((b) => (b.onclick = () => editarTarea(r.tareas.find((t) => t.id === b.dataset.editar))));
  $$("[data-previa]").forEach((b) => (b.onclick = () => vistaPrevia(r.tareas.find((t) => t.id === b.dataset.previa))));
  $$("[data-ejecutar]").forEach((b) => (b.onclick = () => ejecutar(r.tareas.find((t) => t.id === b.dataset.ejecutar))));
  activarDeshacer(v, vistaInicio);
  pintarPendiente();
}

async function ponerPausa(horas) {
  try { await api("POST", "/api/pausa", { horas }); } catch (e) { return aviso(e.message, true); }
  cerrarModal(); aviso(horas ? "En pausa. Los torrents siguen compartiendo." : "En marcha otra vez.");
  irA(estado.vista);
}
function pausarTodo() {
  const m = abrirModal(`<header><h2>Pausar todo</h2><button class="boton fantasma" data-cerrar aria-label="Cerrar">✕</button></header>
    <div class="cuerpo pila"><p class="suave">Ni ordena, ni mueve, ni limpia, ni arregla nada por su cuenta. Lo que hagas tú a mano sí funciona, y los torrents siguen compartiendo. Se reanuda solo.</p>
    <div class="rejilla-horas">${[[1, "1 hora"], [4, "4 horas"], [12, "12 horas"], [24, "1 día"], [72, "3 días"], [168, "1 semana"]].map(([h, n]) => `<button class="boton" data-h="${h}">${n}</button>`).join("")}</div></div>`, "estrecho");
  $$("[data-h]", m).forEach((b) => (b.onclick = () => ponerPausa(+b.dataset.h)));
}

// Lo que merece la pena mirar hoy. Llega después: calcularlo puede tardar.
async function pintarPendiente() {
  const ir = () => $$("#pendiente [data-ir]").forEach((b) => (b.onclick = () => {
    const [que, panel] = b.dataset.ir.split(":");
    if (que === "ajustes") return irA("ajustes");
    if (que !== "ajuste") return abrirSeccion(que);
    irA("ajustes");
    if (panel === "gestor") return verGestor();
    api("GET", "/api/ajustes").then((a) => abrirPanel(panel, a)).catch((e) => aviso(e.message, true));
  }));
  ir();
  let l;
  try { l = (await api("GET", "/api/pendiente")).pendiente; } catch { return; }
  const html = l.length ? `<h3 class="grupo">Pendiente</h3><div class="tarjeta ajustes">${l.map((x) => `<button class="ajuste" data-ir="${esc(x.ir)}"><span class="cuerpo-ajuste"><b>${esc(x.texto)}</b></span><span class="ir">${icono("flecha")}</span></button>`).join("")}</div>` : "";
  if (!$("#pendiente") || html === estado.pendiente) return;
  estado.pendiente = $("#pendiente").innerHTML = html;
  ir();
}

/* ---------- buscar torrents: opcional, solo con un tracker UNIT3D configurado ---------- */
const cajaBuscar = (texto = "") => `<form class="fila con-boton buscar-todo" role="search"><input type="search" name="texto" value="${esc(texto)}" placeholder="Busca torrents: Dune 2160p" aria-label="Buscar torrents en tu tracker" autocomplete="off"><button class="boton" aria-label="Buscar">${icono("fuentes")}</button></form>`;
const activarBuscar = (raiz) => { const f = $(".buscar-todo", raiz); if (f) f.onsubmit = (e) => { e.preventDefault(); const t = f.texto.value.trim(); if (t.length > 1) vistaBuscarTorrents(t); }; };

// Busca en el tracker y baja lo elegido. Los filtros no vuelven a preguntar: trabajan sobre lo encontrado.
async function vistaBuscarTorrents(texto) {
  const v = $("#vista");
  v.innerHTML = `<button class="volver" id="atras">‹ Volver</button>${cajaBuscar(texto)}<div id="hallado" class="pila">${cargando}</div>`;
  $("#atras").onclick = () => irA(estado.vista);
  activarBuscar(v);
  const caja = $("#hallado");
  let l;
  try { l = (await api("GET", "/api/torrents/buscar?texto=" + encodeURIComponent(texto))).torrents; } catch (e) { if (caja.isConnected) caja.innerHTML = sinNada(esc(e.message)); return; }
  if (!caja.isConnected) return;
  if (!l.length) { caja.innerHTML = sinNada("No hay nada en el tracker con eso. Prueba solo con el título."); return; }
  const calidades = [...new Set(l.map((t) => t.resolucion).filter(Boolean))].sort((a, b) => parseInt(b) - parseInt(a));
  const trackers = [...new Set(l.map((t) => t.tracker).filter(Boolean))];
  const casilla = (id, n, hay) => (hay ? `<label class="marcar"><input type="checkbox" data-filtro="${id}">${n}</label>` : "");
  caja.innerHTML = `<div class="fila filtros-t">${calidades.length > 1 ? `<select id="f-calidad" aria-label="Calidad"><option value="">Todas las calidades</option>${calidades.map((c) => `<option>${esc(c)}</option>`).join("")}</select>` : ""}
      ${trackers.length > 1 ? `<select id="f-tracker" aria-label="Tracker"><option value="">Todos los trackers</option>${trackers.map((t) => `<option>${esc(t)}</option>`).join("")}</select>` : ""}
      <select id="f-orden" aria-label="Orden"><option value="">Mejor primero</option><option value="semillas">Más semillas</option><option value="fecha">Más nuevos</option><option value="tamano">Menor tamaño</option></select>
      ${casilla("castellano", "En castellano", l.some((t) => t.castellano) && !l.every((t) => t.castellano))}${casilla("freeleech", "Freeleech", l.some((t) => t.freeleech))}</div><p class="suave nota-lista" id="cuantos-t"></p><div class="tarjeta" id="lista-t"></div>`;
  const pintar = () => {
    const c = $("#f-calidad", caja), de = $("#f-tracker", caja), o = $("#f-orden", caja).value, pide = $$("[data-filtro]:checked", caja).map((x) => x.dataset.filtro);
    const ver = l.filter((t) => (!c || !c.value || t.resolucion === c.value) && (!de || !de.value || t.tracker === de.value) && pide.every((p) => t[p]));
    if (o) ver.sort((a, b) => (o === "tamano" ? a.tamano - b.tamano : a[o] < b[o] ? 1 : a[o] > b[o] ? -1 : 0));
    $("#cuantos-t", caja).textContent = `${ver.length}${ver.length === 1 ? " torrent" : " torrents"}${l.length >= 100 ? ". Cada tracker da 100 como mucho: afina con el año o la calidad" : ""}. Lo que descargues cuenta para tu ratio.`;
    $("#lista-t", caja).innerHTML = ver.map((t) => `<div class="torrent hallado-t">${t.poster ? `<img src="${esc(t.poster.replace("/t/p/w500/", "/t/p/w92/"))}" alt="" loading="lazy">` : ""}<div><b>${esc(t.nombre)}</b>
      <small>${[t.tracker, t.tipo, t.resolucion, tamano(t.tamano), t.semillas ? `${t.semillas} semilla${t.semillas === 1 ? "" : "s"}` : "sin semillas", t.fecha && new Date(t.fecha).toLocaleDateString("es-ES")].filter(Boolean).map(esc).join(" · ")}</small>
      <small>${t.castellano ? "" : '<span class="chip gris">Quizá sin castellano</span> '}${t.freeleech ? '<span class="chip verde">Freeleech</span> ' : ""}${t.tengo.length ? `<span class="chip ambar">Ya la tienes en ${esc(t.tengo.join(" y ").replace("?", "otra calidad"))}</span>` : ""}</small></div>
      ${t.puesto ? '<span class="chip azul">En Download Station</span>' : `<button class="boton pequeno" data-bajar-t="${esc(t.id)}">Descargar</button>`}</div>`).join("") || `<div class="vacio"><p>Ninguno con esos filtros.</p></div>`;
    $$("[data-bajar-t]", caja).forEach((b) => (b.onclick = async () => {
      const t = l.find((x) => x.id === b.dataset.bajarT);
      if (!(await confirmar("¿Descargar este torrent?", `${t.nombre}\n\n${tamano(t.tamano)}${t.freeleech ? ", freeleech: no cuentan como descarga." : " que cuentan como descarga en tu tracker."}${t.semillas ? "" : "\nNo tiene semillas: puede que no baje."}${t.tengo.length ? "\nYa tienes esta película. La que tienes no se toca." : ""}`, "Descargar"))) return;
      b.disabled = true;
      try { await api("POST", "/api/tracker", { id: t.id, tamano: t.tamano }); t.puesto = true; aviso("Añadido a Download Station. Al terminar se ordena solo."); pintar(); } catch (e) { aviso(e.message, true); b.disabled = false; }
    }));
  };
  caja.onchange = pintar;
  pintar();
}

function franjaTorrents(d) {
  if (!d) return "";
  if (d.error) return `<div class="franja mal">${icono("hoja")}<div><b>No se puede consultar Download Station</b><span>${esc(d.error)}</span></div></div>`;
  const mal = d.parados;
  return `<div class="franja ${mal ? "mal" : ""}">${icono("hoja")}<div><b>${d.compartiendo} compartiendo${d.descargando ? ` · ${d.descargando} descargando` : ""}</b>
    <span>${mal ? `${mal} ${mal > 1 ? "necesitan" : "necesita"} atención` : "Todo en orden"}${d.visto ? ` · revisado ${esc(fecha(d.visto))}` : ""}</span></div>
    <button class="boton pequeno" id="ver-torrents">${mal ? "Revisar" : "Ver"}</button></div>`;
}

// Un nombre, en todas partes.
async function buscarTodo(texto) {
  if ((texto || "").trim().length < 2) return;
  const m = abrirModal(`<header><div><h2>«${esc(texto)}»</h2></div><button class="boton fantasma" data-cerrar aria-label="Cerrar">✕</button></header><div class="cuerpo pila" id="todo-r">${cargando}</div>`, "medio");
  $$("[data-cerrar]", m).forEach((b) => (b.onclick = cerrarModal));
  let d;
  try { d = await api("GET", `/api/buscar-todo?q=${encodeURIComponent(texto)}`); } catch (e) { $("#todo-r", m).innerHTML = sinNada(esc(e.message)); return; }
  const grupo = (titulo, l, fila) => (l.length ? `<section><h3 class="grupo">${titulo} · ${l.length}</h3><div class="tarjeta">${l.map(fila).join("")}</div></section>` : "");
  const html = grupo("En tu biblioteca", d.biblioteca, (t) => `<div class="torrent fino"><div><b>${esc(t.titulo)}${t.anio ? ` (${t.anio})` : ""}</b><small>${(t.copias || []).map((c) => `${esc(c.calidad || "")} ${corta(c.ruta)}`).join(" · ")}</small></div></div>`)
    + grupo("Libros", d.libros, (x) => `<div class="torrent fino con-portada">${portadaLibro(x.ruta)}<div><b>${esc(x.titulo)}</b><small>${esc(x.autor)}${x.serie ? ` · ${esc(x.serie)} ${esc(x.numero || "")}` : ""}</small></div></div>`)
    + grupo("Torrents", d.torrents, (t) => `<div class="torrent fino"><div><b>${esc(t.titulo)}</b><small>${esc(t.estado)} · ${tamano(t.tamano)} · ratio ${t.ratio.toLocaleString("es-ES")}</small></div></div>`)
    + grupo("Historial", d.historial, (o) => `<div class="torrent fino"><div><b>${esc(o.titulo)}</b><small>${new Date(o.fecha * 1000).toLocaleDateString("es-ES")} · ${corta(o.destino || "")}</small></div></div>`);
  $("#todo-r", m).innerHTML = html || sinNada("No hay nada con ese nombre.");
}

// Hace lo seguro y enseña lo que queda por decidir.
async function arreglarTodo() {
  const caja = $("#arreglar");
  try { await api("POST", "/api/arreglar", {}); } catch (e) { return aviso(e.message, true); }
  let d = { en_marcha: true, progreso: "" };
  while (caja.isConnected && d.en_marcha) {
    caja.innerHTML = `<div class="tarjeta relleno pila"><b>Arreglando… <span class="suave">${esc(d.progreso)}</span></b>${cargando}</div>`;
    await espera(1500);
    try { d = await api("GET", "/api/arreglar"); } catch (e) { caja.innerHTML = ""; return aviso(e.message, true); }
  }
  if (!caja.isConnected) return;
  caja.innerHTML = `<div class="tarjeta relleno pila"><b>${d.hecho.length ? "Hecho" : "Todo estaba bien"}</b>${d.hecho.length ? `<ul class="informe">${d.hecho.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
    ${d.fallos.length ? `<b class="ojo">No he podido</b><ul class="informe">${d.fallos.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
    ${d.decidir.length ? `<b>Necesito que decidas tú</b><div class="tarjeta ajustes">${d.decidir.map((x) => `<button class="ajuste fino" data-ir-a="${esc(x.ir)}"><span class="cuerpo-ajuste"><b>${esc(x.texto)}</b></span><span class="ir">${icono("flecha")}</span></button>`).join("")}</div>` : ""}</div>`;
  $$("[data-ir-a]", caja).forEach((b) => (b.onclick = () => (b.dataset.irA.startsWith("ajuste") ? irA("ajustes") : abrirSeccion(b.dataset.irA))));
}

function filaTarea(t) {
  const u = t.ultima;
  return `<div class="torrent fino"><div><b>${esc(t.nombre)}${t.activa ? "" : " · pausada"}</b><small>${t.resultado && t.resultado.error ? `<span class="ojo">${esc(t.resultado.error)}</span>` : `${esc(t.descripcion_programa)}${u ? ` · ${esc(fecha(u.inicio))}: ${esc(textoResumen(u.resumen).toLowerCase())}` : ""}`}</small></div>
    <button class="boton fantasma pequeno" data-editar="${t.id}" aria-label="Editar">${icono("lapiz")}</button><button class="boton primario pequeno" data-ejecutar="${t.id}">${icono("play")}Ordenar</button></div>`;
}

function tarjetaTarea(t) {
  const m = MODOS[t.modo] || {};
  const ult = t.ultima;
  const destinos = DESTINOS.map(([id, n]) => [n, t[id]]).filter(([, d]) => d);
  const resultado = t.resultado && t.resultado.error
    ? `<div class="aviso ambar">${icono("info")}<p>${esc(t.resultado.error)}</p></div>` : "";
  return `<div class="tarjeta tarea">
    <div class="fila entre"><div class="fila"><h2>${esc(t.nombre)}</h2>${t.activa ? "" : '<span class="chip gris">Pausada</span>'}</div>
      <button class="boton fantasma pequeno" data-editar="${t.id}">${icono("lapiz")}Editar</button></div>
    <div class="rutas"><div>Desde <code>${esc(t.origen)}</code></div>
      ${destinos.map(([n, d]) => `<div>${n} → <code>${esc(d)}</code></div>`).join("")}</div>
    <div class="datos">
      <div class="dato"><small>Qué hace</small><b>${esc(m.nombre || t.modo)}</b></div>
      <div class="dato"><small>Cuándo</small><b>${esc(t.descripcion_programa)}</b>${t.proxima ? `<small>Próxima: ${esc(fecha(t.proxima))}</small>` : ""}</div>
      <div class="dato"><small>Última vez ${ult ? esc(fecha(ult.inicio)) : ""}</small><b>${esc(textoResumen(ult && ult.resumen))}</b></div>
    </div>
    ${resultado}
    <div class="fila"><button class="boton" data-previa="${t.id}">${icono("ojo")}Ver qué haría</button>
      <button class="boton primario" data-ejecutar="${t.id}">${icono("play")}Ejecutar ahora</button></div>
  </div>`;
}

function pintarEnCurso() {
  const caja = $("#en-curso");
  if (!caja) return;
  const c = estado.resumen && estado.resumen.en_curso;
  if (!c) { caja.innerHTML = ""; return; }
  const pct = c.total ? Math.round((100 * c.hechos) / c.total) : 0;
  caja.innerHTML = `<div class="tarjeta relleno pila"><div class="fila entre"><b>Trabajando en «${esc(c.tarea)}»…</b>
    <span class="suave">${c.total ? `${c.hechos} de ${c.total}` : "Buscando archivos"}</span></div>
    <div class="progreso ${c.total ? "" : "indeterminado"}"><div style="width:${pct}%"></div></div></div>`;
}

async function ejecutar(t) {
  try {
    await api("POST", `/api/tareas/${t.id}/ejecutar`, {});
    aviso(`«${t.nombre}» en marcha. Solo se moverá lo identificado con seguridad.`);
    vigilar();
  } catch (e) { aviso(e.message, true); }
}

function vigilar() {
  clearInterval(estado.sondeo);
  estado.sondeo = setInterval(async () => {
    try { await cargarResumen(); } catch { return clearInterval(estado.sondeo); }
    if (estado.vista === "inicio") pintarEnCurso();
    if (!estado.resumen.en_curso) {
      clearInterval(estado.sondeo);
      const hechos = estado.resumen.tareas.map((t) => t.resultado).filter(Boolean).sort((a, b) => b.fin - a.fin)[0];
      if (hechos && hechos.error) aviso(hechos.error, true);
      else if (hechos) aviso(`Terminado: ${textoResumen(hechos.resumen)}.`);
      if (estado.vista === "inicio") vistaInicio();
    }
  }, 1200);
}

/* ---------- editor de tareas ---------- */
function editarTarea(t) {
  const nueva = !t;
  t = structuredClone(t || {
    nombre: "Descargas", activa: true, origen: "", destino_peliculas: "", destino_peliculas_4k: "", destino_series: "", destino_anime: "", destino_musica: "", destino_iso: "", destino_libros: "", destino_audiolibros: "", destino_comics: "", solo_anime: false, descargar_subtitulos: false,
    modo: "enlace_duro", si_no_enlace: "mover_y_enlazar", programacion: { tipo: "intervalo", hora: "03:00", cada: 15, unidad: "minutos", dias: [] },
    espera_minutos: 10, tamano_minimo_mb: 50, solo_seguros: true, si_existe: "saltar", limpiar_restos: true, notificar: true, actualizar_plex: true,
  });
  const p = t.programacion;
  // Lo opcional solo aparece si está activado en Ajustes o si la tarea ya lo usa.
  const con = (extra, enUso) => extras().includes(extra) || enUso;
  const campoCarpeta = (id, titulo, ayuda, opcional) => `<label class="campo">${titulo}${opcional ? ' <span class="ayuda">(opcional)</span>' : ""}
      <div class="con-boton"><input type="text" name="${id}" value="${esc(t[id])}" placeholder="Ejemplo: /volume2/Datos/…">
      <button type="button" class="boton" data-elegir="${id}">${icono("carpeta")}Elegir</button></div>
      ${ayuda ? `<span class="ayuda">${ayuda}</span>` : ""}</label>`;
  const interruptor = (id, titulo, ayuda) => `<label class="interruptor"><input type="checkbox" name="${id}" ${t[id] ? "checked" : ""}>
      <span>${titulo}${ayuda ? `<span class="ayuda">${ayuda}</span>` : ""}</span></label>`;

  const m = abrirModal(`<header><div><h2>${nueva ? "Nueva tarea" : "Editar tarea"}</h2>
      </div>
      <button class="boton fantasma" data-cerrar aria-label="Cerrar">✕</button></header>
    <form class="cuerpo" id="form-tarea">
      <div class="seccion-form"><label class="campo">Nombre de la tarea<input type="text" name="nombre" value="${esc(t.nombre)}" required></label>
        ${interruptor("activa", "Tarea activa", "Si la pausas, no se ejecuta sola.")}</div>
      <div class="seccion-form"><h3>Carpetas</h3>
        ${campoCarpeta("origen", "Descargas")}
        ${campoCarpeta("destino_peliculas", "Películas")}
        ${campoCarpeta("destino_series", "Series")}
        ${con("4k", t.destino_peliculas_4k) ? campoCarpeta("destino_peliculas_4k", "Películas 4K") : ""}
        ${con("anime", t.destino_anime || t.solo_anime) ? campoCarpeta("destino_anime", "Anime") + interruptor("solo_anime", "En Descargas solo hay anime") : ""}
        ${con("musica", t.destino_musica) ? campoCarpeta("destino_musica", "Música") : ""}
        ${con("iso", t.destino_iso) ? campoCarpeta("destino_iso", "Discos ISO", "Para que no se queden en Descargas. Plex no los reproduce: mejor fuera de sus carpetas.") : ""}
        ${con("libros", t.destino_libros) ? campoCarpeta("destino_libros", "Libros", "epub, mobi, azw3… como «Autor/Título.epub», para Calibre-Web, Kavita o Komga.") : ""}
        ${con("audiolibros", t.destino_audiolibros) ? campoCarpeta("destino_audiolibros", "Audiolibros", ".m4b, y carpetas de .mp3 que digan que lo son. Como los quiere Audiobookshelf.") : ""}
        ${con("comics", t.destino_comics) ? campoCarpeta("destino_comics", "Cómics y manga", ".cbz y .cbr, en «Serie/Serie 001», para Komga o Kavita.") : ""}</div>
      <div class="seccion-form"><h3>¿Vienen de torrents?</h3>
        <div class="opciones dos">
          <label class="opcion"><input type="radio" name="forma" value="compartir"><div><b>Seguir compartiendo</b><span>El torrent no se corta y no ocupa el doble.</span></div></label>
          <label class="opcion"><input type="radio" name="forma" value="mover"><div><b>Solo mover</b><span>Desaparece de Descargas y deja de compartirse.</span></div></label></div>
        <div class="fila"><button type="button" class="boton pequeno" id="probar-enlaces">${icono("enlace")}Comprobar con mis carpetas</button></div>
        <div id="resultado-enlaces" class="pila" aria-live="polite"></div></div>
      <div class="seccion-form"><h3>¿Cuándo?</h3>
        <div class="fila"><select name="tipo" style="width:auto">
            <option value="intervalo" ${p.tipo === "intervalo" ? "selected" : ""}>Vigilar la carpeta</option>
            <option value="diaria" ${p.tipo === "diaria" ? "selected" : ""}>A una hora fija</option>
            <option value="manual" ${p.tipo === "manual" ? "selected" : ""}>Solo cuando lo pida</option></select>
          <span class="fila" data-solo="intervalo">cada <input type="number" name="cada" min="1" value="${esc(p.cada)}">
            <select name="unidad" style="width:auto"><option value="minutos" ${p.unidad !== "horas" ? "selected" : ""}>minutos</option><option value="horas" ${p.unidad === "horas" ? "selected" : ""}>horas</option></select></span>
          <span class="fila" data-solo="diaria">a las <input type="time" name="hora" value="${esc(p.hora)}" style="width:auto">
            <span class="dias">${DIAS.map((d, i) => `<button type="button" data-dia="${i}" class="${(p.dias || []).includes(i) ? "si" : ""}">${d}</button>`).join("")}</span></span></div></div>
      <details class="seccion-form mas"><summary>Más opciones</summary><div class="pila">
        ${!usa("discos") ? "" : interruptor("elegir_disco", "Cada película, al disco con más sitio", "Entre las carpetas de películas que ya usas. Las 4K, entre las de 4K.")}
        ${con("subtitulos", t.descargar_subtitulos) ? interruptor("descargar_subtitulos", "Descargar los subtítulos que falten") : ""}
        ${interruptor("solo_seguros", "Ordenar solo lo identificado con seguridad", "Lo dudoso espera a que lo revises.")}
        ${interruptor("actualizar_plex", "Actualizar Plex al terminar")}
        ${interruptor("notificar", "Avisarme de esta tarea")}
        ${interruptor("limpiar_restos", "Borrar los restos (.nfo, .txt, muestras)", "Solo al mover sin compartir.")}
        <label class="campo">Cómo se colocan los archivos<select name="modo">${Object.entries(NOMBRES_MODO).map(([id, n]) => `<option value="${id}" ${t.modo === id ? "selected" : ""}>${n}</option>`).join("")}</select></label>
        <p class="prueba mal" id="peligro-modo">Con este modo el archivo real se queda en Descargas. Si borras la descarga, lo pierdes también en la biblioteca. Con «Enlace duro» no pasa.</p>
        <label class="campo" id="extra-enlace">Si el enlace duro no es posible<select name="si_no_enlace">
          ${[["mover_y_enlazar", "Mover y dejar acceso directo"], ["copiar", "Copiar (ocupa el doble)"], ["error", "No hacer nada y avisar"]].map(([x, n]) => `<option value="${x}" ${t.si_no_enlace === x ? "selected" : ""}>${n}</option>`).join("")}</select></label>
        <label class="campo">Si ya existe en la biblioteca<select name="si_existe">
          <option value="saltar" ${t.si_existe !== "renombrar" ? "selected" : ""}>Dejarlo en Descargas</option>
          <option value="renombrar" ${t.si_existe === "renombrar" ? "selected" : ""}>Guardar las dos versiones</option></select></label>
        <div class="dos-col"><label class="campo">Esperar tras la descarga (minutos)<input type="number" name="espera_minutos" min="0" value="${esc(t.espera_minutos)}"></label>
          <label class="campo">Ignorar los menores de (MB)<input type="number" name="tamano_minimo_mb" min="0" value="${esc(t.tamano_minimo_mb)}"></label></div>
      </div></details>
    </form>
    <footer>${nueva ? "" : '<button class="boton peligro izquierda" id="borrar">Borrar tarea</button>'}
      <button class="boton" data-cerrar>Cancelar</button><button class="boton primario" id="guardar">Guardar</button></footer>`, "");
  $$("[data-cerrar]", m).forEach((b) => (b.onclick = cerrarModal));
  const form = $("#form-tarea", m);
  const refrescar = () => {
    const modo = form.modo.value;
    form.forma.value = modo === "mover" ? "mover" : "compartir";
    $$(".opcion", form).forEach((o) => o.classList.toggle("elegida", $("input[type=radio]", o).checked));
    $("#extra-enlace", form).hidden = modo !== "enlace_duro";
    $("#peligro-modo", form).hidden = modo !== "enlace_simbolico";
    $$("[data-solo]", form).forEach((x) => (x.hidden = x.dataset.solo !== form.tipo.value));
  };
  form.addEventListener("change", (e) => {
    if (e.target.name === "forma") form.modo.value = e.target.value === "mover" ? "mover" : t.modo === "mover" ? "enlace_duro" : t.modo;
    refrescar();
  });
  refrescar();
  $$("[data-dia]", form).forEach((b) => (b.onclick = () => { b.classList.toggle("si"); }));
  $$("[data-elegir]", form).forEach((b) => (b.onclick = () => elegirCarpeta(form[b.dataset.elegir].value, (ruta) => { form[b.dataset.elegir].value = ruta; })));
  $("#probar-enlaces", m).onclick = async (e) => {
    const b = e.currentTarget, caja = $("#resultado-enlaces", m);
    b.disabled = true;
    try {
      const datos = Object.fromEntries(["origen", ...DESTINOS.map(([id]) => id)].filter((id) => form[id]).map((id) => [id, form[id].value]));
      const { resultados } = await api("POST", "/api/enlaces/probar", datos);
      caja.innerHTML = resultados.map((r) => {
        const [bien, texto] = r.duro ? [true, "Enlace duro correcto: Download Station ve un archivo normal y no ocupa el doble."]
          : r.simbolico ? [true, "Está en otro disco: se usará un acceso directo. Funciona y no ocupa el doble."]
          : [false, r.motivo || "No se pueden crear enlaces entre estas carpetas."];
        return `<div class="prueba ${bien ? "" : "mal"}"><b>${esc(r.carpeta)}</b><span>${bien ? "✓" : "✕"} ${esc(texto)}</span></div>`;
      }).join("");
    } catch (err) { caja.innerHTML = `<div class="prueba mal"><span>${esc(err.message)}</span></div>`; }
    b.disabled = false;
  };
  $("#guardar", m).onclick = async () => {
    const datos = {
      ...t, nombre: form.nombre.value.trim(), modo: form.modo.value, si_no_enlace: form.si_no_enlace.value, si_existe: form.si_existe.value,
      ...Object.fromEntries(["origen", ...DESTINOS.map(([id]) => id)].filter((id) => form[id]).map((id) => [id, form[id].value.trim()])),
      ...Object.fromEntries(["activa", "solo_anime", "elegir_disco", "descargar_subtitulos", "limpiar_restos", "solo_seguros", "notificar", "actualizar_plex"]
        .filter((id) => form[id]).map((id) => [id, form[id].checked])),
      espera_minutos: +form.espera_minutos.value || 0, tamano_minimo_mb: +form.tamano_minimo_mb.value || 0,
      programacion: { tipo: form.tipo.value, hora: form.hora.value || "03:00", cada: Math.max(1, +form.cada.value || 15),
        unidad: form.unidad.value, dias: $$("[data-dia].si", form).map((b) => +b.dataset.dia) },
    };
    delete datos.ultima; delete datos.proxima; delete datos.resultado; delete datos.descripcion_programa;
    try { await api("POST", "/api/tareas", datos); cerrarModal(); aviso("Tarea guardada."); vistaInicio(); }
    catch (e) { aviso(e.message, true); }
  };
  if (!nueva) $("#borrar", m).onclick = async () => {
    const tareaActual = t;
    cerrarModal();
    if (await confirmar("¿Borrar la tarea?", `Se borra «${tareaActual.nombre}». Los archivos y el historial no se tocan.`, "Borrar", true)) {
      try { await api("DELETE", `/api/tareas/${tareaActual.id}`, {}); aviso("Tarea borrada."); vistaInicio(); }
      catch (e) { aviso(e.message, true); }
    }
  };
}

function elegirCarpeta(inicial, alElegir, archivo = null) {  // archivo: { tamano } para elegir también archivos
  // Este selector se abre encima del editor: guardamos el editor y lo restauramos al terminar.
  const capa = $("#capa-modal");
  const anterior = capa.firstElementChild;
  const contenedor = document.createElement("div");
  contenedor.className = "fondo-modal";
  contenedor.style.zIndex = 30;
  document.body.append(contenedor);
  const cerrar = () => contenedor.remove();
  contenedor.addEventListener("mousedown", (e) => { if (e.target === contenedor) cerrar(); });
  async function pintar(ruta) {
    let datos;
    try { datos = await api("GET", "/api/carpetas?ruta=" + encodeURIComponent(ruta || "") + (archivo ? "&archivos=1" : "")); }
    catch (e) { if (ruta) return pintar(""); return aviso(e.message, true); }
    contenedor.innerHTML = `<div class="modal estrecho"><header><div><h2>${archivo ? "Elegir archivo" : "Elegir carpeta"}</h2><p class="tenue"><code>${esc(datos.ruta || "Discos")}</code></p></div>
      <button class="boton fantasma" data-x>✕</button></header>
      <div class="cuerpo pila"><div class="carpetas">
        ${datos.ruta ? `<button data-ir="${esc(datos.padre)}">⬑ Subir</button>` : ""}
        ${datos.carpetas.map((c) => `<button data-ir="${esc(c.ruta)}">${icono("carpeta")}${esc(c.nombre)}</button>`).join("") || (archivo ? "" : '<p class="tenue" style="padding:12px 14px">Sin subcarpetas</p>')}
        ${(datos.archivos || []).map((a) => `<button class="archivo ${archivo.tamanos.includes(a.tamano) ? "igual" : ""}" data-archivo="${esc(a.ruta)}"><span>${esc(a.nombre)}</span><small>${tamano(a.tamano)}${archivo.tamanos.includes(a.tamano) ? " · mismo tamaño" : ""}</small></button>`).join("")}
      </div>
      ${datos.ruta && !archivo ? `<div class="con-boton"><input type="text" placeholder="Nueva carpeta aquí" data-nueva><button class="boton" data-crear>Crear</button></div>` : ""}</div>
      <footer><button class="boton" data-x>Cancelar</button><button class="boton primario" data-usar ${datos.ruta ? "" : "disabled"}>${archivo ? archivo.usar || "Buscar en esta carpeta" : "Usar esta carpeta"}</button></footer></div>`;
    if (archivo && archivo.soloArchivo) $("[data-usar]", contenedor).remove();
    $$("[data-x]", contenedor).forEach((b) => (b.onclick = cerrar));
    $$("[data-ir]", contenedor).forEach((b) => (b.onclick = () => pintar(b.dataset.ir)));
    $$("[data-archivo]", contenedor).forEach((b) => (b.onclick = () => { alElegir(b.dataset.archivo); cerrar(); }));
    if ($("[data-usar]", contenedor)) $("[data-usar]", contenedor).onclick = () => { alElegir(datos.ruta); cerrar(); };
    const crear = $("[data-crear]", contenedor);
    if (crear) crear.onclick = async () => {
      const nombre = $("[data-nueva]", contenedor).value.trim();
      if (!nombre) return;
      try { const r = await api("POST", "/api/carpetas", { ruta: datos.ruta, nombre }); pintar(r.ruta); }
      catch (e) { aviso(e.message, true); }
    };
  }
  pintar(inicial && inicial.startsWith("/") ? inicial : "");
  return anterior;
}

/* ---------- vista previa ---------- */
async function vistaPrevia(t) {
  const m = abrirModal(`<header><div><h2>Qué haría «${esc(t.nombre)}»</h2><p class="suave">Nada se mueve hasta que pulses «Aplicar».</p></div>
    <button class="boton fantasma" data-cerrar>✕</button></header>
    <div class="cuerpo"><div class="pila"><p class="suave">Buscando archivos e identificándolos…</p><div class="progreso indeterminado"><div></div></div></div></div>`, "ancho");
  let datos;
  try { datos = await api("POST", `/api/tareas/${t.id}/vista-previa`, {}); }
  catch (e) { $(".cuerpo", m).innerHTML = `<div class="aviso ambar">${icono("info")}<p>${esc(e.message)}</p></div>`; return; }
  const bases = DESTINOS.map(([id]) => t[id]);
  let filtro = "todos";
  const items = datos.items;
  items.forEach((i) => (i.marcado = i.estado === "listo"));

  function pintar() {
    const cuenta = (e) => items.filter((i) => i.estado === e).length;
    const visibles = items.filter((i) => filtro === "todos" || i.estado === filtro);
    const marcados = items.filter((i) => i.marcado && i.destino).length;
    $(".cuerpo", m).innerHTML = `<div class="pila">
      ${datos.avisos.map((a) => `<div class="aviso ambar">${icono("info")}<p>${esc(a)}</p></div>`).join("")}
      <div class="previa-cab">${[["todos", "Todos", items.length], ["listo", "Listos", cuenta("listo")], ["revisar", "Revisar", cuenta("revisar")], ["existe", "Ya existen", cuenta("existe")]]
        .filter(([id, , n]) => id === "todos" || n).map(([id, txt, n]) => `<button class="filtro ${filtro === id ? "si" : ""}" data-filtro="${id}">${txt} · ${n}</button>`).join("")}</div>
      ${items.length ? `<div class="items">${visibles.map((i) => filaItem(i, bases)).join("")}</div>`
        : `<div class="vacio">${icono("carpeta")}<p>No hay nada nuevo que ordenar.</p></div>`}
      ${datos.esperando.length ? `<details><summary class="suave">${datos.esperando.length} archivo(s) aún descargándose</summary>
        <div class="tenue" style="margin-top:8px">${datos.esperando.map((e) => esc(e.nombre)).join("<br>")}</div></details>` : ""}
    </div>`;
    $(".modal > footer", m)?.remove();
    m.insertAdjacentHTML("beforeend", `<footer><span class="izquierda suave">${marcados} marcado(s)</span>
      <button class="boton" data-cerrar>Cerrar</button><button class="boton primario" id="aplicar" ${marcados ? "" : "disabled"}>Aplicar ${marcados || ""}</button></footer>`);
    $$("[data-cerrar]", m).forEach((b) => (b.onclick = cerrarModal));
    $$("[data-filtro]", m).forEach((b) => (b.onclick = () => { filtro = b.dataset.filtro; pintar(); }));
    $$("[data-marcar]", m).forEach((c) => (c.onchange = () => { items.find((i) => i.id === c.dataset.marcar).marcado = c.checked; pintar(); }));
    $$("[data-corregir]", m).forEach((b) => (b.onclick = () => corregir(t, items.find((i) => i.id === b.dataset.corregir), (nuevo) => {
      const idx = items.findIndex((i) => i.id === nuevo.id);
      nuevo.marcado = !!nuevo.destino && nuevo.estado !== "existe";
      items[idx] = nuevo; pintar();
    })));
    $$("[data-decidir]", m).forEach((b) => (b.onclick = async () => {
      const i = items.find((x) => x.id === b.dataset.item), accion = b.dataset.decidir;
      const preguntas = {
        eliminar: ["¿Eliminar este archivo?", `${i.nombre}\n\nVa a la papelera. Si lo está compartiendo un torrent, no se toca.`, "Eliminar"],
        sustituir: ["¿Sustituir la de la biblioteca?", "Esta ocupa su lugar y la anterior va a la papelera. Si un torrent la usa, sigue compartiendo en Descargas.", "Sustituir"],
      };
      if (preguntas[accion] && !(await confirmar(...preguntas[accion]))) return;
      b.disabled = true;
      try {
        const r = await api("POST", `/api/tareas/${t.id}/decidir`, { origen: i.origen, accion });
        if (r.quitado) { items.splice(items.indexOf(i), 1); aviso(r.texto); } else { r.marcado = true; items[items.indexOf(i)] = r; }
        pintar();
      } catch (e) { b.disabled = false; aviso(e.message, true); }
    }));
    $("#aplicar", m).onclick = async () => {
      const elegidos = items.filter((i) => i.marcado && i.destino);
      try {
        await api("POST", `/api/tareas/${t.id}/aplicar`, { items: elegidos });
        cerrarModal(); aviso(`Ordenando ${elegidos.length} archivo(s)…`); irA("inicio"); vigilar();
      } catch (e) { aviso(e.message, true); }
    };
  }
  pintar();
}

function filaItem(i, bases) {
  const c = i.coincidencia || {};
  const a = i.analisis || {};
  const poster = c.poster ? `<img class="poster" src="${esc(c.poster)}" alt="" loading="lazy">` : `<div class="poster">${icono({ musica: "musica", libro: "libro", audiolibro: "musica", comic: "libro" }[a.tipo] || "peli")}</div>`;
  const clase = { libro: "Libro", audiolibro: "Audiolibro", comic: "Cómic", musica: "Canción", serie: a.anime ? "Anime" : "Serie" }[a.tipo] || "Película";
  const destino = i.destino ? esc(relativa(i.destino, bases)) : "—";
  const conf = c.confianza != null && i.estado !== "existe" ? `<span class="tenue">${c.confianza} % seguro</span>` : "";
  return `<div class="item ${i.destino && i.estado !== "existe" ? "" : "apagado"}">
    <input type="checkbox" data-marcar="${i.id}" ${i.marcado ? "checked" : ""} ${i.destino && i.estado !== "existe" ? "" : "disabled"} aria-label="Incluir">
    ${poster}
    <div><div class="antes">${esc(i.carpeta ? i.carpeta + "/" : "")}${esc(i.nombre)} · ${tamano(i.tamano)}</div>
      <div class="despues">${destino}</div>
      <div class="tenue">${clase}${a.resolucion ? " · " + esc(a.resolucion) : ""}${c.fuente ? " · " + esc(FUENTES[c.fuente] || c.fuente) : ""}</div>
      ${i.motivo ? `<div class="motivo">${esc(i.motivo)}</div>` : ""}</div>
    <div class="lado">${chipEstado(i.estado)}${conf}${accionesItem(i)}</div>
  </div>`;
}

// Lo que se puede hacer con cada uno, según por qué no se mueve solo.
function accionesItem(i) {
  const b = (accion, texto, clase = "") => `<button class="boton pequeno ${clase}" data-decidir="${accion}" data-item="${i.id}">${texto}</button>`;
  if (i.estado === "existe" && i.enlazado) return b("ocultar", "No volver a mostrar", "fantasma");
  if (i.estado === "existe") return `${b("las_dos", "Guardar las dos")}${b("sustituir", "Sustituir la de la biblioteca")}${b("eliminar", "Eliminar esta", "fantasma peligro")}`;
  return `<button class="boton pequeno" data-corregir="${i.id}">Corregir</button>${i.estado === "revisar" ? `${b("nombre_original", "Con su nombre")}${b("ocultar", "Ignorar", "fantasma")}` : ""}${i.estado !== "listo" ? b("eliminar", "Eliminar", "fantasma peligro") : ""}`;
}

// Lo que no está en TMDB se corrige escribiendo sus datos.
const A_MANO = {
  musica: ["Corregir canción", [["titulo", "Canción", "cancion"], ["artista", "Artista"], ["album", "Álbum"]], [["pista", "Pista", "pista", "number"], ["anio", "Año", "anio", "number"]]],
  libro: ["Corregir libro", [["titulo", "Título", "libro"], ["autor", "Autor"], ["serie", "Serie"]], []],
  audiolibro: ["Corregir audiolibro", [["titulo", "Título", "libro"], ["autor", "Autor"], ["serie", "Serie"]], []],
  comic: ["Corregir cómic", [["serie", "Serie"], ["autor", "Autor"]], [["tomo", "Tomo"], ["numero", "Número"]]],
};
function corregirAMano(t, item, alTerminar) {
  const c = { ...(item.coincidencia || {}) }, [titulo, campos, cortos] = A_MANO[item.analisis.tipo];
  c.libro = c.libro || item.analisis.titulo;
  const capa = document.createElement("div");
  capa.className = "fondo-modal"; capa.style.zIndex = 30;
  document.body.append(capa);
  const cerrar = () => capa.remove();
  const campo = ([id, nombre, de = id, tipo = "text"]) => `<label class="campo">${nombre}<input type="${tipo}" name="${id}" value="${esc(c[de] ?? "")}"></label>`;
  capa.innerHTML = `<form class="modal"><header><div><h2>${titulo}</h2><p class="tenue">${esc(item.nombre)}</p></div><button type="button" class="boton fantasma" data-x aria-label="Cerrar">✕</button></header>
    <div class="cuerpo pila">${campos.map(campo).join("")}${cortos.length ? `<div class="dos-col">${cortos.map(campo).join("")}</div>` : ""}</div>
    <footer><button type="button" class="boton" data-x>Cancelar</button><button class="boton primario">Usar estos datos</button></footer></form>`;
  $$("[data-x]", capa).forEach((b) => (b.onclick = cerrar));
  $("form", capa).onsubmit = async (e) => {
    e.preventDefault();
    try {
      const forzar = Object.fromEntries(new FormData(e.target));
      const nuevo = t.recalcular ? await t.recalcular(item, forzar) : await api("POST", `/api/tareas/${t.id}/recalcular`, { origen: item.origen, forzar });
      cerrar(); alTerminar(nuevo);
    } catch (err) { aviso(err.message, true); }
  };
}

function corregir(t, item, alTerminar) {
  const a = item.analisis;
  if (A_MANO[a.tipo]) return corregirAMano(t, item, alTerminar);
  const fuenteActual = (item.coincidencia || {}).fuente || "tmdb";
  const capa = document.createElement("div");
  capa.className = "fondo-modal"; capa.style.zIndex = 30;
  document.body.append(capa);
  const cerrar = () => capa.remove();
  capa.addEventListener("mousedown", (e) => { if (e.target === capa) cerrar(); });
  capa.innerHTML = `<div class="modal"><header><div><h2>Corregir</h2><p class="tenue">${esc(item.nombre)}</p></div><button class="boton fantasma" data-x>✕</button></header>
    <div class="cuerpo pila">
      <div class="segmento"><label><input type="radio" name="tipo-c" value="pelicula" ${a.tipo !== "serie" ? "checked" : ""}><span>Película</span></label>
        <label><input type="radio" name="tipo-c" value="serie" ${a.tipo === "serie" ? "checked" : ""}><span>Serie</span></label></div>
      <label class="campo">Buscar en<select id="fuente">${["tmdb", "tvdb", "tvmaze", "omdb", "anidb"].map((f) => `<option value="${f}" ${f === fuenteActual ? "selected" : ""}>${FUENTES[f]}</option>`).join("")}</select></label>
      <div class="con-boton"><input type="search" id="q" value="${esc(a.titulo)}" placeholder="Título"><input type="number" id="anio" placeholder="Año" value="${esc(a.anio || "")}" style="width:100px">
        <button class="boton primario" id="buscar">Buscar</button></div>
      <div class="fila" id="ep" style="${a.tipo === "serie" ? "" : "display:none"}">Temporada <input type="number" id="temp" min="0" value="${esc(a.temporada ?? 1)}">
        Episodio <input type="number" id="epi" min="0" value="${esc(a.episodios && a.episodios.length ? a.episodios[0] : 1)}"></div>
      <div class="resultados" id="res"><p class="tenue">Busca y elige el título correcto.</p></div>
    </div></div>`;
  $$("[data-x]", capa).forEach((b) => (b.onclick = cerrar));
  const tipo = () => $("input[name=tipo-c]:checked", capa).value;
  $$("input[name=tipo-c]", capa).forEach((r) => (r.onchange = () => { $("#ep", capa).style.display = tipo() === "serie" ? "" : "none"; buscar(); }));
  async function buscar() {
    const res = $("#res", capa);
    res.innerHTML = '<p class="tenue">Buscando…</p>';
    try {
      const anio = $("#anio", capa).value;
      const r = await api("GET", `/api/buscar?fuente=${$("#fuente", capa).value}&tipo=${tipo()}&q=${encodeURIComponent($("#q", capa).value)}${anio ? "&anio=" + anio : ""}`);
      res.innerHTML = r.resultados.length ? r.resultados.map((x) => `<button class="resultado" data-id="${esc(x.id)}">
          ${x.poster ? `<img class="poster" src="${esc(x.poster)}" alt="">` : `<div class="poster">${icono("peli")}</div>`}
          <div><b>${esc(x.titulo)}</b> ${x.anio ? `<span class="suave">(${x.anio})</span>` : ""}
          ${x.titulo_original && x.titulo_original !== x.titulo ? `<div class="tenue">${esc(x.titulo_original)}</div>` : ""}</div></button>`).join("")
        : '<p class="tenue">Sin resultados. Prueba con otro título o sin año.</p>';
      $$("[data-id]", res).forEach((b) => (b.onclick = async () => {
        try {
          const forzar = { tipo: tipo(), id: b.dataset.id, fuente: $("#fuente", capa).value, temporada: +$("#temp", capa).value, episodio: +$("#epi", capa).value };
          const nuevo = t.recalcular ? await t.recalcular(item, forzar) : await api("POST", `/api/tareas/${t.id}/recalcular`, { origen: item.origen, forzar });
          cerrar(); alTerminar(nuevo);
        } catch (e) { aviso(e.message, true); }
      }));
    } catch (e) { res.innerHTML = `<p class="motivo">${esc(e.message)}</p>`; }
  }
  $("#fuente", capa).onchange = buscar;
  $("#buscar", capa).onclick = buscar;
  $("#q", capa).onkeydown = (e) => { if (e.key === "Enter") buscar(); };
  buscar();
}

/* ---------- historial ---------- */
function filaOperacion(o) {
  const m = MODOS[o.modo] || { icono: "mover", nombre: o.modo || "" };
  return `<div class="elemento"><div class="icono-modo" title="${esc(m.nombre)}">${icono(m.icono)}</div>
    <div><div class="titulo">${esc(o.titulo || o.origen)}</div>
      <div class="ruta" title="${esc(o.destino || o.origen)}">${esc((o.destino || o.origen).split("/").pop())}</div>
      <div class="tenue">${esc(fecha(o.fecha))} · ${esc(m.nombre)}${o.doble === false ? " · no ocupa el doble" : o.doble ? " · ocupa el doble" : ""}${o.tarea ? " · " + esc(o.tarea) : ""}${o.mensaje ? " · " + esc(o.mensaje) : ""}</div></div>
    <div class="fila">${chipEstado(o.estado)}${o.estado === "hecho" && ["pelicula", "serie"].includes(o.tipo) && extras().includes("subtitulos") ? `<button class="boton pequeno" data-subtitulos="${o.id}" title="Buscar en OpenSubtitles">${icono("subtitulos")}Subtítulos</button>` : ""}${o.estado === "hecho" ? `<button class="boton pequeno" data-deshacer="${o.id}" title="Deshacer">${icono("deshacer")}Deshacer</button>` : ""}</div></div>`;
}

function activarDeshacer(raiz, recargar) {
  $$("[data-subtitulos]", raiz).forEach((b) => (b.onclick = async () => {
    b.disabled = true;
    try {
      const r = await api("POST", `/api/historial/${b.dataset.subtitulos}/subtitulos`, {});
      if (r.creados.length) aviso(`Descargado: ${r.creados.join(", ")}`);
      else aviso(r.avisos.join(" ") || "Ya tiene subtítulos en los idiomas elegidos.", !!r.avisos.length);
    } catch (e) { aviso(e.message, true); }
    b.disabled = false;
  }));
  $$("[data-deshacer]", raiz).forEach((b) => (b.onclick = async () => {
    if (!(await confirmar("¿Deshacer?", "El archivo vuelve a donde estaba (o se quita el enlace o la copia de la biblioteca).", "Deshacer"))) return;
    try { await api("POST", `/api/historial/${b.dataset.deshacer}/deshacer`, {}); aviso("Deshecho."); recargar(); }
    catch (e) { aviso(e.message, true); }
  }));
}

const pestanasHistorial = (cual) => (usa("lite") ? "" : `<div class="previa-cab"><button class="filtro ${cual ? "" : "si"}" data-h="">Ordenado</button><button class="filtro ${cual ? "si" : ""}" data-h="cambios">Cambios en Archivos</button></div>`);
const activarHistorial = (v) => $$("[data-h]", v).forEach((b) => (b.onclick = () => (b.dataset.h ? vistaCambios() : vistaHistorial())));

async function vistaCambios() {
  const v = $("#vista");
  let l;
  try { l = (await api("GET", "/api/cambios")).cambios; } catch (e) { return aviso(e.message, true); }
  if (estado.vista !== "historial") return;
  const nombre = (r) => esc(r.split("/").pop()), carpeta = (r) => corta(r.split("/").slice(0, -1).join("/"));
  v.innerHTML = `<div class="cabecera"><div><h1>Historial</h1><p class="suave">Películas que has movido o corregido desde Archivos. Lo que quitaste está en la papelera.</p></div></div>${pestanasHistorial("cambios")}
    <div class="tarjeta">${l.length ? `<div class="lista">${l.map((c) => `<div class="elemento"><div class="icono-modo">${icono(c.tipo === "movida" ? "mover" : "nombres")}</div><div><div class="titulo">${nombre(c.ahora)}</div>
      <div class="suave cambio">${c.tipo === "movida" ? `De ${carpeta(c.antes)} a ${carpeta(c.ahora)}` : `Antes: ${nombre(c.antes)}`}</div><div class="tenue">${esc(fecha(c.fecha))} · ${tamano(c.tamano)}</div></div>
      <div class="fila">${c.deshecho_en ? '<span class="chip gris">Deshecho</span>' : c.se_puede ? `<button class="boton pequeno" data-cambio="${c.id}">${icono("deshacer")}Deshacer</button>` : '<span class="tenue">Ha cambiado de sitio después</span>'}</div></div>`).join("")}</div>` : `<div class="vacio">${icono("historial")}<p>Aún no has movido ni corregido ninguna.</p></div>`}</div>`;
  activarHistorial(v);
  $$("[data-cambio]", v).forEach((b) => (b.onclick = async () => {
    const c = l.find((x) => x.id === +b.dataset.cambio);
    if (!(await confirmar("¿Deshacer?", `${c.ahora.split("/").pop()}\n\nVuelve a donde estaba, con su nombre de antes. Los torrents siguen compartiendo. Si es otro disco, puede tardar.`, "Deshacer"))) return;
    try { const r = await api("POST", `/api/cambios/${c.id}/deshacer`, {}); aviso(r.en_curso ? "Copiando al otro disco. Míralo en Archivos." : "Deshecho."); } catch (e) { aviso(e.message, true); }
    vistaCambios();
  }));
}

async function lineaDeTiempo() {
  const v = $("#vista");
  let l;
  try { l = (await api("GET", "/api/dias")).dias; } catch { return; }
  if (estado.vista !== "historial") return;
  const dia = (d) => { const f = new Date(d + "T12:00:00"), n = Math.round((new Date(new Date().toDateString()) - new Date(f.toDateString())) / 86400000); return n === 0 ? "Hoy" : n === 1 ? "Ayer" : f.toLocaleDateString("es-ES", { weekday: "long", day: "numeric", month: "long" }); };
  const parte = (titulo, color, x) => (x.length ? `<div class="parte-dia"><span class="chip ${color}">${titulo} · ${x.length}</span><span>${esc(x.slice(0, 8).join(" · "))}${x.length > 8 ? ` y ${x.length - 8} más` : ""}</span></div>` : "");
  v.innerHTML = `<div class="cabecera junta"><h1>Historial</h1>${selectorVista()}</div>${l.length ? `<div class="pila">${l.map((d) => `<section><h3 class="grupo">${dia(d.dia)}</h3><div class="tarjeta relleno-fino">${parte("Entra", "verde", d.entran)}${parte("Cambia", "azul", d.cambian)}${parte("Sale", "gris", d.salen)}${parte("Falla", "rojo", d.errores)}</div></section>`).join("")}</div>` : sinNada("Aún no ha pasado nada.")}`;
  activarVista(v, () => vistaHistorial());
}

async function verInforme(mes = "") {
  let d;
  try { d = await api("GET", `/api/informe?mes=${mes}`); } catch (e) { return aviso(e.message, true); }
  const nombre = (x) => { const t = new Date(`${x}-15`).toLocaleDateString("es-ES", { month: "long", year: "numeric" }); return t[0].toUpperCase() + t.slice(1); };
  const TIPOS = { pelicula: "Películas", serie: "Episodios", musica: "Canciones", libro: "Libros", audiolibro: "Audiolibros", comic: "Cómics" };
  const dato = (n, t, clase = "") => `<div class="cifra"><b class="${clase}">${n}</b><small>${t}</small></div>`, max = Math.max(1, ...d.entrado.map((x) => x.tamano));
  const signo = (n) => `${n < 0 ? "−" : "+"}${tamano(Math.abs(n))}`;
  const m = abrirModal(`<header><h2>Informe del mes</h2><button class="boton fantasma" data-cerrar aria-label="Cerrar">✕</button></header>
    <div class="cuerpo pila"><select id="mes" aria-label="Mes">${d.meses.map((x) => `<option value="${x}" ${x === d.mes ? "selected" : ""}>${nombre(x)}</option>`).join("")}</select>
      <div class="cifras">${dato(d.anadidas, `añadidos · ${tamano(d.anadido)}`)}${dato(d.borradas, `borrados · ${tamano(d.borrado)}`)}${d.cambio == null ? "" : dato(signo(d.cambio), `de espacio · quedan ${tamano(d.libre)}`, d.cambio < 0 ? "ojo" : "bien")}${d.subido == null ? "" : dato(tamano(d.subido), `subido${d.ratio == null ? "" : ` · ratio ${d.ratio.toLocaleString("es-ES")}${d.ratio_antes == null || d.ratio_antes === d.ratio ? "" : ` (era ${d.ratio_antes.toLocaleString("es-ES")})`}`}`)}</div>
      ${d.entrado.length ? `<div class="barras">${d.entrado.map((x) => `<div><span>${TIPOS[x.tipo] || "Otros"} · ${x.cuantos}</span><i><u style="width:${Math.max(2, Math.round((100 * x.tamano) / max))}%"></u></i><small>${tamano(x.tamano)}</small></div>`).join("")}</div>` : '<p class="suave">Ese mes no se ordenó nada.</p>'}
      ${d.ultimos.length ? P.mas(`Lo añadido · ${d.ultimos.length}${d.ultimos.length === 60 ? " últimos" : ""}`, `<p class="suave">${d.ultimos.map(esc).join(" · ")}</p>`) : ""}
      ${d.cambio == null || d.subido == null ? '<p class="suave">Lo borrado, el espacio y el ratio se apuntan una vez al día desde que instalaste la 2.31.</p>' : ""}</div>`, "medio");
  $("#mes", m).onchange = (e) => verInforme(e.target.value);
}

async function vistaHistorial(texto = "") {
  if (!avanzada()) return lineaDeTiempo();
  const v = $("#vista");
  let datos;
  try { datos = await api("GET", "/api/historial?texto=" + encodeURIComponent(texto)); } catch { return; }
  if (estado.vista !== "historial") return;
  v.innerHTML = `<div class="cabecera junta"><h1>Historial</h1>${selectorVista()}</div><div><button class="boton pequeno" data-informe>${icono("grafica")}Informe del mes</button></div>
      <input type="search" class="busqueda" id="buscar-h" placeholder="Buscar título o ruta…" value="${esc(texto)}">${pestanasHistorial("")}
    <div class="tarjeta">${datos.operaciones.length ? `<div class="lista">${datos.operaciones.map(filaOperacion).join("")}</div>`
      : `<div class="vacio">${icono("historial")}<p>${texto ? "Nada coincide con la búsqueda." : "Aún no hay movimientos."}</p></div>`}</div>`;
  let espera;
  const caja = $("#buscar-h");
  caja.oninput = () => { clearTimeout(espera); espera = setTimeout(() => vistaHistorial(caja.value).then(() => { const n = $("#buscar-h"); n.focus(); n.setSelectionRange(n.value.length, n.value.length); }), 350); };
  $("[data-informe]", v).onclick = () => verInforme();
  activarDeshacer(v, () => vistaHistorial(texto));
  activarHistorial(v);
  activarVista(v, () => vistaHistorial());
}

/* ---------- torrents ---------- */
const cargando = '<div class="progreso indeterminado"><div></div></div>';
const enDias = (s) => { const d = Math.ceil(s / 86400), h = Math.ceil(s / 3600); return h <= 48 ? `${h} h` : `${d} días`; };
const sinArchivo = (t) => t.faltan.length || t.tracker === "borrado";

async function pedirTorrents(caja, buscar) {
  let d;
  try { d = await api("GET", "/api/torrents" + (buscar ? "?buscar=1" : "")); }
  catch (e) { if (caja.isConnected) caja.innerHTML = `<div class="aviso ambar">${icono("info")}<p>${esc(e.message)}</p></div>`; return null; }
  if (!caja.isConnected) return null;
  if (!d.configurado) {
    sinGestor(caja);
    return null;
  }
  return d;
}

function sinGestor(caja) {
  caja.innerHTML = `<div class="tarjeta vacio">${icono("descargas")}<p>Conecta Download Station para ver tus torrents, protegerlos y rescatar los que hayan perdido su archivo.</p><button class="boton primario" style="margin-top:14px">Conectar</button></div>`;
  $("button", caja).onclick = async () => { irA("ajustes"); verGestor(); };
}

async function vistaTorrents(filtro) {
  const v = $("#vista"), todo = avanzada();
  v.innerHTML = `<div class="cabecera junta"><h1>Torrents</h1>${selectorVista()}</div>${todo && (estado.resumen || {}).tracker ? cajaBuscar() : ""}<div id="torrents">${cargando}</div>`;
  activarVista(v, () => vistaTorrents());
  activarBuscar(v);
  const caja = $("#torrents");
  let orden = estado.ordenTorrents || "nombre", texto = "";
  alMomento(caja, "/api/torrents", (d) => {
    if (!d.configurado) return sinGestor(caja);
    const grupos = { compartiendo: d.compartiendo, descargando: d.descargando, parados: d.problemas.filter((t) => !sinArchivo(t)) };
    const perdidos = d.problemas.filter(sinArchivo).length;
    const meta = (t, g) => {
      if (t.nota) return t.nota;
      const pct = t.tamano ? Math.min(100, Math.floor((100 * t.bajado) / t.tamano)) : 0;
      if (g === "descargando") return `${pct} % de ${tamano(t.tamano)} · ${t.estado === "downloading" ? `${tamano(t.velocidad)}/s` : t.texto}`;
      if (g === "parados") return t.repetido ? "Atascado. Sus archivos están bien." : !t.visible ? `${t.texto}. Su carpeta no está montada.` : t.error ? `Error: ${t.error}` : t.texto;
      return [`${tamano(t.tamano)}`, `ratio ${(t.ratio ?? 0).toLocaleString("es-ES")}`, t.semillas != null ? (t.semillas <= 1 ? "⚠ eres la única semilla" : `${t.semillas} semillas`) : "", t.piden ? `${t.piden} bajándolo` : "", t.pendiente ? `🛡 H&R: faltan ${enDias(t.pendiente)}` : "", t.tracker === "error" ? `tracker: ${t.tracker_texto}` : ""].filter(Boolean).join(" · ");
    };
    const fila = (g) => (t) => {
      const boton = g !== "parados" || !t.visible ? "" : t.repetido || t.estado === "finished" ? `<button class="boton primario pequeno" data-recargar="${esc(t.id)}">Volver a cargar</button>` : `<button class="boton pequeno" data-reanudar="${esc(t.id)}">Reanudar</button>`;
      return `<div class="torrent fino"><div><b title="${esc(t.titulo)}">${esc(t.titulo)}</b><small>${esc(meta(t, g))}</small>${g === "descargando" ? `<div class="progreso"><div style="width:${t.tamano ? Math.min(100, (100 * t.bajado) / t.tamano) : 0}%"></div></div>` : ""}</div>${boton}</div>`;
    };
    const lista = (g, l = grupos[g]) => `<div class="tarjeta">${l.map(fila(g)).join("") || `<div class="vacio"><p>${g === "parados" ? "Ninguno parado." : "Nada por aquí."}</p></div>`}</div>`;
    const avisos = `${perdidos ? `<div class="aviso ambar">${icono("info")}<p style="flex:1">${perdidos === 1 ? "1 torrent no tiene su archivo" : `${perdidos} torrents no tienen su archivo`}.</p><button class="boton pequeno" id="ver-perdidos">Ver</button></div>` : ""}${d.proceso ? `<div class="aviso ambar">${icono("info")}<p>${esc(d.proceso)}</p></div>` : ""}`;
    if (!todo) {
      const mal = grupos.parados.length;
      caja.innerHTML = `${avisos}<div class="franja ${mal ? "mal" : ""}">${icono(mal ? "info" : "hoja")}<div><b>${mal ? `${mal} parado${mal === 1 ? "" : "s"}` : "Todo se está compartiendo"}</b><small>${grupos.compartiendo.length} compartiendo · ${grupos.descargando.length} bajando</small></div></div>
        ${mal ? lista("parados") : ""}${grupos.descargando.length ? `<h3 class="grupo">Bajando</h3>${lista("descargando")}` : ""}`;
    } else {
      const cual = filtro || (grupos.parados.length ? "parados" : "compartiendo");
      caja.innerHTML = `${avisos}<div class="previa-cab">${[["compartiendo", "Compartiendo"], ["descargando", "Bajando"], ["parados", "Parados"]].map(([id, n]) => `<button class="filtro ${id === cual ? "si" : ""}" data-f="${id}">${n} · ${grupos[id].length}</button>`).join("")}</div>
        ${cual === "compartiendo" ? `<div class="fila filtros-t"><input type="search" id="filtrar-t" placeholder="Filtrar por nombre" value="${esc(texto)}" aria-label="Filtrar por nombre"><select id="orden-t" aria-label="Ordenar">${[["nombre", "Por nombre"], ["demanda", "Más pedidos"], ["unica", "Única semilla"], ["ratio", "Menos ratio"], ["tamano", "Más grandes"], ["pendiente", "Protegidos (H&R)"], ["cumplen", "Ya pueden irse"]].map(([x, n]) => `<option value="${x}" ${x === orden ? "selected" : ""}>${n}</option>`).join("")}</select><button class="boton" id="volver">Volver a compartir</button></div>` : ""}<div id="lista-t">${cual === "compartiendo" ? "" : lista(cual)}</div>`;
      $$("[data-f]", caja).forEach((b) => (b.onclick = () => vistaTorrents(b.dataset.f)));
      if (cual === "compartiendo") {
        const por = { nombre: (a, b) => a.titulo.localeCompare(b.titulo, "es"), demanda: (a, b) => (b.piden || 0) / ((b.semillas || 0) + 1) - (a.piden || 0) / ((a.semillas || 0) + 1), unica: (a, b) => (a.semillas ?? 1e9) - (b.semillas ?? 1e9), ratio: (a, b) => (a.ratio ?? 0) - (b.ratio ?? 0), tamano: (a, b) => b.tamano - a.tamano, pendiente: (a, b) => b.pendiente - a.pendiente, cumplen: (a, b) => b.tamano - a.tamano };
        const pintar = () => { $("#lista-t", caja).innerHTML = lista(cual, grupos[cual].filter((t) => t.titulo.toLowerCase().includes(texto.toLowerCase()) && (orden !== "cumplen" || !t.pendiente)).sort(por[orden])); };
        $("#filtrar-t", caja).oninput = (e) => { texto = e.target.value; pintar(); };
        $("#orden-t", caja).onchange = (e) => { orden = estado.ordenTorrents = e.target.value; pintar(); };
        $("#volver", caja).onclick = () => volverACompartir(d.carpetas);
        pintarAyudaRatio(caja); pintarEstadisticas(caja);
        pintar();
      }
    }
    if ($("#ver-perdidos")) $("#ver-perdidos").onclick = () => irA("archivos");
    $$("[data-reanudar]", caja).forEach((b) => (b.onclick = async () => {
      b.disabled = true;
      try { await api("POST", "/api/torrents/reanudar", { ids: [b.dataset.reanudar] }); aviso("Reanudado."); setTimeout(() => estado.vista === "torrents" && vistaTorrents("parados"), 2500); }
      catch (e) { aviso(e.message, true); b.disabled = false; }
    }));
    $$("[data-recargar]", caja).forEach((b) => (b.onclick = async () => {
      if (!(await confirmar("¿Volver a cargar este torrent?", "Se quita la tarea de Download Station y se añade otra vez con su mismo .torrent. Antes se comprueban los archivos, que no se tocan. Si empezara a descargarse, se pausa solo.", "Volver a cargar"))) return;
      b.disabled = true; b.textContent = "Cargando…";
      try { await api("POST", "/api/torrents/recargar", { id: b.dataset.recargar }); aviso("Añadido. Download Station lo está verificando."); setTimeout(() => estado.vista === "torrents" && vistaTorrents(), 8000); }
      catch (e) { aviso(e.message, true); b.disabled = false; b.textContent = "Volver a cargar"; }
    }));
  });
}

/* ---------- archivos ---------- */
const SECCIONES = {
  faltan: ["Sin vincular", "Torrents que no encuentran su archivo", (c) => archivosFaltan(c)],
  enlaces: ["Enlaces", "Accesos directos rotos o perdidos", (c) => archivosEnlaces(c)],
  soltar: ["Dejar de compartir", "Torrents que puedes quitar sin que se note", (c) => archivosSoltar(c)],
  olvidadas: ["Lo que nadie ve", "Más de un año en Plex sin verse", (c) => archivosOlvidadas(c)],
  series: ["Series", "Episodios que faltan o están repetidos", (c) => archivosSeries(c)],
  sagas: ["Sagas incompletas", "Te falta alguna película de la saga", (c) => archivosSagas(c)],
  idioma: ["Sin castellano", "Sin audio ni subtítulos en tu idioma", (c) => archivosIdioma(c)],
  danados: ["Archivos dañados", "Vídeos cortados o que no se leen", (c) => archivosDanados(c)],
  limpiar: ["Limpiar Descargas", "Lo que ningún torrent usa", (c) => archivosLimpiar(c)],
  repetidas: ["Repetidas", "El mismo archivo dos veces", (c) => archivosRepetidas(c)],
  versiones: ["Versiones", "La misma película en varias calidades", (c) => archivosVersiones(c)],
  repartir: ["Repartir discos", "Pasa películas de los llenos a los que tienen sitio", (c) => archivosRepartir(c)],
  papelera: ["Papelera", "Recupera lo que quitaste o libera su espacio", (c) => archivosPapelera(c)],
  nombres: ["Nombres", "Películas que quizá son otra", (c) => archivosNombres(c)],
  bloque: ["Nombres en bloque", "Toda la biblioteca con tu formato", (c) => archivosBloque(c)],
  cuatrok: ["4K", "Las que no están en su carpeta", (c) => archivos4K(c)],
  deseos: ["Lista de deseos", "Lo que quieres y aún no está", (c) => archivosDeseos(c)],
  mejorar: ["Mejorar calidad", "Las de 720p o menos, o sin tu idioma", (c) => archivosMejorar(c)],
  reglas: ["Reglas de limpieza", "Quita lo que tú decidas", (c) => archivosReglas(c)],
  libros: ["Libros", "Lo último, lo que falta de cada serie y mandarlos al lector", (c) => archivosLibros(c)],
  reetiquetar: ["Reetiquetar", "Lo que elijas, identificado y renombrado a mano", (c) => archivosReetiquetar(c)],
  cruzado: ["Cross-seed", "Lo mismo, también en tus otros trackers", (c) => archivosCruzado(c)],
};

// Archivos: organizar lo que hay. Biblioteca: conocerla y completarla.
const DE_BIBLIOTECA = ["series", "sagas", "deseos", "idioma", "mejorar", "danados", "olvidadas", "reglas", "libros"];
const vistaBiblioteca = () => portadaArchivos($("#vista"), true);
function abrirSeccion(id) {
  irA(DE_BIBLIOTECA.includes(id) ? "biblioteca" : "archivos");
  vistaArchivos(id);
}

function vistaArchivos(seccion) {
  const v = $("#vista"), suya = DE_BIBLIOTECA.includes(seccion);
  if (!SECCIONES[seccion]) return portadaArchivos(v);
  const [titulo, detalle, pintar] = SECCIONES[seccion];
  v.innerHTML = `<button class="volver" id="atras">‹ ${suya ? "Biblioteca" : "Archivos"}</button><div class="cabecera"><div><h1>${titulo}</h1><p class="suave">${detalle}.</p></div></div><div id="archivos" class="pila">${cargando}</div>`;
  $("#atras").onclick = () => irA(suya ? "biblioteca" : "archivos");
  pintar($("#archivos"));
}

// «¿Lo tengo?»: versiones, disco y si se comparte. Cada título se abre y se cierra.
function activarCasa(v) {
  const campo = $("#en-casa", v), caja = $("#casa", v), resto = $("#archivos", v);
  const calidad = (m) => [m.resolucion, m.hdr, m.codec_video, m.codec_audio && `${m.codec_audio}${m.atmos ? " Atmos" : ""} ${m.canales || ""}`.trim()].filter(Boolean).join(" · ");
  const copia = (c) => `<div class="copia-casa"><span class="chip ${c.comparte ? "verde" : "gris"}">${c.comparte ? "Se comparte" : "Solo en casa"}</span><div><b>${esc(calidad(c.media) || "Calidad sin analizar")}</b><small>${tamano(c.tamano)} · ${esc(c.disco)}${(c.media.idiomas_audio || []).length ? ` · audio ${esc(c.media.idiomas_audio.join(", "))}` : ""}${(c.media.idiomas_subtitulos || []).length ? ` · subtítulos ${esc(c.media.idiomas_subtitulos.join(", "))}` : ""}</small><small>${esc(c.ruta)}</small></div></div>`;
  let turno = 0;
  campo.oninput = async () => {
    const n = ++turno, q = campo.value.trim();
    resto.hidden = q.length > 1;
    if (q.length < 2) { caja.innerHTML = ""; return; }
    await espera(180);
    if (n !== turno) return;
    let d;
    try { d = await api("GET", `/api/casa?q=${encodeURIComponent(q)}`); } catch (e) { return; }
    if (n !== turno || !caja.isConnected) return;
    caja.innerHTML = d.titulos.length ? `<div class="tarjeta">${d.titulos.map((t) => `<details class="titulo-casa"><summary><b>${esc(t.titulo)}</b><small>${[t.anio, t.tipo === "serie" ? `${Object.keys(t.temporadas).length} temporada${Object.keys(t.temporadas).length === 1 ? "" : "s"}` : t.copias.map((c) => c.media.resolucion).filter(Boolean).join(" y "), t.tipo === "serie" ? tamano(Object.values(t.temporadas).reduce((a, x) => a + x.tamano, 0)) : t.copias.length > 1 ? `${t.copias.length} versiones` : tamano(t.copias[0].tamano)].filter(Boolean).join(" · ")}</small></summary>
      ${t.tipo === "serie" ? Object.entries(t.temporadas).sort((a, b) => a[0] - b[0]).map(([k, x]) => `<div class="copia-casa"><div><b>Temporada ${k}</b><small>${x.episodios} episodios · ${tamano(x.tamano)} · ${esc(x.disco)}${x.comparte ? ` · ${x.comparte} se comparten` : ""}</small></div></div>`).join("") : t.copias.map(copia).join("")}</details>`).join("")}</div>`
      : sinNada(d.mirado ? "No lo tienes." : "Analiza antes tus películas (Archivos → Versiones) y tus series.");
  };
}

async function archivosDeseos(caja) {
  const pintar = (d) => {
    caja.innerHTML = `<form class="fila con-boton" id="form-deseo"><input type="search" name="q" placeholder="Película que quieres" aria-label="Película que quieres" autocomplete="off"><button class="boton" aria-label="Buscar">${icono("fuentes")}</button></form><div id="hallados-d" class="pila"></div>
      ${d.lista.length ? `<div class="tarjeta">${d.lista.map((x) => `<div class="torrent fino"><div><b>${esc(x.titulo)}${x.anio ? ` (${esc(x.anio)})` : ""}</b><small>${[x.calidad || "cualquier calidad", x.castellano ? "en castellano" : "", x.bajar ? "se baja sola" : "solo avisa"].filter(Boolean).join(" · ")}</small>${x.hallado ? `<small class="bien">${x.hallado.bajado ? "Bajada" : "Ya está"}: ${esc(x.hallado.nombre)}</small>` : ""}</div>
        ${x.hallado && !x.hallado.bajado ? `<button class="boton primario pequeno" data-bajar-d="${esc(x.hallado.id)}" data-tam="${x.hallado.tamano}">Bajar</button>` : ""}<button class="boton fantasma pequeno" data-quitar-d="${esc(x.id)}" aria-label="Quitar">✕</button></div>`).join("")}</div>` : sinNada("Busca una película que aún no esté. Se mira en tu tracker cada 6 horas.")}
      ${d.temporadas.length ? `<section><h3 class="grupo">Temporadas que tienes en capítulos sueltos</h3><div class="tarjeta">${d.temporadas.map((t) => `<div class="torrent fino"><div><b>${esc(t.titulo)} · temporada ${t.temporada}</b><small>Tienes ${t.sueltos} sueltos · pack de ${tamano(t.tamano)} · ${t.semillas} semillas</small></div><button class="boton primario pequeno" data-bajar-d="${esc(t.id)}" data-tam="${t.tamano}">Bajar</button><button class="boton fantasma pequeno" data-quitar-d="${esc(t.clave)}" aria-label="Quitar">✕</button></div>`).join("")}</div></section>` : ""}
      <label class="interruptor"><input type="checkbox" id="packs-d" ${(estado.resumen || {}).packs ? "checked" : ""}><span>Avisar de temporadas completas<span class="ayuda">Si tienes 3 o más capítulos sueltos y sale el pack.</span></span></label>`;
    const orden = async (que, datos) => { try { pintar(await api("POST", `/api/deseos/${que}`, datos)); } catch (e) { aviso(e.message, true); } };
    $$("[data-quitar-d]", caja).forEach((b) => (b.onclick = () => orden("quitar", { id: b.dataset.quitarD })));
    $$("[data-bajar-d]", caja).forEach((b) => (b.onclick = async () => { b.disabled = true; try { await api("POST", "/api/tracker", { id: b.dataset.bajarD, tamano: +b.dataset.tam }); aviso("Bajando."); b.textContent = "Bajando"; } catch (e) { aviso(e.message, true); b.disabled = false; } }));
    $("#packs-d", caja).onchange = (e) => { estado.resumen.packs = e.target.checked; api("PUT", "/api/ajustes", { temporadas_packs: e.target.checked }).catch((x) => aviso(x.message, true)); };
    $("#form-deseo", caja).onsubmit = async (e) => {
      e.preventDefault();
      const q = e.target.q.value.trim(), zona = $("#hallados-d", caja);
      if (q.length < 2) return;
      zona.innerHTML = cargando;
      let l;
      try { l = (await api("GET", `/api/buscar?tipo=pelicula&q=${encodeURIComponent(q)}`)).resultados.slice(0, 6); } catch (x) { zona.innerHTML = ""; return aviso(x.message, true); }
      zona.innerHTML = l.length ? `<div class="tarjeta">${l.map((x, i) => `<div class="torrent fino"><div><b>${esc(x.titulo)}</b><small>${esc(x.anio || "")}</small></div><button class="boton pequeno" data-mas-d="${i}">Añadir</button></div>`).join("")}</div>
        <div class="fila"><select id="cal-d" aria-label="Calidad"><option value="">Cualquier calidad</option><option value="2160p">4K</option><option value="1080p">1080p</option></select><label class="interruptor"><input type="checkbox" id="cas-d" checked><span>En castellano</span></label><label class="interruptor"><input type="checkbox" id="baja-d"><span>Bajarla sola</span></label></div>` : sinNada("No la encuentro.");
      $$("[data-mas-d]", zona).forEach((b) => (b.onclick = () => { const x = l[+b.dataset.masD]; orden("anadir", { tmdb: x.id, titulo: x.titulo, anio: x.anio, calidad: $("#cal-d", zona).value, castellano: $("#cas-d", zona).checked, bajar: $("#baja-d", zona).checked }); }));
    };
  };
  try { pintar(await api("GET", "/api/deseos")); } catch (e) { caja.innerHTML = sinNada(esc(e.message)); }
}

// Las portadas de los libros: la que trae el epub o, si no, la de Open Library o Google Books. Sin portada, un hueco.
const portadaLibro = (ruta) => ruta ? `<img class="portada-libro" loading="lazy" alt="" src="/api/libros/portada?ruta=${encodeURIComponent(ruta)}">` : '<span class="portada-libro"></span>';
document.addEventListener("error", (e) => {
  const img = e.target;
  if (img instanceof HTMLImageElement && img.classList.contains("portada-libro")) img.replaceWith(Object.assign(document.createElement("span"), { className: "portada-libro" }));
}, true);

// Actualizar desde la web: Portainer baja la imagen nueva y reinicia el contenedor; se espera a que vuelva con otra versión.
async function actualizarApp(boton) {
  const antes = estado.version;
  if (boton) boton.disabled = true;
  try { aviso((await api("POST", "/api/actualizar")).texto); } catch (e) { if (boton) boton.disabled = false; return aviso(e.message, true); }
  const fin = Date.now() + 10 * 60 * 1000;
  const mirar = async () => {
    try {
      const e = await fetch("/api/estado").then((r) => r.json());
      if (e.version && e.version !== antes) return location.reload();
    } catch { /* se está reiniciando */ }
    if (Date.now() < fin) setTimeout(mirar, 5000); else aviso("Tarda más de lo normal. Míralo en Portainer.", true);
  };
  setTimeout(mirar, 8000);
}

async function portadaArchivos(v, biblioteca = false) {
  const todo = avanzada();
  v.innerHTML = `<div class="cabecera junta"><h1>${biblioteca ? "Biblioteca" : "Archivos"}</h1>${selectorVista()}</div>${biblioteca ? `<input type="search" id="en-casa" placeholder="¿Lo tengo? Busca en tu casa" aria-label="Buscar en tu biblioteca" autocomplete="off"><div id="casa" class="pila"></div>` : ""}<div id="archivos" class="pila ${todo ? "" : "ancho-ajustes"}">${cargando}</div>`;
  activarVista(v, () => portadaArchivos(v, biblioteca));
  if (biblioteca) activarCasa(v);
  const caja = $("#archivos");
  const n = (x, color = "ambar") => (x ? `<span class="chip ${color}">${x}</span>` : x === 0 ? '<span class="chip verde">Bien</span>' : ""), gb = (x) => (x ? n(tamano(x), "azul") : "");
  alMomento(caja, "/api/archivos", (r) => {
    const chip = { faltan: n(r.sin_archivo == null ? null : r.sin_archivo), repetidas: gb(r.repetidas), versiones: gb(r.versiones), papelera: r.papelera_n ? n(tamano(r.papelera), "gris") : "",
      nombres: r.hecho ? n(r.nombres) : "", cuatrok: r.hecho ? n(r.cuatrok) : "", mejorar: r.hecho ? n(r.mejorar, "gris") : "", sagas: n(r.sagas, "gris"), idioma: n(r.idioma, "gris"), danados: n(r.danados, "rojo"), olvidadas: gb(r.olvidadas), repartir: r.llenos ? n(`${r.llenos} lleno${r.llenos === 1 ? "" : "s"}`) : "" };
    const trabajo = r.fase ? `<div class="aviso">${icono("info")}<p>${FASES[r.fase] || "Trabajando"}. Puedes seguir usando lo demás.</p></div>` : "";
    if (!todo) {
      const fila = (id) => `<button class="ajuste fino" data-sec="${id}"><span class="cuerpo-ajuste"><b>${SECCIONES[id][0]}</b></span>${chip[id] || ""}<span class="ir">${icono("flecha")}</span></button>`;
      caja.innerHTML = `${trabajo}<div class="tarjeta ajustes">${(biblioteca ? DE_BIBLIOTECA.filter((x) => x !== "deseos" || usa("trackers")) : [...(usa("torrents") ? ["faltan"] : []), "limpiar", "papelera"]).map(fila).join("")}</div><div id="por-hacer"></div>`;
      if (!biblioteca) alMomento($("#por-hacer", caja), "/api/pendiente", ({ pendiente }) => {
        const l = pendiente.filter((x) => SECCIONES[x.ir] && !["faltan", "limpiar", "papelera", ...DE_BIBLIOTECA].includes(x.ir));
        $("#por-hacer", caja).innerHTML = l.length ? `<h3 class="grupo">Por hacer</h3><div class="tarjeta ajustes">${l.map((x) => `<button class="ajuste fino" data-sec="${esc(x.ir)}"><span class="cuerpo-ajuste"><b>${esc(x.texto)}</b></span><span class="ir">${icono("flecha")}</span></button>`).join("")}</div>` : "";
        $$("#por-hacer [data-sec]", caja).forEach((b) => (b.onclick = () => vistaArchivos(b.dataset.sec)));
      });
    } else {
      const tesela = (id) => `<button class="tesela" data-sec="${id}" title="${SECCIONES[id][1]}"><b>${SECCIONES[id][0]}</b>${chip[id] || ""}</button>`;
      const grupo = (titulo, ...ids) => `<section><h3 class="grupo">${titulo}</h3><div class="teselas">${ids.map(tesela).join("")}</div></section>`;
      caja.innerHTML = `${trabajo}${usa("archivos") && !r.hecho ? `<div class="aviso">${icono("info")}<p style="flex:1">Analiza tus películas para ver versiones, nombres dudosos y las 4K.</p><button class="boton pequeno" data-sec="versiones">Ir</button></div>` : ""}
        ${biblioteca ? `${grupo("Completar", "series", "sagas", ...(extras().includes("libros") ? ["libros"] : []), ...(usa("trackers") ? ["deseos"] : []))}${grupo("Mejorar", "idioma", "mejorar", "danados")}${grupo("Liberar espacio", "olvidadas", "reglas")}` : `${usa("torrents") ? grupo("Torrents", "faltan", "enlaces", "soltar", ...(usa("trackers") ? ["cruzado"] : [])) : ""}${usa("discos") ? grupo("Descargas y discos", "limpiar", "papelera", "repartir") : grupo("Descargas", "limpiar", "papelera")}
        ${usa("archivos") ? grupo("Organizar", "repetidas", "versiones", "nombres", "bloque", "reetiquetar", "cuatrok") : ""}
        ${usa("torrents") && usa("archivos") && usa("discos") ? "" : '<button class="boton fantasma" id="mas-apartados">Hay más apartados. Se encienden en Ajustes</button>'}`}`;
    }
    $$("[data-sec]", caja).forEach((b) => (b.onclick = () => vistaArchivos(b.dataset.sec)));
    if ($("#mas-apartados", caja)) $("#mas-apartados", caja).onclick = () => irA("ajustes");
  });
}

// Lista con casillas y un botón que cuenta lo elegido.
function elegibles(caja, boton, texto) {
  const marcados = () => $$("[data-i]:checked:not(:disabled)", caja).map((c) => +c.dataset.i);
  const contar = () => { const n = marcados().length; boton.disabled = !n; boton.textContent = texto(marcados()); const b = boton.closest("[data-barra]"); if (b) b.hidden = !n; };
  caja.onchange = (e) => {
    if (e.target.matches("select") && e.target.value === "?") return;
    if (e.target.matches("[data-todos]")) $$(`[data-i][data-grupo="${e.target.dataset.todos}"]:not(:disabled)`, caja).forEach((c) => (c.checked = e.target.checked));
    contar();
  };
  contar();
  return marcados;
}
// Barra que sigue a la lista: opciones a la izquierda y el botón que cuenta lo elegido.
const barra = (opciones, id = "hacer", clase = "primario") => `<div class="barra" data-barra>${opciones}<button class="boton ${clase}" id="${id}" disabled></button></div>`;
const selectorCarpeta = (atributos, carpetas, elegida, otras = "") => `<select ${atributos}>${otras}${[...new Set([...(elegida ? [elegida] : []), ...carpetas])].map((c) => `<option value="${esc(c)}" ${c === elegida && !otras ? "selected" : ""}>${otras ? "Llevar a " : ""}${corta(c)}</option>`).join("")}<option value="?">Otra carpeta…</option></select>`;
function activarCarpetas(raiz, alCambiar = () => {}) {
  $$("select[data-carpeta]", raiz).forEach((s) => {
    let antes = s.value;
    s.addEventListener("change", () => {
      if (s.value !== "?") { antes = s.value; return alCambiar(s); }
      s.value = antes;
      elegirCarpeta(antes.startsWith("/") ? antes : "", (ruta) => {
        if (!$$("option", s).some((o) => o.value === ruta)) s.insertAdjacentHTML("beforeend", `<option value="${esc(ruta)}">${corta(ruta)}</option>`);
        s.value = antes = ruta; alCambiar(s);
      });
    });
  });
}
const sinNada = (texto) => `<div class="tarjeta vacio"><p>${texto}</p></div>`;

// Qué pasa con cada torrent que no se puede compartir: si tienes el archivo, si vive el torrent y qué se pierde al quitarlo.
const SITUACION = {
  tienes: ["verde", "✓ Tienes el archivo"], descargas: ["verde", "✓ Tienes el archivo, en Descargas"], dudoso: ["ambar", "Quizá tienes el archivo"],
  parte: ["ambar", "Tienes solo una parte"], otra: ["ambar", "Tienes otra versión"], no: ["rojo", "✕ No encuentro el archivo"],
  medias: ["gris", "No terminó de bajar"], sin_ver: ["gris", "No puedo mirar en su carpeta"],
};
const GRUPOS_QUITAR = [
  ["tengo", "Tienes el archivo, pero el tracker borró el torrent", "Al quitarlos solo salen de la lista. Tus archivos se quedan donde están."],
  ["nada", "El tracker borró el torrent y no encuentro el archivo", "Al quitarlos no pierdes nada."],
  ["bajar", "No encuentro el archivo, pero el tracker no ha borrado el torrent", "Al quitarlos no se borra ningún archivo. Si los quieres, tendrás que bajarlos otra vez."],
  ["medias", "No terminaron de bajar y el tracker los borró", "Al quitarlos se pierde lo que llevaban bajado."],
];
const grupoQuitar = (t) => (t.archivo.estado === "medias" ? "medias" : t.tracker !== "borrado" ? "bajar" : ["tienes", "descargas"].includes(t.archivo.estado) ? "tengo" : "nada");

const pestanasVinculo = (cual) => (usa("trackers") ? `<div class="previa-cab">${[["archivo", "Falta el archivo"], ["torrent", "Falta el torrent"], ["semillas", "Sin semillas"]].map(([id, n]) => `<button class="filtro ${cual === id ? "si" : ""}" data-v="${id}">${n}</button>`).join("")}</div>` : "");
const activarVinculo = (caja) => $$(".previa-cab [data-v]", caja).forEach((b) => (b.onclick = () => {
  const nueva = caja.cloneNode(false);       // lo que aún esté cargando para la otra pestaña ya no pinta aquí
  delete nueva.dataset.resultado; nueva.innerHTML = cargando; caja.replaceWith(nueva);
  ({ torrent: archivosSinTorrent, semillas: archivosSemillas, archivo: archivosFaltan })[b.dataset.v](nueva);
}));

async function archivosFaltan(caja, buscar) {
  if (!buscar) {
    let r = null, seguir = false;
    await seguirLimpieza(caja, (x) => { r = x.resultado; seguir = true; });
    if (!seguir) return;
    caja.dataset.resultado = resumenLimpieza(r, "vinculando");
  }
  const d = await pedirTorrents(caja, buscar);
  if (!d) return;
  const lista = d.problemas.filter(sinArchivo), hallados = lista.filter((t) => t.rescatable), quitar = lista.filter((t) => t.eliminable);
  const corto = (r) => esc(r.split("/").slice(2).join("/"));
  const bloqueado = (t) => (t.pendiente > 0 ? "disabled" : "");
  const estadoDe = (t) => `<span class="situacion"><span class="chip ${SITUACION[t.archivo.estado][0]}">${SITUACION[t.archivo.estado][1]}</span>
    <span class="chip ${t.tracker === "bien" ? "azul" : "gris"}">${t.tracker === "borrado" ? "✕ Torrent borrado del tracker" : t.tracker === "bien" ? "✓ Torrent en el tracker" : "Torrent: el tracker no contesta"}</span>${t.pendiente > 0 && t.eliminable ? `<span class="chip ambar">Protegido: le faltan ${enDias(t.pendiente)}</span>` : ""}</span>
    ${t.archivo.donde ? `<small>${corto(t.archivo.donde)}</small>` : ""}`;
  caja.innerHTML = `${pestanasVinculo("archivo")}${caja.dataset.resultado || ""}<div class="fila"><button class="boton" id="buscar">${icono("fuentes")}Buscar en todos los discos</button></div>
    ${quitar.length ? `<div class="prueba"><b>Aquí no se borra ninguna película</b><span>«Quitar» solo saca el torrent de la lista de Download Station.</span></div>` : ""}
    ${d.proceso ? `<div class="aviso ambar">${icono("info")}<p>${esc(d.proceso)}</p></div>` : ""}
    ${hallados.length ? `<section id="hallados-lista"><h3 class="grupo">Encontrados · ${hallados.length}</h3><p class="suave explica">Tienes el archivo y se puede volver a compartir.</p><div class="tarjeta">
      <div class="torrent"><label class="marcar"><input type="checkbox" data-todos="h" checked>Elegir todos</label></div>
      ${hallados.map((t, i) => `<div class="torrent"><label class="marcar"><input type="checkbox" data-i="${i}" data-grupo="h" ${t.faltan.every((f) => f.seguro) ? "checked" : ""}><span><b>${esc(t.titulo)}</b>${estadoDe(t)}</span></label><button class="boton fantasma pequeno" data-rescatar="${esc(t.id)}">Elegir archivo</button></div>`).join("")}</div>
      <div class="tarjeta relleno pila">${campoForma()}<button class="boton primario" id="vincular" disabled></button></div></section>` : ""}
    <div id="quitar-lista" class="pila">${GRUPOS_QUITAR.map(([g, titulo, explica]) => {
      const filas = quitar.map((t, i) => [t, i]).filter(([t]) => grupoQuitar(t) === g);
      return filas.length ? `<section><h3 class="grupo">${titulo} · ${filas.length}</h3><p class="suave explica">${explica}</p><div class="tarjeta">
        <div class="torrent"><label class="marcar"><input type="checkbox" data-todos="${g}">Elegir todos</label></div>
        ${filas.map(([t, i]) => `<div class="torrent"><label class="marcar"><input type="checkbox" data-i="${i}" data-grupo="${g}" ${bloqueado(t)}><span><b>${esc(t.titulo)}</b>${estadoDe(t)}</span></label>
          ${g === "bajar" && t.visible ? `<button class="boton pequeno" data-rescatar="${esc(t.id)}">Elegir archivo</button>` : ""}</div>`).join("")}</div></section>` : "";
    }).join("")}</div>
    ${lista.length ? "" : sinNada("Todos los torrents tienen su archivo.")}
    ${d.fuera.length ? P.mas(`Carpetas donde no puedo buscar · ${d.fuera.length}`, `<p class="suave">${esc(d.fuera.map((r) => r.split("/").slice(1).join("/")).join(", "))}. Si guardas películas en alguna, añádela al stack.</p>`) : ""}
    ${quitar.length ? '<button class="boton peligro flotante" id="quitar" disabled></button>' : ""}`;
  const otra = (b) => { caja.innerHTML = `<p class="suave">${b ? "Recorriendo todos los discos. Puede tardar un minuto…" : ""}</p>${cargando}`; archivosFaltan(caja, b); };
  $("#buscar", caja).onclick = () => otra(true);
  $$("[data-rescatar]", caja).forEach((b) => (b.onclick = () => rescatar(d.problemas.find((t) => t.id === b.dataset.rescatar))));
  activarVinculo(caja);
  if (hallados.length) {
    const zona = $("#hallados-lista", caja);
    activarForma(zona);
    const ayuda = $("[data-forma]", zona).onchange, elegidos = elegibles(zona, $("#vincular", zona), (m) => (m.length ? `Vincular ${m.length}` : "Vincular"));
    $("[data-forma]", zona).onchange = ayuda;
    $("#vincular", zona).onclick = async () => {
      const ids = elegidos().map((i) => hallados[i].id), forma = $("[data-forma]", zona).value;
      if (forma === "copiar" && !(await confirmar("¿Vincular con copias?", `Ocuparán ${tamano(elegidos().reduce((s, i) => s + hallados[i].tamano, 0))} más.`, "Copiar"))) return;
      try { await api("POST", "/api/torrents/vincular", { ids, forma }); } catch (err) { aviso(err.message, true); }
      archivosFaltan(caja);
    };
  }
  if (!quitar.length) return;
  const marcados = elegibles($("#quitar-lista", caja), $("#quitar", caja), (m) => (m.length ? `Quitar ${m.length} de Download Station` : "Quitar de Download Station"));
  $("#quitar", caja).onclick = async () => {
    const elegidos = marcados().map((i) => quitar[i]), n = elegidos.length, uno = n === 1, medias = elegidos.filter((t) => t.archivo.estado === "medias").length;
    const texto = [`Se quita: ${uno ? "el torrent" : `${n} torrents`} de la lista de Download Station.`,
      medias ? `Se pierde: lo que llevaba${medias === 1 ? "" : "n"} bajado ${medias === 1 ? "1 que no terminó" : `${medias} que no terminaron`}.` : "",
      "No se borra: ningún archivo completo, ni de tu biblioteca ni de Descargas.",
      `No se puede deshacer: para volver a compartir${uno ? "lo" : "los"} necesitarás su .torrent.`].filter(Boolean).join("\n");
    if (!(await confirmar(`¿Quitar ${uno ? "este torrent" : `${n} torrents`} de Download Station?`, texto, "Quitar", true))) return;
    try { const r = await api("POST", "/api/torrents/quitar", { ids: elegidos.map((t) => t.id) }); aviso(`${r.hechos} quitado${r.hechos === 1 ? "" : "s"} de Download Station.${r.errores.length ? ` ${r.errores[0]}` : ""}`, !!r.errores.length); }
    catch (err) { aviso(err.message, true); }
    otra(false);
  };
}

async function archivosSinTorrent(caja) {
  await pedirPeliculas(caja, (d, resultado) => {
    const lista = d.sin_torrent, hallados = lista.filter((x) => x.tracker), buscados = lista.filter((x) => x.cotejado && !x.tracker).length;
    caja.innerHTML = `${pestanasVinculo("torrent")}${resumenLimpieza(resultado, "cotejando", "compartiendo")}
      <p class="suave nota-lista">${d.hecho ? `${lista.length} películas tuyas no están en Download Station. El tracker puede tener su .torrent: si el archivo es idéntico, se comparte sin bajar nada.` : "Analiza primero tus películas."}</p>
      ${!d.hecho ? botonAnalizar(d) : d.tracker ? `<div class="fila"><button class="boton ${hallados.length ? "" : "primario"}" id="cotejar">${icono("fuentes")}Buscar en el tracker</button></div><p class="suave nota-lista">Va despacio a propósito, una consulta cada dos segundos. Lo buscado no se repite en 14 días.</p>` : pideTracker()}
      ${hallados.length ? `<section><h3 class="grupo">Están en el tracker · ${hallados.length}</h3><div class="tarjeta"><div class="torrent"><label class="marcar"><input type="checkbox" data-todos="s">Elegir todas</label></div>
        ${hallados.map((x, i) => `<div class="torrent"><label class="marcar"><input type="checkbox" data-i="${i}" data-grupo="s"><span><b>${esc(x.titulo)} (${esc(x.anio)})</b><small>${esc(x.tracker.nombre)}</small><small>${tamano(x.tamano)} · ${x.tracker.semillas} semilla${x.tracker.semillas === 1 ? "" : "s"}</small></span></label></div>`).join("")}</div>
        <div class="tarjeta relleno pila">${campoForma()}<button class="boton primario" id="compartir-v" disabled></button><p class="suave nota-lista">Antes de añadir cada una se comprueba su contenido con el .torrent. Entran de tres en tres, porque Download Station las verifica enteras.</p></div></section>` : ""}
      ${d.hecho && buscados ? `<p class="suave nota-lista">${buscados} no están en el tracker con ese mismo archivo.</p>` : ""}`;
    activarVinculo(caja);
    $$("[data-ir-tracker]", caja).forEach((b) => (b.onclick = irATracker));
    if ($("#cotejar", caja)) $("#cotejar", caja).onclick = async () => { try { await api("POST", "/api/peliculas/cotejar", {}); } catch (e) { return aviso(e.message, true); } archivosSinTorrent(caja); };
    if (!hallados.length) return;
    const marcados = elegibles(caja, $("#compartir-v", caja), (m) => (m.length ? `Compartir ${m.length}` : "Compartir"));
    activarForma(caja);
    $("#compartir-v", caja).onclick = async () => {
      const m = marcados(), forma = $("[data-forma]", caja).value;
      if (!(await confirmar(`¿Compartir ${m.length === 1 ? "esta película" : `${m.length} películas`}?`, "Se descargan sus .torrent y se añaden a Download Station. Desde entonces contarán para el tiempo mínimo de tu tracker.", "Compartir"))) return;
      try { await api("POST", "/api/peliculas/compartir", { rutas: m.map((i) => hallados[i].ruta), forma }); } catch (e) { aviso(e.message, true); }
      archivosSinTorrent(caja);
    };
  });
}
const pideTracker = () => (usa("trackers") ? `<div class="aviso">${icono("info")}<p style="flex:1">Añade un tracker para buscar ahí.</p><button class="boton pequeno" data-ir-tracker>Añadir</button></div>` : "");
const irATracker = () => { irA("ajustes"); verTrackers(); };

const FASES = { mudando: "Pasando los torrents de uno en uno", cruzando: "Buscando en tus otros trackers", buscando: "Buscando repetidas", borrando: "Comparando y quitando copias", limpiando: "Limpiando Descargas", analizando: "Analizando tus películas",
  quitando: "Aplicando lo elegido", moviendo: "Moviendo películas", vinculando: "Vinculando torrents", cotejando: "Buscando en el tracker", compartiendo: "Añadiendo a Download Station", rastreando: "Preguntando al tracker", reparando: "Reparando enlaces",
  sagas: "Mirando las sagas", revisando: "Comprobando los archivos", subtitulos: "Leyendo los subtítulos", nombrando: "Calculando los nombres", reetiquetando: "Identificando lo elegido", renombrando: "Cambiando los nombres", arreglando: "Arreglando lo que es seguro", olvidadas: "Preguntando a Plex", series: "Revisando tus series" };

async function seguirLimpieza(caja, alTerminar) {
  // Muestra lo que está en marcha hasta que termina; el trabajo sigue aunque cierres la web.
  while (caja.isConnected) {
    let d;
    try { d = await api("GET", "/api/repetidos"); } catch { return; }
    if (!caja.isConnected) return;
    if (!d.fase) return alTerminar(d);
    const que = FASES[d.fase] || "Trabajando";
    caja.innerHTML = `<div class="tarjeta relleno pila"><h2>${que}…</h2>${cargando}<p class="suave">${esc(d.progreso)}</p><p class="suave">Puede tardar. Puedes cerrar la web: sigue solo.</p><div class="fila"><button class="boton" id="parar">Parar</button></div></div>`;
    $("#parar", caja).onclick = (e) => { e.target.disabled = true; api("POST", "/api/repetidos/parar", {}).catch(() => {}); };
    await new Promise((bien) => setTimeout(bien, 2000));
  }
}
const resumenLimpieza = (r, ...fases) => (r && (!fases.length || fases.includes(r.fase)) ? `<div class="prueba ${r.errores.length ? "mal" : ""}"><b>${r.texto ? esc(r.texto) : `${r.hechas} quitad${r.hechas === 1 ? "a" : "as"} · ${tamano(r.liberado)} libres`}</b><span>${r.errores.map(esc).join("<br>")}</span></div>` : "");

const barrasDisco = (discos) => `<section><h3 class="grupo">Discos</h3><div class="tarjeta relleno pila">${discos.map((d) => `<div class="disco"><div class="fila entre"><b>${esc(d.nombre)}</b><small>${tamano(d.libre)} libres de ${tamano(d.total)}${d.se_llena != null ? ` · se llena en unos ${d.se_llena} días` : ""}</small></div>
  <div class="progreso ${d.estado ? "lleno" : ""}"><div style="width:${Math.round(100 - (100 * d.libre) / d.total)}%"></div></div>${d.bajando ? `<small>Bajando: ${tamano(d.bajando)}${d.estado === "no_cabe" ? ". No cabe." : ""}</small>` : ""}</div>`).join("")}</div></section>`;

async function archivosLimpiar(caja) {
  await seguirLimpieza(caja, async (e) => {
    caja.innerHTML = `<p class="suave">Comparando Descargas con tus torrents y tu biblioteca…</p>${cargando}`;
    alMomento(caja, "/api/limpieza", (d) => {
    const sobran = d.sobran;
    const GRUPOS = [["copia", "Ya están en tu biblioteca", true], ["enlace", "Accesos directos que nadie usa", true], ["restos", "Restos (.nfo, .txt, imágenes)", true], ["unica", "Única copia: si los borras, los pierdes", false]];
    caja.innerHTML = `${resumenLimpieza(e.resultado, "limpiando")}<p class="suave nota-lista">Ningún torrent usa esto. Lo que hace falta para compartir no aparece aquí.${d.recientes ? ` ${d.recientes} reciente${d.recientes === 1 ? "" : "s"}: se ofrecerá${d.recientes === 1 ? "" : "n"} cuando pase${d.recientes === 1 ? "" : "n"} ${d.dias > 1 ? `${d.dias} días` : "un día"}.` : ""}</p>${barrasDisco(d.discos)}`
      + (d.ocultables ? `<section><h3 class="grupo">Parecen vacías · ${d.ocultables}</h3><div class="tarjeta"><div class="torrent"><div><small>Solo tienen accesos directos y se están compartiendo: no las borres. Al ocultarlas dejan de verse y siguen compartiéndose. Las próximas se ocultan solas.</small></div><button class="boton primario pequeno" id="ocultar">Ocultar</button></div></div></section>` : "")
      + (d.vacias.length ? `<section><h3 class="grupo">Carpetas vacías · ${d.vacias.length}</h3><div class="tarjeta"><div class="torrent"><div><small>Sin archivos ni accesos directos.</small></div><button class="boton pequeno" id="vacias">Borrar vacías</button></div>
          ${d.vacias.slice(0, 100).map((r) => `<div class="torrent"><div><b>${esc(r.split("/").pop())}</b><small>${esc(r.split("/").slice(0, -1).join("/"))}</small></div></div>`).join("")}</div></section>` : "")
      + (sobran.length ? `<div class="fila"><button class="boton peligro" id="limpiar" disabled>Borrar</button></div>` + GRUPOS.map(([tipo, nombre, marcado]) => {
        const filas = sobran.map((x, i) => [x, i]).filter(([x]) => x.tipo === tipo);
        return filas.length ? `<section><h3 class="grupo">${nombre} · ${filas.length}</h3><div class="tarjeta">
          <div class="torrent"><label class="marcar"><input type="checkbox" data-todos="${tipo}" ${marcado ? "checked" : ""}>Elegir todos</label></div>
          ${filas.map(([x, i]) => `<div class="torrent"><label class="marcar"><input type="checkbox" data-i="${i}" data-grupo="${tipo}" ${marcado ? "checked" : ""}><span><b>${esc(x.nombre)}</b><small>${x.carpeta ? "Carpeta · " : ""}${tipo === "enlace" ? "no ocupa" : `${tamano(x.tamano)}${x.libera ? "" : " · no libera espacio, es un enlace duro"}`}</small></span></label></div>`).join("")}</div></section>` : "";
      }).join("") : d.vacias.length || d.ocultables ? "" : sinNada(d.recientes ? "No hay nada que limpiar por ahora." : "Descargas está limpia: todo lo que hay lo usa algún torrent."));
    if (d.ocultables) $("#ocultar", caja).onclick = async (ev) => {
      ev.target.disabled = true;
      try { const r = await api("POST", "/api/limpieza/ocultar", {}); aviso(r.hechas ? `${r.hechas} ocultas. Siguen compartiéndose.` : "Se ocultarán en unos minutos."); } catch (err) { aviso(err.message, true); }
      archivosLimpiar(caja);
    };
    if (d.vacias.length) $("#vacias", caja).onclick = async (ev) => {
      ev.target.disabled = true;
      try { const r = await api("POST", "/api/limpieza/vacias", {}); aviso(r.hechas === 1 ? "1 carpeta borrada." : `${r.hechas} carpetas borradas.`); } catch (err) { aviso(err.message, true); }
      archivosLimpiar(caja);
    };
    if (!sobran.length) return;
    const libres = (m) => m.reduce((s, i) => s + sobran[i].libera, 0);
    const marcados = elegibles(caja, $("#limpiar", caja), (m) => (m.length ? `Borrar ${m.length} · ${tamano(libres(m))}` : "Borrar"));
    $("#limpiar", caja).onclick = async () => {
      const m = marcados(), unicas = m.filter((i) => sobran[i].tipo === "unica").length;
      if (!(await confirmar(`¿Borrar ${m.length} de Descargas?`, `${unicas ? `¡Ojo! ${unicas} ${unicas === 1 ? "es la única copia y se perderá" : "son la única copia y se perderán"}. ` : ""}Los que son única copia y los restos van a la papelera; los repetidos se borran. Antes de borrar se vuelve a comprobar que ningún torrent los usa.`, "Borrar", true))) return;
      try { await api("POST", "/api/limpieza/borrar", { rutas: m.map((i) => sobran[i].ruta), unicas: unicas > 0 }); }
      catch (err) { aviso(err.message, true); }
      archivosLimpiar(caja);
    };
    });
  });
}

async function archivosRepetidas(caja) {
  await seguirLimpieza(caja, async (d) => {
    let carpetas = [];
    if (d.grupos.length) try { carpetas = (await api("GET", "/api/peliculas")).carpetas; } catch { /* sin analizar: solo se puede quitar */ }
    if (!caja.isConnected) return;
    const total = d.grupos.reduce((s, g) => s + g.tamano * (g.copias.length - 1), 0), corto = (r) => r.split("/").slice(2).join("/");
    caja.innerHTML = `${resumenLimpieza(d.resultado, "borrando", "buscando")}<p class="suave nota-lista">Vídeos idénticos que ocupan espacio dos veces. Los enlaces duros no cuentan.</p>
      <div class="fila"><button class="boton ${d.buscado ? "" : "primario"}" id="buscar">${icono("fuentes")}${d.buscado ? "Volver a buscar" : "Buscar repetidas"}</button>${d.grupos.length ? '<button class="boton peligro" id="borrar-rep" disabled>Quitar</button>' : ""}</div>
      ${d.grupos.length ? `<section><h3 class="grupo">${d.grupos.length} repetidas · ${tamano(total)}</h3><div class="tarjeta">
        <div class="torrent"><label class="marcar"><input type="checkbox" data-todos="r">Elegir todas</label></div>
        ${d.grupos.map((g, i) => `<div class="torrent repetida"><label class="marcar"><input type="checkbox" data-i="${i}" data-grupo="r"><small>${tamano(g.tamano)} · marca cuál se queda</small></label><button class="boton fantasma pequeno suelta" data-dejar="r:${esc(g.id)}">Dejar las dos</button>
          <div class="pila copias">${g.copias.map((c, k) => `<label class="marcar"><input type="radio" name="g${i}" value="${k}" ${k ? "" : "checked"}><span>${esc(corto(c))}</span></label>`).join("")}${selectorCarpeta(`data-carpeta data-llevar="${i}"`, carpetas, "", '<option value="dejar">Se queda en su carpeta</option>')}</div></div>`).join("")}</div></section>` : d.buscado ? sinNada("No hay nada repetido.") : ""}`;
    $("#buscar", caja).onclick = async () => { try { await api("POST", "/api/repetidos/buscar", {}); } catch (e) { aviso(e.message, true); } archivosRepetidas(caja); };
    if (!d.grupos.length) return;
    const libres = (m) => m.reduce((s, i) => s + d.grupos[i].tamano * (d.grupos[i].copias.length - 1), 0);
    activarCarpetas(caja);
    $$("[data-dejar]", caja).forEach((b) => (b.onclick = async () => { try { await api("POST", "/api/peliculas/dejar", { clave: b.dataset.dejar }); } catch (e) { aviso(e.message, true); } archivosRepetidas(caja); }));
    const marcados = elegibles(caja, $("#borrar-rep", caja), (m) => (m.length ? `Quitar ${m.length} · ${tamano(libres(m))}` : "Quitar"));
    $("#borrar-rep", caja).onclick = async () => {
      const m = marcados();
      if (!(await confirmar(`¿Quitar las copias de ${m.length === 1 ? "este vídeo" : `${m.length} vídeos`}?`, `Cada copia se compara entera con la que se queda y, si no es idéntica, no se toca. Los torrents siguen compartiendo.\n\n${avisoPapelera}`, "Quitar", true))) return;
      try { await api("POST", "/api/repetidos/borrar", { grupos: m.map((i) => ({ id: d.grupos[i].id, conservar: d.grupos[i].copias[+$(`input[name=g${i}]:checked`, caja).value], carpeta: ((x) => (x === "dejar" ? "" : x))($(`[data-llevar="${i}"]`, caja).value) })) }); }
      catch (e) { aviso(e.message, true); }
      archivosRepetidas(caja);
    };
  });
}

const corta = (r) => esc(r.split("/").slice(2).join("/"));
const botonAnalizar = (d) => `<div class="fila"><button class="boton ${d.hecho ? "" : "primario"}" id="analizar">${icono("fuentes")}${d.hecho ? "Volver a analizar" : "Analizar mis películas"}</button></div>
  ${d.error ? `<div class="aviso ambar">${icono("info")}<p>${esc(d.error)}</p></div>` : ""}`;
const calidadDe = (m) => [m.resolucion, m.hdr, m.codec_video, [m.codec_audio, m.canales, m.atmos].filter(Boolean).join(" "), (m.idiomas_audio || []).join("+")].filter(Boolean).map(esc).join(" · ");

async function pedirPeliculas(caja, pintar) {
  await seguirLimpieza(caja, async (e) => {
    let d;
    try { d = await api("GET", "/api/peliculas"); } catch (err) { if (caja.isConnected) caja.innerHTML = sinNada(esc(err.message)); return; }
    if (!caja.isConnected) return;
    pintar(d, e.resultado);
    if ($("#analizar", caja)) $("#analizar", caja).onclick = async () => { try { await api("POST", "/api/peliculas/analizar", {}); } catch (err) { aviso(err.message, true); return; } pedirPeliculas(caja, pintar); };
    $$("[data-dejar]", caja).forEach((b) => (b.onclick = async () => { try { await api("POST", "/api/peliculas/dejar", { clave: b.dataset.dejar }); } catch (err) { aviso(err.message, true); } pedirPeliculas(caja, pintar); }));
  });
}

async function archivosVersiones(caja) {
  await pedirPeliculas(caja, (d, resultado) => {
    const sobra = (v) => v.copias.slice(1).reduce((s, c) => s + c.tamano, 0), es4k = (c) => c.media.resolucion === "2160p";
    const opciones = (c, k) => `<option value="dejar" ${k ? "" : "selected"}>Se queda aquí</option><option value="quitar" ${k ? "selected" : ""}>Quitar</option>`;
    caja.innerHTML = `${resumenLimpieza(resultado, "quitando", "analizando")}<p class="suave nota-lista">Elige qué hacer con cada copia: quitarla, dejarla o llevarla a otra carpeta. Primero sale la mejor.</p>${botonAnalizar(d)}${d.versiones.length ? tarjetaCriterio(d) : ""}
      ${d.versiones.length ? `<section><h3 class="grupo">${d.versiones.length} con varias versiones · ${tamano(d.versiones.reduce((s, v) => s + sobra(v), 0))} de más</h3><div class="tarjeta" id="lista-v">
        ${d.versiones.map((v, i) => `<div class="torrent repetida"><label class="marcar"><input type="checkbox" data-i="${i}" data-grupo="v"><span><b>${esc(v.titulo)} (${esc(v.anio)})</b></span></label>
          ${v.duraciones ? '<small class="ojo">Duran distinto: puede ser otro montaje o una mal identificada.</small>' : ""}<small class="ojo" data-duda="${i}" hidden>Mírala tú: ${esc(v.criterio.duda)}</small>
          <div class="pila copias">${v.copias.map((c, k) => `<div><span class="calidad">${calidadDe(c.media) || "Calidad desconocida"}</span>
            <small>${tamano(c.tamano)}${c.minutos ? ` · ${c.minutos} min` : ""}${c.torrent ? " · la usa un torrent" : ""}</small><small>${corta(c.ruta)}</small>
            ${selectorCarpeta(`data-carpeta data-v="${i}" data-c="${k}" aria-label="Qué hacer"`, d.carpetas.filter((x) => x !== c.base), "", opciones(c, k))}</div>`).join("")}
          <div class="fila">${v.copias.some(es4k) && !v.copias.every(es4k) ? `<button class="boton pequeno" data-separar="${i}">Guardar las dos, separadas</button>` : ""}<button class="boton fantasma pequeno" data-dejar="${esc(v.id)}">Dejar como está</button></div></div></div>`).join("")}</div></section>`
        : d.hecho ? sinNada("No tienes ninguna película en varias versiones.") : ""}
      ${d.versiones.length ? barra("", "aplicar-v") : ""}`;
    if (!d.versiones.length) return;
    const sel = (i, k) => $(`select[data-v="${i}"][data-c="${k}"]`, caja);
    const accion = (i) => d.versiones[i].copias.map((c, k) => [c, sel(i, k).value]);
    const marcados = elegibles(caja, $("#aplicar-v", caja), (m) => `Aplicar a ${m.length}`);
    const marcar = (i) => { $(`[data-i="${i}"]`, caja).checked = true; caja.onchange({ target: caja }); };
    activarCarpetas(caja, (s) => marcar(s.dataset.v));
    activarCriterio(caja, d, (i, k, a) => { const s = sel(i, k); if (a.startsWith("/") && !$$("option", s).some((o) => o.value === a)) s.insertAdjacentHTML("beforeend", `<option value="${esc(a)}">Llevar a ${corta(a)}</option>`); s.value = a; });
    $$("[data-separar]", caja).forEach((b) => (b.onclick = () => {
      const i = b.dataset.separar;
      d.versiones[i].copias.forEach((c, k) => { sel(i, k).value = c.destino && c.destino !== c.base ? c.destino : "dejar"; if (!sel(i, k).value) sel(i, k).value = "dejar"; });
      marcar(i);
    }));
    $("#aplicar-v", caja).onclick = async () => {
      const m = marcados(), todo = m.flatMap(accion);
      if (m.some((i) => accion(i).every(([, a]) => a === "quitar"))) return aviso("De cada película tiene que quedar al menos una.", true);
      const fuera = todo.filter(([, a]) => a === "quitar"), van = todo.filter(([, a]) => a.startsWith("/")), usadas = fuera.filter(([c]) => c.torrent).length;
      const grupos = m.map((i) => ({ id: d.versiones[i].id, acciones: Object.fromEntries(accion(i).map(([c, a]) => [c.ruta, a])) }));
      if (!(await probar("versiones", grupos, `¿Aplicar a ${m.length === 1 ? "esta película" : `${m.length} películas`}?`, "", "Aplicar", todo.some(([, a]) => a === "quitar")))) return;
      try { await api("POST", "/api/peliculas/quitar", { grupos }); } catch (err) { aviso(err.message, true); }
      archivosVersiones(caja);
    };
  });
}

// Tu criterio para las versiones: se guarda y deja marcado lo que haría, sin aplicar nada.
const tarjetaCriterio = (d) => {
  const c = d.criterio, elegir = (id, ...ops) => `<select data-criterio="${id}">${ops.map(([x, n]) => `<option value="${x}" ${c[id] === x ? "selected" : ""}>${n}</option>`).join("")}</select>`;
  const casilla = (id, n, ayuda) => `<label class="interruptor"><input type="checkbox" data-criterio="${id}" ${c[id] ? "checked" : ""}><span>${n}<span class="ayuda">${ayuda}</span></span></label>`;
  return `<section id="criterio"><h3 class="grupo">Tu criterio</h3><div class="tarjeta relleno pila"><div class="dos-col">
      <label class="campo">Me quedo con${elegir("quedan", ["una", "Una sola"], ["dos", "La 4K y la mejor de las demás"])}</label>
      ${c.quedan === "una" ? `<label class="campo">Prefiero${elegir("prefiero", ["2160p", "4K, si la hay"], ["1080p", "1080p, que ocupa menos"])}</label>` : ""}
      <label class="campo">A igual calidad${elegir("tamano", ["grande", "La más grande"], ["pequena", "La más pequeña"])}</label></div>
      ${casilla("idioma", "Antes que nada, que tenga tu idioma", "Una en castellano gana a otra de más calidad que no lo tenga.")}
      ${casilla("torrents", "No quitar las que usa un torrent", "Quitarlas no libera espacio hasta que dejas de compartirlas.")}
      <div class="fila"><button class="boton primario" id="marcar-criterio">Marcar con mi criterio</button></div><p class="suave" id="dice-criterio">No cambia nada: solo deja marcado qué haría.</p></div></section>`;
};
function activarCriterio(caja, d, poner) {
  const zona = $("#criterio", caja);
  $$("[data-criterio]", zona).forEach((x) => (x.onchange = async (e) => {
    e.stopPropagation();
    const nuevo = { ...d.criterio, [x.dataset.criterio]: x.type === "checkbox" ? x.checked : x.value };
    try { await api("PUT", "/api/ajustes", { criterio_versiones: nuevo }); } catch (err) { aviso(err.message, true); }
    if (caja.isConnected) archivosVersiones(caja);
  }));
  $("#marcar-criterio", zona).onclick = () => {
    let n = 0, dudas = 0, bytes = 0;
    d.versiones.forEach((v, i) => {
      const duda = !!v.criterio.duda, c = $(`#lista-v [data-i="${i}"]`, caja);
      $(`[data-duda="${i}"]`, caja).hidden = !duda; c.checked = !duda;
      if (duda) return void dudas++;
      n++;
      v.copias.forEach((x, k) => { const a = v.criterio.acciones[x.ruta]; poner(i, k, a); if (a === "quitar") bytes += x.tamano; });
    });
    caja.onchange({ target: caja });
    $("#dice-criterio", zona).textContent = `${n} marcada${n === 1 ? "" : "s"}: se quitarían ${tamano(bytes)}.${dudas ? ` ${dudas} ${dudas === 1 ? "queda" : "quedan"} sin marcar porque hay dudas.` : ""} Repásalas y pulsa «Aplicar».`;
  };
}
const avisoPapelera = "Van a la papelera (Archivos → Papelera), salvo que la tengas desactivada.";

async function archivos4K(caja) {
  await pedirPeliculas(caja, (d, resultado) => {
    const grupos = [[true, "4K fuera de su carpeta"], [false, "No son 4K, pero están en la carpeta 4K"]];
    caja.innerHTML = `${resumenLimpieza(resultado, "moviendo", "analizando")}<p class="suave nota-lista">Se mira la resolución del propio archivo, no su nombre. Los torrents siguen compartiendo después de moverla.</p>${botonAnalizar(d)}
      ${d.hecho && !d.cuatrok.length ? sinNada("Todas están en su carpeta.") : ""}
      ${grupos.map(([es, titulo]) => { const filas = d.cuatrok.map((x, i) => [x, i]).filter(([x]) => x.es4k === es); return filas.length ? `<section><h3 class="grupo">${titulo} · ${filas.length}</h3><div class="tarjeta"><div class="torrent"><label class="marcar"><input type="checkbox" data-todos="k${es}">Elegir todas</label></div>
        ${filas.map(([x, i]) => `<div class="torrent repetida"><label class="marcar"><input type="checkbox" data-i="${i}" data-grupo="k${es}"><span><b>${esc(x.titulo)} (${esc(x.anio)})</b><small>${tamano(x.tamano)} · ${corta(x.ruta)}</small></span></label><div class="copias fila">${selectorCarpeta(`data-carpeta data-a="${i}" aria-label="Carpeta de destino"`, d.carpetas, x.destino)}<button class="boton fantasma pequeno" data-dejar="${esc(x.clave)}">Dejarla ahí</button></div></div>`).join("")}</div></section>` : ""; }).join("")}
      ${d.cuatrok.length ? barra(`${selectorCarpeta('data-carpeta id="todas-a" aria-label="Carpeta para todas"', d.carpetas, "", '<option value="">Cada una a la suya</option>')}`, "mover-k") : ""}`;
    if (!d.cuatrok.length) return;
    const marcados = elegibles(caja, $("#mover-k", caja), (m) => `Mover ${m.length}`);
    activarCarpetas(caja);
    $("#mover-k", caja).onclick = () => moverElegidas(marcados().map((i) => ({ ruta: d.cuatrok[i].ruta, tamano: d.cuatrok[i].tamano, carpeta: $("#todas-a", caja).value || $(`[data-a="${i}"]`, caja).value })), () => archivos4K(caja));
  });
}

async function moverElegidas(pedidos, alTerminar) {
  if (pedidos.some((p) => !p.carpeta.startsWith("/"))) return aviso("Elige una carpeta para cada una.", true);
  if (!(await probar("mover", pedidos, `¿Mover ${pedidos.length === 1 ? "esta película" : `${pedidos.length} películas`}?`, "Entre discos se copia, se compara entera y solo entonces se quita la de antes: puede tardar horas. Después puedes deshacerlo en Historial.", "Mover"))) return;
  try { await api("POST", "/api/mover", { pedidos }); } catch (e) { aviso(e.message, true); }
  alTerminar();
}

async function archivosRepartir(caja) {
  await seguirLimpieza(caja, async (e) => {
    let d;
    try { d = await api("GET", "/api/repartir"); } catch (err) { if (caja.isConnected) caja.innerHTML = sinNada(esc(err.message)); return; }
    if (!caja.isConnected) return;
    const p = d.propuestas;
    caja.innerHTML = `${resumenLimpieza(e.resultado, "moviendo")}${barrasDisco(d.discos)}${!d.analizado ? botonAnalizar({ hecho: false }) + sinNada("Analiza primero tus películas para proponer cuáles mover.") : p.length ? `<p class="suave nota-lista">Con esto, cada disco quedaría con al menos un ${d.objetivo} % libre. Van primero las más grandes, para mover menos.</p>
      <section id="repartir-lista"><div class="tarjeta"><div class="torrent"><label class="marcar"><input type="checkbox" data-todos="m" checked>Elegir todas</label></div>${p.map((x, i) => `<div class="torrent"><label class="marcar"><input type="checkbox" data-i="${i}" data-grupo="m" checked><span><b>${esc(x.titulo)} (${esc(x.anio)})</b><small>${tamano(x.tamano)} · de ${esc(x.de)} a ${corta(x.carpeta)}</small></span></label></div>`).join("")}</div></section>${barra("", "mover-r")}` : sinNada(esc(d.motivo))}`;
    if ($("#analizar", caja)) $("#analizar", caja).onclick = async () => { try { await api("POST", "/api/peliculas/analizar", {}); } catch (err) { return aviso(err.message, true); } archivosRepartir(caja); };
    if (!p.length) return;
    const marcados = elegibles(caja, $("#mover-r", caja), (m) => `Mover ${m.length} · ${tamano(m.reduce((s, i) => s + p[i].tamano, 0))}`);
    $("#mover-r", caja).onclick = () => moverElegidas(marcados().map((i) => p[i]), () => archivosRepartir(caja));
  });
}

async function archivosPapelera(caja) {
  let d;
  try { d = await api("GET", "/api/papelera"); } catch (e) { if (caja.isConnected) caja.innerHTML = sinNada(esc(e.message)); return; }
  if (!caja.isConnected) return;
  caja.innerHTML = `<p class="suave nota-lista">${d.dias ? `Se vacía sola a los ${d.dias} días. Mientras tanto, sigue ocupando espacio en su disco.` : "Está desactivada: lo que quites se borra en el momento."} Se cambia en Ajustes → Reglas y papelera.</p>
    ${d.cosas.length ? `<section><h3 class="grupo">${d.cosas.length} · ${tamano(d.cosas.reduce((s, c) => s + c.tamano, 0))}</h3><div class="tarjeta"><div class="torrent"><label class="marcar"><input type="checkbox" data-todos="p">Elegir todo</label></div>
      ${d.cosas.map((c, i) => `<div class="torrent"><label class="marcar"><input type="checkbox" data-i="${i}" data-grupo="p"><span><b>${esc(c.nombre)}</b><small>${tamano(c.tamano)} · quedan ${enDias(c.queda)}</small><small>${corta(c.origen)}</small></span></label><button class="boton pequeno" data-recuperar="${esc(c.id)}">Recuperar</button></div>`).join("")}</div></section>${barra("", "vaciar", "peligro")}` : sinNada("La papelera está vacía.")}`;
  $$("[data-recuperar]", caja).forEach((b) => (b.onclick = async () => { try { await api("POST", "/api/papelera/restaurar", { id: b.dataset.recuperar }); aviso("Ha vuelto a su sitio."); } catch (e) { aviso(e.message, true); } archivosPapelera(caja); }));
  if (!d.cosas.length) return;
  const marcados = elegibles(caja, $("#vaciar", caja), (m) => `Borrar ${m.length} para siempre`);
  $("#vaciar", caja).onclick = async () => {
    const m = marcados();
    if (!(await confirmar("¿Borrar para siempre?", `${m.map((i) => `· ${d.cosas[i].nombre}`).slice(0, 12).join("\n")}${m.length > 12 ? `\ny ${m.length - 12} más` : ""}\n\nYa no se podrán recuperar.`, "Borrar", true))) return;
    try { const r = await api("POST", "/api/papelera/vaciar", { ids: m.map((i) => d.cosas[i].id) }); aviso(`${tamano(r.liberado)} libres.`); } catch (e) { aviso(e.message, true); }
    archivosPapelera(caja);
  };
}

// Apartados de la colección: espera a lo que esté en marcha, pide los datos y pinta.
async function pedirColeccion(caja, que, pintar) {
  await seguirLimpieza(caja, async (e) => {
    let d;
    try { d = await api("GET", `/api/coleccion/${que}`); } catch (err) { if (caja.isConnected) caja.innerHTML = sinNada(esc(err.message)); return; }
    if (!caja.isConnected) return;
    const otra = () => pedirColeccion(caja, que, pintar);
    pintar(d, (...fases) => resumenLimpieza(e.resultado, ...fases), otra);
    $$("[data-buscar]", caja).forEach((b) => (b.onclick = async () => { try { await api("POST", `/api/coleccion/${que}`, {}); } catch (err) { return aviso(err.message, true); } otra(); }));
    $$("[data-dejar]", caja).forEach((b) => (b.onclick = async () => { try { await api("POST", "/api/peliculas/dejar", { clave: b.dataset.dejar }); } catch (err) { aviso(err.message, true); } otra(); }));
    $$("[data-tracker]", caja).forEach((b) => (b.onclick = () => buscarEnTracker(...JSON.parse(b.dataset.tracker))));
    $$("[data-ir-tracker]", caja).forEach((b) => (b.onclick = irATracker));
  });
}
const botonBuscar = (texto, primero) => `<div class="fila"><button class="boton ${primero ? "primario" : ""}" data-buscar>${icono("fuentes")}${texto}</button></div>`;
const faltaAnalizar = botonAnalizar({ hecho: false }) + sinNada("Analiza primero tus películas para proponer cuáles mover.");
const botonTracker = (hay, ...datos) => (hay ? `<button class="boton pequeno" data-tracker="${esc(JSON.stringify(datos))}">Buscar</button>` : "");

const ventanaTracker = (titulo, detalle) => $("#opciones", abrirModal(`<header><div><h2>${esc(titulo)}</h2><p class="suave">${detalle}</p></div><button class="boton fantasma" data-cerrar aria-label="Cerrar">✕</button></header>
    <div class="cuerpo pila" id="opciones">${cargando}</div><footer><button class="boton" data-cerrar>Cerrar</button></footer>`, "medio"));
function pintarOpciones(caja, lista, vacio = "No hay nada en el tracker.") {
  caja.innerHTML = lista.length ? `<div class="tarjeta">${lista.map((x, i) => `<div class="torrent"><div><b>${esc(x.nombre)}</b><small>${tamano(x.tamano)} · ${x.semillas} semillas${x.freeleech ? " · freeleech" : ""}${x.castellano ? "" : " · quizá sin castellano"}</small></div><button class="boton pequeno" data-bajar="${i}">Descargar</button></div>`).join("")}</div>` : `<p class="suave">${vacio}</p>`;
  $$("[data-bajar]", caja).forEach((b) => (b.onclick = async () => {
    const x = lista[+b.dataset.bajar];
    if (b.dataset.seguro !== "1") { b.dataset.seguro = "1"; b.textContent = "¿Seguro?"; b.classList.add("primario"); return; }
    b.disabled = true;
    try { await api("POST", "/api/tracker", { id: x.id, tamano: x.tamano }); b.textContent = "Añadido"; aviso("Añadido a Download Station."); } catch (e) { b.disabled = false; aviso(e.message, true); }
  }));
}
const pedirOpciones = async (tipo, tmdb, temporada) => (await api("GET", `/api/tracker?tipo=${tipo}&tmdb=${tmdb}${temporada ? `&temporada=${temporada}` : ""}`)).opciones;
async function buscarEnTracker(titulo, tipo, tmdb, temporada) {
  const caja = ventanaTracker(titulo, `${temporada ? `Temporada ${temporada} · ` : ""}Lo que descargues cuenta para tu ratio`);
  try { pintarOpciones(caja, await pedirOpciones(tipo, tmdb, temporada)); } catch (e) { caja.innerHTML = `<p>${esc(e.message)}</p>`; }
}
// Todas las temporadas incompletas de una serie, de una en una para no abusar del tracker.
async function buscarSerieEntera(titulo, tmdb, temporadas) {
  const caja = ventanaTracker(titulo, "Lo que descargues cuenta para tu ratio");
  caja.innerHTML = temporadas.map((t) => `<section><h3 class="grupo">Temporada ${t}</h3><div data-t="${t}"><p class="suave">En cola…</p></div></section>`).join("");
  for (const t of temporadas) {
    const sitio = $(`[data-t="${t}"]`, caja);
    if (!sitio || !sitio.isConnected) return;
    sitio.innerHTML = '<p class="suave">Buscando…</p>';
    try { pintarOpciones(sitio, await pedirOpciones("serie", tmdb, t), "Nada en el tracker."); } catch (e) { sitio.innerHTML = `<p class="ojo">${esc(e.message)}</p>`; }
  }
}

const archivosSagas = (caja) => pedirColeccion(caja, "sagas", (d, resumen) => {
  caja.innerHTML = `${resumen("sagas")}${!d.analizado ? faltaAnalizar : `<p class="suave nota-lista">Solo cuentan las ya estrenadas, según TMDB.</p>${botonBuscar(d.hecho ? "Volver a mirar" : "Mirar mis sagas", !d.hecho)}${d.hecho && !d.tracker ? pideTracker() : ""}
    ${d.sagas.length ? `<section><h3 class="grupo">Incompletas · ${d.sagas.length}</h3><div class="tarjeta">${d.sagas.map((s) => `<div class="torrent repetida"><div class="fila entre"><b>${esc(s.nombre)}</b><button class="boton fantasma pequeno" data-dejar="${esc(s.clave)}">No me interesa</button></div>
      <small>Tienes: ${s.tengo.map((p) => `${esc(p.titulo)} (${p.anio})`).join(", ")}</small>${s.faltan.map((p) => `<div class="fila entre"><small class="ojo">Falta: ${esc(p.titulo)} (${p.anio})</small>${botonTracker(d.tracker, `${p.titulo} (${p.anio})`, "pelicula", p.id)}</div>`).join("")}</div>`).join("")}</div></section>` : d.hecho ? sinNada("No te falta ninguna.") : ""}`}`;
});

const archivosDanados = (caja) => pedirColeccion(caja, "danados", (d, resumen, otra) => {
  caja.innerHTML = `${resumen("revisando", "quitando")}${!d.analizado ? faltaAnalizar : `<p class="suave nota-lista">Mira que cada vídeo se lea y dure lo que debe. Los que comparte Download Station se comparan además con su .torrent, en varios puntos del archivo.</p>${botonBuscar(d.revisados ? "Volver a comprobar" : "Comprobar mis archivos", !d.revisados)}
    ${d.danados.length ? `<section><h3 class="grupo">Revisa estos · ${d.danados.length}</h3><div class="tarjeta"><div class="torrent"><label class="marcar"><input type="checkbox" data-todos="d">Elegir todos</label></div>${d.danados.map((x, i) => `<div class="torrent"><label class="marcar"><input type="checkbox" data-i="${i}" data-grupo="d"><span><b>${esc(x.nombre)}</b><small class="ojo">${esc(x.motivo)}</small><small>${tamano(x.tamano)} · ${corta(x.ruta)}</small></span></label></div>`).join("")}</div></section>${barra("", "quitar-c", "peligro")}`
      : d.revisados ? sinNada(`Ninguno dañado. ${d.revisados.peliculas} películas y ${d.revisados.torrents} torrents comprobados.`) : ""}`}`;
  if (d.danados.length && d.analizado) activarQuitar(caja, d.danados, otra);
});

function activarQuitar(caja, lista, otra) {
  const marcados = elegibles(caja, $("#quitar-c", caja), (m) => `Quitar ${m.length} · ${tamano(m.reduce((s, i) => s + lista[i].tamano, 0))}`);
  $("#quitar-c", caja).onclick = async () => {
    const m = marcados().map((i) => lista[i]), rutas = m.map((x) => x.ruta);
    if (!(await probar("quitar", rutas, `¿Quitar ${m.length === 1 ? "esta película" : `${m.length} películas`} de tu biblioteca?`, "", "Quitar", true))) return;
    try { await api("POST", "/api/coleccion/quitar", { elegidos: rutas }); } catch (e) { aviso(e.message, true); }
    otra();
  };
}

const archivosOlvidadas = (caja) => pedirColeccion(caja, "olvidadas", (d, resumen, otra) => {
  const l = d.olvidadas || [];
  caja.innerHTML = `${resumen("olvidadas", "quitando")}${!d.plex ? `<div class="aviso">${icono("info")}<p>Conecta Plex en Ajustes: es quien sabe lo que se ha visto.</p></div>` : !d.analizado ? faltaAnalizar : `<p class="suave nota-lista">Añadidas a Plex hace más de un año y que, según su historial, no ha visto ni empezado nadie con acceso a tu servidor. Primero las más grandes.</p>${botonBuscar(d.olvidadas ? "Volver a preguntar a Plex" : "Preguntar a Plex", !d.olvidadas)}
    ${l.length ? `<section><h3 class="grupo">${l.length} sin ver · ${tamano(l.reduce((s, x) => s + x.tamano, 0))}</h3><div class="tarjeta">${l.map((x, i) => `<div class="torrent"><label class="marcar"><input type="checkbox" data-i="${i}" data-grupo="o"><span><b>${esc(x.titulo)} (${esc(x.anio)})</b><small>${tamano(x.tamano)} · desde ${new Date(x.desde * 1000).toLocaleDateString("es-ES", { month: "long", year: "numeric" })}${x.torrent ? " · la usa un torrent" : ""}</small></span></label><button class="boton fantasma pequeno" data-dejar="${esc(x.clave)}">La quiero</button></div>`).join("")}</div></section>${barra("", "quitar-c", "peligro")}` : d.olvidadas ? sinNada("Todo lo que lleva más de un año se ha visto.") : ""}`}`;
  if (l.length && d.plex && d.analizado) activarQuitar(caja, l, otra);
});

const archivosIdioma = (caja) => pedirColeccion(caja, "idioma", (d, resumen) => {
  const todas = [...d.sin, ...d.con];
  const fila = (x) => `<div class="torrent"><label class="marcar"><input type="checkbox" data-i="${todas.indexOf(x)}" data-grupo="i"><span><b>${esc(x.titulo)} (${esc(x.anio)})</b><small>Audio: ${x.audio.map(esc).join(", ")}${x.sin_leer ? "" : ` · subtítulos: ${x.subtitulos.map(esc).join(", ") || "ninguno"}`} · ${tamano(x.tamano)}</small>${x.mejor ? `<small class="bien">En el tracker: ${esc(x.mejor.nombre)} · ${tamano(x.mejor.tamano)}</small>` : ""}</span></label>
    <div class="acciones-nombre">${x.mejor ? `<button class="boton pequeno" data-mejorar="${esc(x.ruta)}">Descargar</button>` : ""}<button class="boton fantasma pequeno" data-luego="${esc(x.clave)}" title="Vuelve a salir dentro de un mes">Ignorar</button><button class="boton fantasma pequeno" data-dejar="${esc(x.clave)}" title="No vuelve a salir">Admitir</button></div></div>`;
  caja.innerHTML = `${resumen("subtitulos", "cotejando")}${!d.analizado ? faltaAnalizar : `${d.pendientes ? `<div class="aviso">${icono("info")}<p style="flex:1">De ${d.pendientes} aún no sé qué subtítulos llevan dentro.</p><button class="boton pequeno" data-buscar>Leerlos</button></div>` : ""}
    ${d.tracker ? (d.sin.length + d.con.length ? `<div class="fila"><button class="boton" id="cotejar">${icono("fuentes")}Buscar en castellano en el tracker</button></div>` : "") : pideTracker()}
    ${d.sin.length ? `<section><h3 class="grupo">Ni audio ni subtítulos · ${d.sin.length}</h3><div class="tarjeta">${d.sin.map(fila).join("")}</div></section>` : sinNada("Todas tienen audio o subtítulos en tu idioma.")}
    ${d.con.length ? P.mas(`Solo subtítulos · ${d.con.length}`, `<div class="tarjeta">${d.con.map(fila).join("")}</div>`) : ""}
    ${todas.length ? barra("", "quitar-c", "peligro") : ""}`}`;
  $$("[data-luego]", caja).forEach((b) => (b.onclick = async () => { try { await api("POST", "/api/peliculas/luego", { clave: b.dataset.luego }); } catch (e) { return aviso(e.message, true); } archivosIdioma(caja); }));
  if (todas.length && $("#quitar-c", caja)) activarQuitar(caja, todas, () => archivosIdioma(caja));
  if ($("#cotejar", caja)) $("#cotejar", caja).onclick = async () => { try { await api("POST", "/api/peliculas/cotejar", {}); } catch (e) { return aviso(e.message, true); } archivosIdioma(caja); };
  activarMejorar(caja, todas, () => archivosIdioma(caja));
});

const archivosSoltar = (caja) => pedirColeccion(caja, "soltar", (d, resumen, otra) => {
  const l = d.torrents, gana = l.reduce((s, x) => s + x.libera, 0);
  caja.innerHTML = !d.ds ? sinNada("Conecta Download Station en Ajustes.") : `<p class="suave nota-lista">Han cumplido ${d.dias ? `los ${d.dias} días de tu tracker` : "al menos 3 días"}, tienen ratio 1 o más y 10 semillas o más. Tus películas no se tocan.</p>
    ${l.length && !gana ? '<p class="suave nota-lista">Ninguno ocupa sitio: son accesos a tu biblioteca. Quitarlos no libera espacio.</p>' : ""}
    ${l.length ? `${gana ? `<div class="fila"><label class="campo" style="flex:1">¿Cuánto sitio quieres hacer? (GB)<input type="number" min="1" id="gb-hacer" placeholder="Ej.: 200"></label></div><p class="suave" id="gb-nota">Como mucho, ${tamano(gana)}. Se eligen solos los que más liberan hasta llegar.</p>` : ""}<section><h3 class="grupo">${l.length} que puedes quitar</h3><div class="tarjeta"><div class="torrent"><label class="marcar"><input type="checkbox" data-todos="q">Elegir todos</label></div>${l.map((x, i) => `<div class="torrent"><label class="marcar"><input type="checkbox" data-i="${i}" data-grupo="q"><span><b>${esc(x.titulo)}</b><small>Ratio ${x.ratio.toLocaleString("es-ES")} · ${x.semillas} semillas · ${x.dias} días${x.libera ? ` · podrás liberar ${tamano(x.libera)} en Limpiar` : " · no ocupa sitio"}</small></span></label></div>`).join("")}</div></section>${barra("", "soltar", "peligro")}` : sinNada("Ahora mismo no hay ninguno. Necesitan el tiempo mínimo, ratio 1 y 10 semillas.")}`;
  if (!l.length) return;
  const marcados = elegibles(caja, $("#soltar", caja), (m) => `Dejar de compartir ${m.length}`);
  if (gana) $("#gb-hacer", caja).oninput = (e) => {
    let falta = (+e.target.value || 0) * 1024 ** 3;
    const orden = l.map((x, i) => [x, i]).filter(([x]) => x.libera).sort((a, b) => b[0].libera - a[0].libera);
    $$("[data-i]", caja).forEach((c) => (c.checked = false));
    for (const [x, i] of orden) { if (falta <= 0) break; $(`[data-i="${i}"]`, caja).checked = true; falta -= x.libera; }
    $("#gb-nota", caja).textContent = falta > 0 ? `No llega: entre todos liberan ${tamano(gana)}.` : `Como mucho, ${tamano(gana)}. Se eligen solos los que más liberan hasta llegar.`;
    caja.dispatchEvent(new Event("change"));
  };
  $("#soltar", caja).onclick = async () => {
    const m = marcados();
    if (!(await confirmar(`¿Dejar de compartir ${m.length === 1 ? "este torrent" : `${m.length} torrents`}?`, "Se quitan de Download Station, con sus accesos directos de Descargas. Tu biblioteca no se toca.\nPara volver a compartirlos necesitarás su .torrent.", "Quitar", true))) return;
    try { const r = await api("POST", "/api/coleccion/soltar", { elegidos: m.map((i) => l[i].id) }); aviso(`${r.hechos} quitado${r.hechos === 1 ? "" : "s"}.${r.errores[0] ? ` ${r.errores[0]}` : ""}`, !!r.errores.length); } catch (e) { aviso(e.message, true); }
    otra();
  };
});

const archivosSeries = (caja) => pedirColeccion(caja, "series", (d, resumen, otra) => {
  const numeros = (l) => l.length > 12 ? `${l.slice(0, 12).join(", ")} y ${l.length - 12} más` : l.join(", ");
  caja.innerHTML = `${resumen("series", "quitando")}<p class="suave nota-lista">${d.hecho ? `Series: ${d.total} · episodios: ${d.episodios}. ` : ""}Solo cuentan los ya emitidos, según TMDB. No incluye especiales.</p>${botonBuscar(d.hecho ? "Volver a revisar" : "Revisar mis series", !d.hecho)}${d.hecho && !d.tracker ? pideTracker() : ""}
    ${d.repetidos.length ? `<section id="rep-series"><h3 class="grupo">Episodios repetidos · ${d.repetidos.length}</h3><div class="tarjeta"><div class="torrent"><label class="marcar"><input type="checkbox" data-todos="e">Elegir todos</label></div>${d.repetidos.map((r, i) => `<div class="torrent repetida"><label class="marcar"><input type="checkbox" data-i="${i}" data-grupo="e"><span><b>${esc(r.titulo)} ${esc(r.episodio)}</b>${r.duraciones ? '<small class="ojo">Duran distinto: compruébalo.</small>' : ""}</span></label>
      <div class="pila copias">${r.copias.map((c, k) => `<label class="marcar"><input type="radio" name="e${i}" value="${k}" ${k ? "" : "checked"}><span><span class="calidad">${calidadDe(c.media) || "Calidad desconocida"}</span><small>${tamano(c.tamano)}${c.minutos ? ` · ${c.minutos} min` : ""}${c.torrent ? " · lo usa un torrent" : ""}</small><small>${corta(c.ruta)}</small></span></label>`).join("")}<div><button class="boton fantasma pequeno" data-dejar="${esc(r.id)}">Dejar los dos</button></div></div></div>`).join("")}</div>${barra("", "quitar-e", "peligro")}</section>` : ""}
    ${d.faltan.length ? `<section><h3 class="grupo">Con episodios que faltan · ${d.faltan.length}</h3><div class="tarjeta">${d.faltan.map((f) => `<div class="torrent repetida"><div class="fila entre"><b>${esc(f.titulo)}${f.anio ? ` (${esc(f.anio)})` : ""}</b><span class="fila">${d.tracker && f.sueltos.length + f.enteras.length > 1 ? `<button class="boton pequeno" data-serie-entera="${esc(JSON.stringify([f.titulo, f.id, [...f.sueltos.map((t) => t.temporada), ...f.enteras].sort((x, y) => x - y)]))}">Buscar todo</button>` : ""}<button class="boton fantasma pequeno" data-dejar="${esc(f.clave)}">No me interesa</button></span></div>
      ${f.sueltos.map((t) => `<div class="fila entre"><small class="ojo">Temporada ${t.temporada}: falta${t.episodios.length === 1 ? "" : "n"} ${numeros(t.episodios)}</small>${botonTracker(d.tracker, f.titulo, "serie", f.id, t.temporada)}</div>`).join("")}
      ${f.enteras.map((t) => `<div class="fila entre"><small>Temporada ${t}: no la tienes</small>${botonTracker(d.tracker, f.titulo, "serie", f.id, t)}</div>`).join("")}</div>`).join("")}</div></section>` : d.hecho ? sinNada("No te falta ningún episodio.") : ""}
    ${d.sin_identificar.length ? P.mas(`No encontradas en TMDB · ${d.sin_identificar.length}`, `<p class="suave">${d.sin_identificar.map(esc).join(", ")}</p>`) : ""}`;
  $$("[data-serie-entera]", caja).forEach((b) => (b.onclick = () => buscarSerieEntera(...JSON.parse(b.dataset.serieEntera))));
  if (!d.repetidos.length) return;
  const zona = $("#rep-series", caja), queda = (i) => +$(`input[name=e${i}]:checked`, zona).value, fuera = (m) => m.flatMap((i) => d.repetidos[i].copias.filter((_, k) => k !== queda(i)));
  const marcados = elegibles(zona, $("#quitar-e", zona), (m) => `Quitar ${fuera(m).length} · ${tamano(fuera(m).reduce((s, c) => s + c.tamano, 0))}`);
  $("#quitar-e", zona).onclick = async () => {
    const m = marcados(), van = fuera(m), elegidos = m.map((i) => ({ id: d.repetidos[i].id, conservar: d.repetidos[i].copias[queda(i)].ruta }));
    if (!(await probar("episodios", elegidos, `¿Quitar ${van.length === 1 ? "este episodio" : `${van.length} episodios`}?`, "", "Quitar", true))) return;
    try { await api("POST", "/api/coleccion/quitar-episodios", { elegidos }); } catch (e) { aviso(e.message, true); }
    otra();
  };
});

function activarMejorar(caja, lista, alTerminar) {
  $$("[data-mejorar]", caja).forEach((b) => (b.onclick = async () => {
    const x = lista.find((y) => y.ruta === b.dataset.mejorar);
    if (!(await confirmar("¿Descargar esta versión?", `${x.mejor.nombre}\n\nSon ${tamano(x.mejor.tamano)} que cuentan como descarga en tu tracker. La que tienes no se toca: después elegirás en «Versiones».`, "Descargar"))) return;
    b.disabled = true;
    try { await api("POST", "/api/peliculas/mejorar", { ruta: x.ruta }); aviso("Añadida a Download Station."); } catch (e) { aviso(e.message, true); }
    alTerminar();
  }));
}

async function archivosMejorar(caja) {
  await pedirPeliculas(caja, (d, resultado) => {
    const con = d.mejorar.filter((x) => x.mejor), sin = d.mejorar.filter((x) => !x.mejor);
    const fila = (x) => `<div class="torrent"><div><b>${esc(x.titulo)} (${esc(x.anio)})</b><small>La tuya: ${calidadDe(x.media)} · ${tamano(x.tamano)}</small>${x.mejor ? `<small class="bien">Hay: ${esc(x.mejor.nombre)} · ${tamano(x.mejor.tamano)} · ${x.mejor.semillas} semillas</small>` : ""}</div>${x.mejor ? `<button class="boton pequeno" data-mejorar="${esc(x.ruta)}">Descargar</button>` : ""}</div>`;
    caja.innerHTML = `${resumenLimpieza(resultado, "cotejando")}<p class="suave nota-lista">Películas a 720p o menos, o sin audio en tu idioma.</p>${!d.hecho ? botonAnalizar(d) : d.tracker ? `<div class="fila"><button class="boton" id="cotejar">${icono("fuentes")}Buscar mejores en el tracker</button></div>` : pideTracker()}
      ${con.length ? `<section><h3 class="grupo">El tracker tiene una mejor · ${con.length}</h3><div class="tarjeta">${con.map(fila).join("")}</div></section>` : ""}
      ${sin.length ? `<section><h3 class="grupo">El resto · ${sin.length}</h3><div class="tarjeta">${sin.slice(0, 300).map(fila).join("")}</div></section>` : d.hecho && !con.length ? sinNada("Todas tienen buena calidad.") : ""}`;
    $$("[data-ir-tracker]", caja).forEach((b) => (b.onclick = irATracker));
    if ($("#cotejar", caja)) $("#cotejar", caja).onclick = async () => { try { await api("POST", "/api/peliculas/cotejar", {}); } catch (e) { return aviso(e.message, true); } archivosMejorar(caja); };
    activarMejorar(caja, con, () => archivosMejorar(caja));
  });
}

async function archivosBloque(caja) {
  await seguirLimpieza(caja, async (e) => {
    let d;
    try { d = await api("GET", "/api/bloque"); } catch (x) { if (caja.isConnected) caja.innerHTML = sinNada(esc(x.message)); return; }
    if (!caja.isConnected) return;
    const total = d.grupos.reduce((n, g) => n + g.cambios.length, 0), nombre = (r) => r.split("/").pop();
    caja.innerHTML = `${resumenLimpieza(e.resultado, "nombrando", "renombrando")}
      <div class="fila"><button class="boton ${d.mirado ? "" : "primario"}" id="mirar-b">${d.mirado ? "Volver a mirar" : "Ver cómo quedaría"}</button><button class="boton fantasma" id="formato-b">Cambiar el formato</button>${d.deshacer ? `<button class="boton" id="deshacer-b">${icono("deshacer")}Deshacer los ${d.deshacer} últimos</button>` : ""}</div>
      ${!d.mirado ? '<p class="suave">Calcula el nombre de cada película y episodio con tu formato. Mirar no cambia nada.</p>' : total ? `<p class="suave nota-lista">${total} cambiarían. Los torrents siguen compartiendo.${d.saltados ? ` ${d.saltados} no se tocan porque no están identificados con seguridad.` : ""}</p>
      <section id="bloque-lista"><div class="tarjeta"><div class="torrent fino"><label class="marcar"><input type="checkbox" id="todo-b" checked><span>Elegir todo</span></label></div>${d.grupos.map((g, i) => { const choca = g.cambios.filter((c) => c.choca).length; return `<details class="titulo-casa"><summary><input type="checkbox" data-g="${i}" ${choca < g.cambios.length ? "checked" : "disabled"} aria-label="${esc(g.nombre)}"> <b>${esc(g.nombre)}</b><small>${g.cambios.length}${choca ? ` · ${choca} se salta${choca === 1 ? "" : "n"}, ya existe${choca === 1 ? "" : "n"}` : ""}</small></summary>${g.cambios.slice(0, 60).map((c) => `<div class="copia-casa"><div><small>${esc(nombre(c.antes))}</small><b class="${c.choca ? "ojo" : "bien"}">${c.choca ? "Ya existe: " : "→ "}${esc(c.ahora)}</b></div></div>`).join("")}${g.cambios.length > 60 ? `<p class="suave copia-casa">y ${g.cambios.length - 60} más</p>` : ""}</details>`; }).join("")}</div></section>${barra("")}` : sinNada("Todo tiene ya tu formato.")}`;
    $("#mirar-b", caja).onclick = async () => { try { await api("POST", "/api/bloque/mirar", {}); } catch (x) { return aviso(x.message, true); } archivosBloque(caja); };
    $("#formato-b", caja).onclick = () => irA("nombres");
    if ($("#deshacer-b", caja)) $("#deshacer-b", caja).onclick = async () => {
      if (!(await confirmar(`¿Deshacer los ${d.deshacer} últimos?`, "Vuelven a llamarse como antes. Los torrents no se cortan.", "Deshacer"))) return;
      try { await api("POST", "/api/bloque/deshacer", {}); } catch (x) { return aviso(x.message, true); } archivosBloque(caja);
    };
    const boton = $("#hacer", caja);
    if (!boton) return;
    const rutas = () => $$("[data-g]:checked", caja).flatMap((c) => d.grupos[+c.dataset.g].cambios.filter((x) => !x.choca).map((x) => x.ruta));
    const contar = () => { const n = rutas().length; boton.disabled = !n; boton.textContent = `Renombrar ${n}`; boton.closest("[data-barra]").hidden = !n; };
    $$("[data-g]", caja).forEach((c) => { c.onclick = (x) => x.stopPropagation(); c.onchange = contar; });
    $("#todo-b", caja).onchange = (x) => { $$("[data-g]:not(:disabled)", caja).forEach((c) => (c.checked = x.target.checked)); contar(); };
    contar();
    boton.onclick = async () => {
      const r = rutas();
      if (!(await confirmar(`¿Renombrar ${r.length} archivos?`, "Se cambian de uno en uno y puedes parar cuando quieras. Después se pueden deshacer todos juntos.", "Renombrar"))) return;
      try { await api("POST", "/api/bloque/aplicar", { rutas: r }); } catch (x) { return aviso(x.message, true); }
      archivosBloque(caja);
    };
  });
}

// Reetiquetar a mano: lo que elijas, identificado con las fuentes de su tipo y renombrado con tu formato.
const reetiquetar = { rutas: [], tipo: "auto", que: "ambas", destino: "" };
async function archivosReetiquetar(caja) {
  await seguirLimpieza(caja, async (e) => {
    let d;
    try { d = await api("GET", "/api/reetiquetar"); } catch (x) { if (caja.isConnected) caja.innerHTML = sinNada(esc(x.message)); return; }
    if (!caja.isConnected) return;
    if (!reetiquetar.rutas.length && d.opciones.rutas) Object.assign(reetiquetar, d.opciones);
    const o = reetiquetar, nombre = (r) => r.split("/").pop();
    const opcion = (id, valor, texto) => `<option value="${valor}" ${o[id] === valor ? "selected" : ""}>${texto}</option>`;
    const ESTADO = { revisar: "ojo", choca: "mal", error: "mal", igual: "tenue", sin_destino: "mal" };
    const fila = (x, i) => { const vale = ["listo", "revisar"].includes(x.estado);
      return `<div class="torrent con-portada fila-ree">${x.poster ? `<img class="portada-libro" loading="lazy" alt="" src="${esc(x.poster)}">` : ""}
        <label class="marcar"><input type="checkbox" data-i="${i}" ${vale ? (x.estado === "listo" ? "checked" : "") : "disabled"}><span><b>${esc(x.titulo || x.nombre)}${x.anio ? ` (${esc(x.anio)})` : ""}</b>
        <small>${esc(x.antes)}</small><small class="${ESTADO[x.estado] || "bien"}">${x.ahora ? `→ ${esc(x.ahora)}` : ""}${x.motivo ? ` · ${esc(x.motivo)}` : ""}</small></span></label>
        ${x.analisis && x.estado !== "igual" ? `<button class="boton fantasma pequeno" data-corregir="${i}">Corregir</button>` : ""}</div>`; };
    caja.innerHTML = `${resumenLimpieza(e.resultado, "reetiquetando", "renombrando")}
      <section><h3 class="grupo">Qué</h3><div class="tarjeta">${o.rutas.map((r, i) => `<div class="torrent fino"><div><b>${esc(nombre(r))}</b><small>${corta(r)}</small></div><button class="boton fantasma pequeno" data-quitar="${i}" aria-label="Quitar">✕</button></div>`).join("")}
        <div class="torrent fino"><button class="boton pequeno" id="anadir-r">${icono("carpeta")}Añadir carpeta o archivo</button></div></div></section>
      <section><h3 class="grupo">Cómo</h3><div class="tarjeta relleno pila"><div class="dos-col">
        <label class="campo">Es<select id="tipo-r">${opcion("tipo", "auto", "Lo detecta solo")}${opcion("tipo", "pelicula", "Película")}${opcion("tipo", "serie", "Serie")}${opcion("tipo", "anime", "Anime")}${opcion("tipo", "musica", "Música")}${opcion("tipo", "libro", "Libro")}${opcion("tipo", "audiolibro", "Audiolibro")}${opcion("tipo", "comic", "Cómic o manga")}</select></label>
        <label class="campo">Cambiar<select id="que-r">${opcion("que", "ambas", "Nombre y carpeta")}${opcion("que", "archivo", "Solo el nombre")}${opcion("que", "carpeta", "Solo la carpeta")}</select></label></div>
        <label class="campo">Dónde<select id="donde-r"><option value="">En su sitio</option>${o.destino ? `<option value="${esc(o.destino)}" selected>Llevar a ${corta(o.destino)}</option>` : ""}<option value="?">Otra carpeta…</option></select></label>
        <p class="suave">Con tu formato de Nombres. Mirar no cambia nada; los torrents siguen compartiendo.</p>
        <div class="fila"><button class="boton primario" id="mirar-r" ${o.rutas.length ? "" : "disabled"}>Ver cómo quedaría</button><button class="boton fantasma" id="formato-r">Cambiar el formato</button>${d.deshacer ? `<button class="boton" id="deshacer-r">${icono("deshacer")}Deshacer los ${d.deshacer} últimos</button>` : ""}</div></div></section>
      ${d.mirado ? d.items.length ? `<section><h3 class="grupo">Quedaría así · ${d.items.length}</h3><div class="tarjeta"><div class="torrent fino"><label class="marcar"><input type="checkbox" id="todo-r"><span>Elegir todo</span></label></div>${d.items.map(fila).join("")}</div></section>${barra("")}` : sinNada("No hay nada que reetiquetar en lo elegido.") : ""}`;
    const guardar = () => Object.assign(o, { tipo: $("#tipo-r", caja).value, que: $("#que-r", caja).value });
    $$("[data-quitar]", caja).forEach((b) => (b.onclick = () => { o.rutas.splice(+b.dataset.quitar, 1); guardar(); archivosReetiquetar(caja); }));
    $("#anadir-r", caja).onclick = () => elegirCarpeta(o.rutas.length ? o.rutas[o.rutas.length - 1].replace(/\/[^/]*$/, "") : "", (r) => { if (!o.rutas.includes(r)) o.rutas.push(r); guardar(); archivosReetiquetar(caja); }, { tamanos: [], usar: "Elegir esta carpeta" });
    $("#donde-r", caja).onchange = (x) => {
      if (x.target.value !== "?") { o.destino = x.target.value; return; }
      x.target.value = o.destino;
      elegirCarpeta(o.destino, (r) => { o.destino = r; guardar(); archivosReetiquetar(caja); });
    };
    $("#formato-r", caja).onclick = () => irA("nombres");
    $("#mirar-r", caja).onclick = async () => { guardar(); try { await api("POST", "/api/reetiquetar/mirar", o); } catch (x) { return aviso(x.message, true); } archivosReetiquetar(caja); };
    if ($("#deshacer-r", caja)) $("#deshacer-r", caja).onclick = async () => {
      if (!(await confirmar(`¿Deshacer los ${d.deshacer} últimos?`, "Vuelven a su nombre y su carpeta de antes. Los torrents no se cortan.", "Deshacer"))) return;
      try { await api("POST", "/api/reetiquetar/deshacer", {}); } catch (x) { return aviso(x.message, true); } archivosReetiquetar(caja);
    };
    const falso = { recalcular: (item, forzar) => api("POST", "/api/reetiquetar/corregir", { id: item.id, forzar }) };
    $$("[data-corregir]", caja).forEach((b) => (b.onclick = () => corregir(falso, d.items[+b.dataset.corregir], () => archivosReetiquetar(caja))));
    const boton = $("#hacer", caja);
    if (!boton) return;
    elegibles(caja, boton, (m) => `Reetiquetar ${m.length}`);
    if ($("#todo-r", caja)) $("#todo-r", caja).onchange = (x) => { $$("[data-i]:not(:disabled)", caja).forEach((c) => (c.checked = x.target.checked)); caja.dispatchEvent(new Event("change")); };
    boton.onclick = async () => {
      const ids = $$("[data-i]:checked:not(:disabled)", caja).map((c) => d.items[+c.dataset.i].id);
      if (!(await confirmar(`¿Reetiquetar ${ids.length}?`, "Se cambian de uno en uno y puedes parar cuando quieras. Los torrents siguen compartiendo y después se pueden deshacer todos juntos.", "Reetiquetar"))) return;
      try { await api("POST", "/api/reetiquetar/aplicar", { ids }); } catch (x) { return aviso(x.message, true); }
      archivosReetiquetar(caja);
    };
  });
}

// Lo que ha aprendido de tus correcciones, para poder quitarlo si se equivocó.
async function pintarAprendido(caja) {
  let l;
  try { l = (await api("GET", "/api/aprendido")).casos; } catch { return; }
  if (!caja.isConnected) return;
  caja.innerHTML = l.length ? P.mas(`Lo que he aprendido de ti · ${l.length}`, `<div class="tarjeta">${l.slice(0, 200).map((x) => `<div class="torrent fino"><div><b>${esc(x.titulo)}${x.anio ? ` (${esc(x.anio)})` : ""}</b><small>Cuando pone «${esc(x.leido)}»</small></div><button class="boton fantasma pequeno" data-olvidar="${esc(x.clave)}" aria-label="Olvidar">✕</button></div>`).join("")}</div>`) : "";
  $$("[data-olvidar]", caja).forEach((b) => (b.onclick = async () => { try { await api("POST", "/api/aprendido/olvidar", { clave: b.dataset.olvidar }); b.closest(".torrent").remove(); } catch (e) { aviso(e.message, true); } }));
}

async function archivosNombres(caja) {
  await pedirPeliculas(caja, (d, resultado) => {
    const claras = d.nombres.filter((n) => !n.no_se), dudas = d.nombres.filter((n) => n.no_se);
    const fila = (n) => { const i = d.nombres.indexOf(n); return `<div class="torrent repetida"><div><b>${esc(n.titulo)} (${esc(n.anio)})</b><small class="ojo">${esc(n.motivo)}</small>
        ${n.propuesta ? `<small>${n.confirmado ? "Es" : "Parece"}: <strong>${esc(n.propuesta.titulo)} (${esc(n.propuesta.anio)})</strong>${n.propuesta.minutos ? ` · ${n.propuesta.minutos} min` : ""}${n.confirmado ? ' <span class="chip verde">Lo confirma el tracker</span>' : ""}</small>` : ""}<small>${corta(n.ruta)}</small></div>
      <div class="fila"><button class="boton ${n.propuesta ? "primario" : ""} pequeno" data-corregir="${i}">Corregir</button><button class="boton pequeno" data-dejar="${esc(n.clave)}">Está bien</button>
        ${n.no_se ? "" : `<button class="boton pequeno" data-dejar="d${esc(n.clave.slice(1))}">No lo sé</button>`}${d.tracker ? `<button class="boton pequeno" data-rastrear="${i}">Buscar en el tracker</button>` : ""}</div></div>`; };
    caja.innerHTML = `${resumenLimpieza(resultado, "rastreando", "analizando")}<p class="suave nota-lista">No dura lo que debería, o se descargó con otro título. «No lo sé» la aparta para más tarde.</p>${botonAnalizar(d)}
      ${d.nombres.length ? (d.tracker ? `<div class="fila"><button class="boton" id="rastrear-todas">${icono("fuentes")}Preguntar al tracker por todas</button></div>` : pideTracker()) : ""}
      ${claras.length ? `<section><h3 class="grupo">${claras.length} por revisar</h3><div class="tarjeta">${claras.map(fila).join("")}</div></section>` : d.hecho && !dudas.length ? sinNada(`Las ${d.total} películas analizadas parecen bien identificadas.`) : ""}
      ${dudas.length ? P.mas(`No lo sé · ${dudas.length}`, `<div class="tarjeta">${dudas.map(fila).join("")}</div>`) : ""}<div id="aprendido"></div>`;
    pintarAprendido($("#aprendido", caja));
    const rastrear = async (rutas) => { try { await api("POST", "/api/peliculas/rastrear", { rutas }); } catch (e) { return aviso(e.message, true); } archivosNombres(caja); };
    $$("[data-corregir]", caja).forEach((b) => (b.onclick = () => corregirNombre(d.nombres[+b.dataset.corregir], caja)));
    $$("[data-rastrear]", caja).forEach((b) => (b.onclick = () => rastrear([d.nombres[+b.dataset.rastrear].ruta])));
    $$("[data-ir-tracker]", caja).forEach((b) => (b.onclick = irATracker));
    if ($("#rastrear-todas", caja)) $("#rastrear-todas", caja).onclick = () => rastrear(d.nombres.map((n) => n.ruta));
  });
}

function corregirNombre(n, caja) {
  const m = abrirModal(`<header><h2>¿Qué película es?</h2><button class="boton fantasma" data-cerrar aria-label="Cerrar">✕</button></header>
    <div class="cuerpo pila"><p class="suave">${corta(n.ruta)}${n.minutos ? `\nDura ${n.minutos} min.` : ""}${n.descarga ? `\nSe descargó como ${esc(n.descarga)}` : ""}</p>
      <form class="fila con-boton" id="buscar-n"><input type="search" id="q" value="${esc((n.propuesta || n).titulo)}" aria-label="Título"><button class="boton">Buscar</button></form><div id="hallados" class="pila"></div></div>
    <footer><button class="boton" data-cerrar>Cancelar</button><button class="boton primario" id="renombrar" disabled>Renombrar</button></footer>`, "medio");
  const lista = $("#hallados", m), boton = $("#renombrar", m);
  let elegido = null;
  const pintar = (r) => {
    lista.innerHTML = r.length ? r.map((x) => `<label class="opcion"><input type="radio" name="cual" value="${x.id}"><div><b>${esc(x.titulo)} (${esc(x.anio || "?")})</b>${x.minutos ? `<span>${x.minutos} min</span>` : ""}</div></label>`).join("") : '<p class="suave">No hay resultados.</p>';
    lista.onchange = () => { elegido = +$("input:checked", lista).value; boton.disabled = false; $$(".opcion", lista).forEach((o) => o.classList.toggle("elegida", $("input", o).checked)); };
    if (n.propuesta && r[0] && r[0].id === n.propuesta.id) { $("input", lista).checked = true; lista.onchange(); }
  };
  if (n.propuesta) pintar([n.propuesta]);
  $("#buscar-n", m).onsubmit = async (e) => {
    e.preventDefault(); boton.disabled = true;
    try { pintar((await api("GET", `/api/buscar?tipo=pelicula&q=${encodeURIComponent($("#q", m).value)}`)).resultados.slice(0, 8)); } catch (err) { aviso(err.message, true); }
  };
  boton.onclick = async () => {
    boton.disabled = true;
    try { const r = await api("POST", "/api/peliculas/renombrar", { ruta: n.ruta, id: elegido }); cerrarModal(); aviso(`Ahora es «${r.ruta.split("/").pop()}».`); archivosNombres(caja); }
    catch (err) { aviso(err.message, true); boton.disabled = false; }
  };
}

const FORMAS = [["auto", "Automático (recomendado)"], ["enlace_duro", "Enlace duro"], ["acceso_directo", "Acceso directo (symlink)"], ["copiar", "Copia"]];
const AYUDA_FORMAS = {
  auto: "Enlace duro y, si están en discos distintos, acceso directo. No ocupa más.",
  enlace_duro: "El mismo archivo con dos nombres. No ocupa más y puedes borrar la descarga cuando quieras.",
  acceso_directo: "No ocupa más y sirve entre discos. Si luego mueves la película, el torrent deja de compartir.",
  copiar: "Ocupa el doble y tarda más, pero el torrent y la biblioteca quedan independientes.",
};
const formaHabitual = () => (((estado.resumen || {}).tareas || [])[0] || {}).modo === "mover_y_enlazar" ? "acceso_directo" : "auto";   // como trabaja tu tarea
const campoForma = (duro = true) => `<label class="campo">Cómo vincularlo<select data-forma>${FORMAS.map(([id, n]) => `<option value="${id}" ${id === "enlace_duro" && !duro ? "disabled" : ""} ${id === formaHabitual() ? "selected" : ""}>${n}${id === "enlace_duro" && !duro ? ": están en discos distintos" : ""}</option>`).join("")}</select><span class="ayuda" data-ayuda-forma>${AYUDA_FORMAS[formaHabitual()]}</span></label>`;
const activarForma = (m) => { const s = $("[data-forma]", m); if (s) s.onchange = () => { $("[data-ayuda-forma]", m).textContent = AYUDA_FORMAS[s.value]; }; };

function rescatar(t) {
  const corto = (r) => esc(r.split("/").slice(-2).join("/"));
  const m = abrirModal(`<header><h2>Rescatar torrent</h2><button class="boton fantasma" data-cerrar aria-label="Cerrar">✕</button></header>
    <form class="cuerpo pila" id="form-rescate"><p><b>${esc(t.titulo)}</b></p>
      ${t.faltan.map((f, i) => `<label class="campo"><span>${esc(f.nombre)} <span class="ayuda">${tamano(f.tamano)}</span></span>
        ${f.candidatos.length ? `<select data-i="${i}">${f.seguro ? "" : '<option value="">Elige el archivo…</option>'}${f.candidatos.map((c) => `<option value="${esc(c)}">${corto(c)}</option>`).join("")}</select>
          <span class="ayuda">${f.seguro ? "Coincide el tamaño exacto en bytes." : "Mismo tamaño, pero compruébalo: si no fuera el mismo, Download Station lo sobrescribiría al repararlo."}</span>` : `<select data-i="${i}"><option value="">No se ha encontrado</option></select>`}</label>
        <div class="fila"><button type="button" class="boton pequeno" data-otro="${i}">${icono("carpeta")}Elegir otro archivo</button></div>`).join("")}
      ${campoForma()}
      <p class="suave">Se vincula el archivo en Descargas y se reanuda. Tu biblioteca no cambia y Download Station lo verifica antes de compartir.</p></form>
    <footer><button class="boton" data-cerrar>Cancelar</button><button class="boton primario" form="form-rescate">Rescatar</button></footer>`, "medio");
  activarForma(m);
  $$("[data-otro]", m).forEach((b) => (b.onclick = () => {
    const f = t.faltan[+b.dataset.otro];
    elegirCarpeta((estado.resumen.tareas[0] || {}).destino_peliculas || "", (ruta) => {
      const s = $(`select[data-i="${b.dataset.otro}"]`, m);
      s.innerHTML = `<option value="${esc(ruta)}">${corto(ruta)}</option>` + s.innerHTML;
      s.value = ruta;
      if (!$("[data-ojo]", b.parentElement)) b.insertAdjacentHTML("afterend", '<span class="ayuda" data-ojo>Asegúrate de que es el mismo: aquí solo se compara el tamaño.</span>');
    }, { tamanos: [f.tamano], soloArchivo: true });
  }));
  $("#form-rescate", m).onsubmit = async (e) => {
    e.preventDefault();
    const elegidos = {};
    $$("[data-i]", m).forEach((s) => { if (s.value) elegidos[t.faltan[+s.dataset.i].ruta] = s.value; });
    try {
      const r = await api("POST", "/api/torrents/rescatar", { id: t.id, elegidos, forma: $("[data-forma]", m).value });
      cerrarModal();
      if (r.en_curso) aviso("Copiando. Se reanudará al terminar.");
      else if (r.pendientes.length) aviso(`Faltan por encontrar: ${r.pendientes.join(", ")}. No se ha reanudado.`, true);
      else aviso(r.reanudado ? (t.estado === "seeding" ? "Rescatado. Comprueba en tu tracker que vuelve a compartir." : "Rescatado. Download Station lo está verificando.") : `Enlazado, pero no se pudo reanudar: ${r.aviso}`, !r.reanudado);
      if (estado.vista === "archivos") vistaArchivos("faltan"); else vistaTorrents();
    } catch (err) { aviso(err.message, true); }
  };
}

function volverACompartir(carpetas) {
  const m = abrirModal(`<header><div><h2>Volver a compartir</h2><p class="suave">Para algo que bajaste hace tiempo y ya no está en Download Station.</p></div>
    <button class="boton fantasma" data-cerrar aria-label="Cerrar">✕</button></header>
    <div class="cuerpo pila"><label class="campo">Archivo .torrent del tracker<input type="file" id="torrent" accept=".torrent,application/x-bittorrent"></label>
      ${carpetas.length > 1 ? `<label class="campo">Carpeta de Descargas<select id="carpeta">${carpetas.map((c) => `<option>${esc(c)}</option>`).join("")}</select></label>` : ""}
      <div id="hallado" class="pila" aria-live="polite"></div></div>
    <footer><button class="boton" data-cerrar>Cancelar</button><button class="boton primario" id="compartir" disabled>Compartir</button></footer>`, "medio");
  const caja = $("#hallado", m), boton = $("#compartir", m), carpeta = () => ($("#carpeta", m) ? $("#carpeta", m).value : carpetas[0] || "");
  let torrent = "", buscarEn = "";
  const buscar = async () => {
    const archivo = $("#torrent", m).files[0];
    boton.disabled = true;
    if (!archivo) return;
    if (archivo.size > 3500000) { caja.innerHTML = '<div class="prueba mal"><span>Ese archivo es demasiado grande para ser un .torrent.</span></div>'; return; }
    caja.innerHTML = '<p class="suave">Buscando en tu biblioteca y comparando el contenido…</p>';
    try {
      torrent = await new Promise((bien, mal) => { const l = new FileReader(); l.onload = () => bien(l.result.split(",")[1] || ""); l.onerror = () => mal(new Error("No se pudo leer el archivo.")); l.readAsDataURL(archivo); });
      const r = await api("POST", "/api/torrents/resembrar", { torrent, carpeta: carpeta(), buscar_en: buscarEn });
      const bien = r.archivos.filter((a) => a.encontrado), corto = (x) => x.split("/").slice(-2).join("/");
      caja.innerHTML = `<p><b>${esc(r.nombre)}</b> <span class="ayuda">${tamano(r.tamano)}</span></p>
        <div class="prueba ${r.posible ? "" : "mal"}"><b>${r.posible ? `✓ ${bien.length === 1 ? "Es el mismo archivo" : `${bien.length} archivos iguales`}` : "✕ No se puede compartir"}</b>
          <span>${r.posible ? bien.slice(0, 3).map((a) => esc(corto(a.encontrado))).join("<br>") + (bien.length > 3 ? `<br>y ${bien.length - 3} más` : "") : esc(r.motivo)}</span></div>
        ${r.posible && r.falta ? `<p class="suave">Faltan extras pequeños (${tamano(r.falta)}) que bajará Download Station.</p>` : ""}
        ${botonElegir(r.archivos)}
        ${r.posible ? campoForma(r.duro) : ""}
        ${r.posible ? '<p class="suave">Aparecerá en Descargas con su nombre original. Si Download Station intentara descargarlo de nuevo, se pausa solo.</p>' : ""}`;
      boton.disabled = !r.posible;
      activarForma(m);
    } catch (e) { caja.innerHTML = `<div class="prueba mal"><span>${esc(e.message)}</span></div>${buscarEn ? botonElegir() : ""}`; }
    $$("[data-elegir-archivo]", caja).forEach((b) => (b.onclick = () => elegirCarpeta(buscarEn ? buscarEn.replace(/\/[^/]*$/, "") : (estado.resumen.tareas[0] || {}).destino_peliculas || "", (ruta) => { buscarEn = ruta; buscar(); }, { tamanos })));
    $$("[data-automatico]", caja).forEach((b) => (b.onclick = () => { buscarEn = ""; buscar(); }));
  };
  let tamanos = [];
  const botonElegir = (archivos) => {
    if (archivos) tamanos = archivos.map((a) => a.tamano);
    return `<div class="fila"><button type="button" class="boton pequeno" data-elegir-archivo>${icono("carpeta")}Elegir yo el archivo</button>${buscarEn ? '<button type="button" class="boton fantasma pequeno" data-automatico>Búsqueda automática</button>' : ""}</div>`;
  };
  $("#torrent", m).onchange = () => { buscarEn = ""; buscar(); };
  if ($("#carpeta", m)) $("#carpeta", m).onchange = buscar;
  boton.onclick = async () => {
    boton.disabled = true;
    try {
      const r = await api("POST", "/api/torrents/resembrar", { torrent, carpeta: carpeta(), buscar_en: buscarEn, forma: $("[data-forma]", m).value, aplicar: true });
      if (r.en_curso) { cerrarModal(); aviso("Copiando. Se añadirá a Download Station al terminar."); vistaTorrents(); return; }
      if (!r.anadido) { caja.innerHTML = `<div class="prueba mal"><span>${esc(r.aviso)}</span></div>`; return; }
      cerrarModal(); aviso("Añadido. Download Station lo está verificando."); vistaTorrents();
    } catch (e) { aviso(e.message, true); boton.disabled = false; }
  };
}

async function archivosLibros(caja) {
  let d;
  try { d = await api("GET", "/api/libros"); } catch (e) { caja.innerHTML = sinNada(esc(e.message)); return; }
  if (!caja.isConnected) return;
  caja.innerHTML = `${d.faltan.length ? `<section><h3 class="grupo">Te falta de estas series · ${d.faltan.length}</h3><div class="tarjeta">${d.faltan.map((s) => `<div class="torrent fino"><div><b>${esc(s.serie)}</b><small>${esc(s.autor)} · tienes ${s.tengo.join(", ")}</small><small class="ojo">Falta${s.faltan.length === 1 ? "" : "n"}: ${s.faltan.join(", ")}</small></div></div>`).join("")}</div></section>` : ""}
    <section><h3 class="grupo">Lo último · ${d.total} libros</h3>${d.correo ? "" : '<div class="aviso">' + icono("info") + '<p style="flex:1">Para mandarlos al lector, pon su correo.</p><button class="boton pequeno" id="conectar-lector">Configurar</button></div>'}<div class="tarjeta">${d.libros.slice(0, 60).map((x, i) => `<div class="torrent fino con-portada">${portadaLibro(x.ruta)}<div><b>${esc(x.titulo)}</b><small>${esc(x.autor)}${x.serie ? ` · ${esc(x.serie)} ${esc(x.numero || "")}` : ""} · ${tamano(x.tamano)}</small></div>${d.correo ? `<button class="boton pequeno" data-enviar="${i}">Al lector</button>` : ""}</div>`).join("") || sinNada("Aún no hay libros.")}</div></section>`;
  if ($("#conectar-lector", caja)) $("#conectar-lector", caja).onclick = async () => { try { abrirPanel("lector", await api("GET", "/api/ajustes")); } catch (e) { aviso(e.message, true); } };
  $$("[data-enviar]", caja).forEach((b) => (b.onclick = async () => {
    b.disabled = true; b.textContent = "Enviando…";
    try { aviso((await api("POST", "/api/libros/enviar", { ruta: d.libros[+b.dataset.enviar].ruta })).texto); b.textContent = "Enviado"; } catch (e) { b.disabled = false; b.textContent = "Al lector"; aviso(e.message, true); }
  }));
}

// Qué torrents te suben el ratio y cuáles ya no.
async function pintarAyudaRatio(caja) {
  let d;
  try { d = await api("GET", "/api/torrents/ratio"); } catch { return; }
  if (!caja.isConnected || !d.mantener.length && !d.sobran.length) return;
  const filas = (l) => `<div class="tarjeta">${l.map((t) => `<div class="torrent fino"><div><b title="${esc(t.titulo)}">${esc(t.titulo)}</b><small>${tamano(t.tamano)} · ${t.piden ? `${t.piden} lo están bajando · ` : ""}${t.semillas == null ? "" : t.semillas <= 1 ? "eres la única semilla · " : `${t.semillas} semillas · `}ratio ${t.ratio.toLocaleString("es-ES")}${t.libera == null ? "" : t.libera ? ` · <b>ganarías ${tamano(t.libera)}</b>` : " · no ocupa sitio"}</small></div></div>`).join("")}</div>`;
  $("#lista-t", caja).insertAdjacentHTML("afterend", P.mas(`Ayuda al ratio · ${d.mantener.length} te conviene mantener`, `
    ${d.mantener.length ? `<h3 class="grupo">Mantén estos: los piden y sois pocos</h3>${filas(d.mantener)}` : ""}
    ${d.sobran.length ? `<h3 class="grupo">Estos ya no te suben nada</h3><p class="suave">Han cumplido con el tracker, nadie los está bajando y sobran semillas. ${d.libera ? `Quitándolos todos ganarías <b>${tamano(d.libera)}</b>: el resto son accesos a tu biblioteca y no ocupan.` : "Quitarlos no te daría sitio: son accesos a tu biblioteca y no ocupan. Puedes dejarlos compartiendo."}${d.total_sobran > d.sobran.length ? ` Aquí salen ${d.sobran.length} de ${d.total_sobran}.` : ""}</p>${filas(d.sobran)}<div><button class="boton pequeno" id="ir-soltar">Ir a «Dejar de compartir»</button></div>` : ""}`));
  if ($("#ir-soltar", caja)) $("#ir-soltar", caja).onclick = () => abrirSeccion("soltar");
}

async function pintarEstadisticas(caja) {
  let d;
  try { d = await api("GET", "/api/estadisticas"); } catch { return; }
  if (!caja.isConnected || !d.trackers.length) return;
  const max = Math.max(1, ...d.semanas.map((s) => s.subido));
  caja.insertAdjacentHTML("beforeend", P.mas("Ratio por tracker y lo subido cada semana", `<div class="tarjeta">${d.trackers.map((t) => `<div class="torrent fino"><div><b>${esc(t.nombre)}</b><small>${t.torrents} torrents · subido ${tamano(t.subido)} · bajado ${tamano(t.bajado)}</small></div><span class="chip ${t.ratio == null || t.ratio >= 1 ? "verde" : "ambar"}">ratio ${t.ratio == null ? "∞" : t.ratio.toLocaleString("es-ES")}</span></div>`).join("")}</div>
    ${d.semanas.length ? `<div class="semanas">${d.semanas.map((s) => `<div title="${tamano(s.subido)}"><i style="height:${Math.max(3, Math.round((80 * s.subido) / max))}px"></i><small>${s.semana.slice(5)}</small></div>`).join("")}</div><p class="suave">Semanas (número) y lo subido en cada una.</p>` : `<p class="suave">Lo subido cada semana aparecerá en unos días: se apunta una vez al día desde ${d.desde || "hoy"}.</p>`}`));
}

async function archivosCruzado(caja) {
  await seguirLimpieza(caja, async (e) => {
    let d;
    try { d = await api("GET", "/api/cruzado"); } catch (x) { if (caja.isConnected) caja.innerHTML = sinNada(esc(x.message)); return; }
    if (!caja.isConnected) return;
    if (!d.posible) { caja.innerHTML = sinNada(`Hacen falta dos trackers o más en Ajustes → Trackers. Ahora tienes ${d.trackers}.`); return; }
    const l = d.encontrados;
    caja.innerHTML = `${resumenLimpieza(e.resultado, "cruzando")}
      <p class="suave">Si algo que compartes está también en otro de tus trackers, idéntico byte a byte, se añade usando los mismos archivos: compartes en los dos sin ocupar más. Antes se comprueban sus huellas.</p>
      <div class="tarjeta relleno pila">${P.casilla({ cruzado: d.activo }, "cruzado", "Buscar cada noche")}${P.casilla({ cruzado_auto: d.auto }, "cruzado_auto", "Y añadir solo lo que encuentre")}</div>
      <div class="fila"><button class="boton ${l.length ? "" : "primario"}" id="buscar-c">${icono("fuentes")}Buscar ahora</button></div>
      ${l.length ? `<div class="tarjeta"><div class="torrent"><label class="marcar"><input type="checkbox" data-todos="c" checked>Elegir todos · ${l.length}</label></div>${l.map((x, i) => `<div class="torrent"><label class="marcar"><input type="checkbox" data-i="${i}" data-grupo="c" checked><span><b>${esc(x.nombre)}</b><small>${esc(x.tracker)} · ${tamano(x.tamano)} · ${x.semillas} semilla${x.semillas === 1 ? "" : "s"} · ya lo compartes como «${esc(x.torrent)}»</small></span></label></div>`).join("")}</div>${barra('<button class="boton fantasma" id="descartar-c">No me interesan</button>', "anadir-c")}` : sinNada("Nada nuevo por ahora.")}`;
    $$("input[name^=cruzado]", caja).forEach((c) => (c.onchange = async () => {
      try { await api("PUT", "/api/ajustes", { [c.name]: c.checked }); } catch (x) { aviso(x.message, true); }
    }));
    $("#buscar-c", caja).onclick = async () => { try { await api("POST", "/api/cruzado/buscar", {}); } catch (x) { return aviso(x.message, true); } archivosCruzado(caja); };
    if (!l.length) return;
    const marcados = elegibles(caja, $("#anadir-c", caja), (m) => `Compartir también ${m.length}`);
    $("#anadir-c", caja).onclick = async () => { try { await api("POST", "/api/cruzado/anadir", { ids: marcados().map((i) => l[i].id) }); } catch (x) { return aviso(x.message, true); } archivosCruzado(caja); };
    $("#descartar-c", caja).onclick = async () => { try { await api("POST", "/api/cruzado/descartar", { ids: marcados().map((i) => l[i].id) }); } catch (x) { return aviso(x.message, true); } archivosCruzado(caja); };
  });
}

// Reglas de limpieza a tu gusto: cada una, sus condiciones y qué hacer.
async function archivosReglas(caja) {
  await seguirLimpieza(caja, async (e) => {
    let d;
    try { d = await api("GET", "/api/reglas"); } catch (x) { if (caja.isConnected) caja.innerHTML = sinNada(esc(x.message)); return; }
    if (!caja.isConnected) return;
    const tarjeta = (r) => { const c = d.candidatos[r.id]; return `<div class="tarjeta relleno pila" data-regla="${esc(r.id)}">
      <div class="fila entre"><b>${esc(r.nombre)}</b><span class="chip ${r.accion === "papelera" ? "ambar" : "gris"}">${r.accion === "papelera" ? "Cada noche, sola" : "Te lo propone"}</span></div>
      <small class="suave">Si ${esc(r.texto)}.</small>
      <div class="fila"><button class="boton" data-mirar>Ver qué quitaría</button><button class="boton fantasma" data-editar>Cambiar</button><button class="boton fantasma" data-borrar aria-label="Borrar">✕</button></div>
      ${c ? (c.length ? `<div class="tarjeta">${c.slice(0, 100).map((x, i) => `<div class="torrent"><label class="marcar"><input type="checkbox" data-i="${i}" data-grupo="${esc(r.id)}" checked><span><b>${esc(x.titulo)}${x.anio ? ` (${x.anio})` : ""}</b><small>${x.calidad ? `${esc(x.calidad)} · ` : ""}${tamano(x.tamano)}</small></span></label></div>`).join("")}</div>
        <button class="boton primario" data-aplicar>A la papelera: ${c.length} · ${tamano(c.reduce((n, x) => n + x.tamano, 0))}</button>` : '<p class="suave">Ahora no coge ninguna.</p>') : ""}</div>`; };
    caja.innerHTML = `${resumenLimpieza(e.resultado, "quitando")}<p class="suave">Van a la papelera, y si un torrent usa el archivo, sigue compartiendo en Descargas. Nada se borra sin que lo veas, salvo las reglas que pongas «cada noche».</p>
      <div class="pila">${d.reglas.map(tarjeta).join("") || sinNada("Aún no tienes reglas.")}</div><div class="fila"><button class="boton primario" id="nueva-r">Nueva regla</button></div><div id="editor-r"></div>`;
    const editar = (r = { nombre: "", sin_ver_dias: "", anadida_dias: "", mas_de_gb: "", calidad_max: "", hay_mejor: false, accion: "proponer", activa: true }) => {
      $("#editor-r", caja).innerHTML = `<form class="tarjeta relleno pila" id="form-r"><label class="campo">Nombre<input type="text" name="nombre" value="${esc(r.nombre)}" placeholder="Ej.: Grandes sin ver" required></label>
        <p class="suave">Coge las películas que cumplen todo lo que rellenes:</p>
        ${d.plex ? `<label class="campo">Nadie la ha visto en Plex desde hace … días<input name="sin_ver_dias" type="number" min="1" value="${r.sin_ver_dias || ""}"></label>` : '<p class="suave">Con Plex conectado puedes usar «sin ver».</p>'}
        <label class="campo">Llegó hace más de … días<input name="anadida_dias" type="number" min="1" value="${r.anadida_dias || ""}"></label>
        <label class="campo">Ocupa más de … GB<input name="mas_de_gb" type="number" min="1" step="any" value="${r.mas_de_gb || ""}"></label>
        <label class="campo">Calidad<select name="calidad_max">${[["", "Cualquiera"], ["720p", "720p o peor"], ["1080p", "1080p o peor"]].map(([x, n]) => `<option value="${x}" ${x === r.calidad_max ? "selected" : ""}>${n}</option>`).join("")}</select></label>
        ${P.casilla(r, "hay_mejor", "Solo si tienes otra versión mejor")}
        <label class="campo">Qué hacer<select name="accion"><option value="proponer">Proponérmelo</option><option value="papelera" ${r.accion === "papelera" ? "selected" : ""}>Cada noche, a la papelera sin preguntar</option></select></label>
        <div class="fila"><button class="boton primario">Guardar</button><button type="button" class="boton" id="cancelar-r">Cancelar</button></div></form>`;
      $("#cancelar-r", caja).onclick = () => ($("#editor-r", caja).innerHTML = "");
      $("#form-r", caja).onsubmit = async (ev) => {
        ev.preventDefault();
        const f = Object.fromEntries(new FormData(ev.target));
        try { await api("POST", "/api/reglas", { ...r, ...f, hay_mejor: !!f.hay_mejor }); } catch (x) { return aviso(x.message, true); }
        archivosReglas(caja);
      };
      $("#form-r", caja).scrollIntoView({ block: "center" });
    };
    $("#nueva-r", caja).onclick = () => editar();
    $$("[data-regla]", caja).forEach((t) => {
      const r = d.reglas.find((x) => x.id === t.dataset.regla), c = d.candidatos[r.id];
      $("[data-editar]", t).onclick = () => editar(r);
      $("[data-borrar]", t).onclick = async () => { if (await confirmar(`¿Borrar «${r.nombre}»?`, "Solo la regla: no se quita nada.", "Borrar")) { await api("DELETE", `/api/reglas/${r.id}`).catch((x) => aviso(x.message, true)); archivosReglas(caja); } };
      $("[data-mirar]", t).onclick = async (ev) => { ev.target.disabled = true; ev.target.textContent = "Mirando…"; try { await api("POST", `/api/reglas/${r.id}/mirar`, {}); } catch (x) { aviso(x.message, true); } archivosReglas(caja); };
      if ($("[data-aplicar]", t)) $("[data-aplicar]", t).onclick = async () => {
        const rutas = $$("[data-i]:checked", t).map((x) => c[+x.dataset.i].ruta);
        if (!rutas.length || !(await confirmar(`¿${rutas.length} a la papelera?`, "Se pueden recuperar durante los días de la papelera. Si un torrent usa alguna, sigue compartiendo.", "A la papelera"))) return;
        try { await api("POST", `/api/reglas/${r.id}/aplicar`, { rutas }); } catch (x) { return aviso(x.message, true); }
        archivosReglas(caja);
      };
    });
  });
}

async function archivosEnlaces(caja) {
  await seguirLimpieza(caja, async (e) => {
    caja.innerHTML = cargando;
    let d;
    try { d = await api("GET", "/api/enlaces"); } catch (err) { if (caja.isConnected) caja.innerHTML = sinNada(esc(err.message)); return; }
    if (!caja.isConnected) return;
    const l = d.problemas, malos = l.map((p, i) => [p, i]).filter(([p]) => p.estado !== "acceso_directo"), bien = l.map((p, i) => [p, i]).filter(([p]) => p.estado === "acceso_directo");
    const sePuede = (p) => p.torrent || p.accion, perdidos = malos.filter(([p]) => !p.torrent).length;
    const sinArreglo = malos.map(([p]) => p).filter((p) => p.estado === "falta" && !p.destino && !p.torrent);
    const fila = ([p, i]) => `<div class="torrent"><label class="marcar"><input type="checkbox" data-i="${i}" data-grupo="e" ${sePuede(p) && p.estado === "roto" ? "checked" : ""} ${sePuede(p) ? "" : "disabled"}><span><b>${esc(p.origen.split("/").pop())}</b>
      <small>${p.destino ? `Su archivo: ${corta(p.destino)}` : esc(p.motivo)}</small>${p.torrent ? `<small><span class="chip verde">Torrent encontrado</span> ${p.torrent.tracker ? `${esc(p.torrent.tracker)} · ` : ""}${p.torrent.semillas} semilla${p.torrent.semillas === 1 ? "" : "s"}</small>` : ""}</span></label></div>`;
    caja.innerHTML = `${resumenLimpieza(e.resultado, "cotejando", "reparando")}
      ${malos.length ? `<p class="suave nota-lista">Rotos o que ya no están en Descargas. «Reparar» los une otra vez con su archivo y, si se ha encontrado su torrent, lo vuelve a compartir.</p>
        ${d.tracker && perdidos ? `<div class="fila"><button class="boton" id="detectar">${icono("fuentes")}Buscar su torrent en tus trackers</button></div>` : ""}
        <div class="tarjeta"><div class="torrent"><label class="marcar"><input type="checkbox" data-todos="e">Elegir todos · ${malos.length}</label></div>${malos.map(fila).join("")}</div>
        ${sinArreglo.length ? `<div class="fila"><button class="boton fantasma" id="olvidar-e">Los ${sinArreglo.length} que ya no están: los borré yo</button></div>` : ""}` : sinNada("Todo en orden: ningún enlace roto.")}
      ${bien.length ? P.mas(`${bien.length} accesos directos que funcionan`, `<p class="suave">Si quieres, cámbialos a enlace duro o a copia.</p><div class="tarjeta">${bien.map(fila).join("")}</div>`) : ""}
      ${l.length ? barra(`<select data-forma aria-label="Cómo vincularlo">${FORMAS.map(([id, n]) => `<option value="${id}" ${id === formaHabitual() ? "selected" : ""}>${n}</option>`).join("")}</select>`, "reparar") : ""}`;
    if ($("#detectar", caja)) $("#detectar", caja).onclick = async () => { try { await api("POST", "/api/enlaces/detectar", {}); } catch (err) { return aviso(err.message, true); } archivosEnlaces(caja); };
    if ($("#olvidar-e", caja)) $("#olvidar-e", caja).onclick = async () => {
      if (!(await confirmar(`¿Olvidar ${sinArreglo.length}?`, "No están ni en Descargas ni en la biblioteca. Dejarán de salir aquí; no se borra nada.", "Olvidar"))) return;
      try { await api("POST", "/api/enlaces/olvidar", { origenes: sinArreglo.map((p) => p.origen) }); } catch (err) { return aviso(err.message, true); }
      archivosEnlaces(caja);
    };
    if (!l.length) return;
    const marcados = elegibles(caja, $("#reparar", caja), (m) => `Reparar ${m.length}`);
    $("#reparar", caja).onclick = async () => {
      const m = marcados().map((i) => l[i]), forma = $("[data-forma]", caja).value;
      if (forma === "copiar" && !(await confirmar("¿Poner copias?", `${m.length} archivo${m.length === 1 ? " ocupará" : "s ocuparán"} el doble.`, "Copiar"))) return;
      try { await api("POST", "/api/enlaces/reparar", { origenes: m.map((p) => p.origen), forma }); } catch (err) { return aviso(err.message, true); }
      archivosEnlaces(caja);
    };
  });
}

// Torrents de tus trackers que nadie comparte, o solo uno, y cuyos archivos tienes.
async function archivosSemillas(caja) {
  await seguirLimpieza(caja, async (e) => {
    let d;
    try { d = await api("GET", "/api/semillas"); } catch (err) { if (caja.isConnected) caja.innerHTML = sinNada(esc(err.message)); return; }
    if (!caja.isConnected) return;
    const l = d.torrents;
    caja.innerHTML = `${pestanasVinculo("semillas")}${resumenLimpieza(e.resultado, "cotejando", "compartiendo")}<p class="suave nota-lista">Torrents de tu tracker sin semillas, o con una sola, que tú tienes. Puedes revivirlos sin descargar nada.</p>
      ${!d.tracker ? pideTracker() : `<div class="fila"><button class="boton ${l.length ? "" : "primario"}" id="buscar-s">${icono("fuentes")}${d.mirado ? "Volver a buscar" : "Buscar"}</button></div>`}
      ${l.length ? `<div class="tarjeta"><div class="torrent"><label class="marcar"><input type="checkbox" data-todos="s">Elegir todos · ${l.length}</label></div>${l.map((t, i) => `<div class="torrent"><label class="marcar"><input type="checkbox" data-i="${i}" data-grupo="s"><span><b>${esc(t.nombre)}</b><small>${tamano(t.tamano)} · ${t.semillas ? "1 semilla" : "sin semillas"}${t.tracker ? ` · ${esc(t.tracker)}` : ""}</small></span></label></div>`).join("")}</div>${barra("", "compartir-s")}` : d.tracker && d.mirado ? sinNada("No tienes ninguno de los que faltan.") : ""}`;
    activarVinculo(caja);
    $$("[data-ir-tracker]", caja).forEach((b) => (b.onclick = irATracker));
    if ($("#buscar-s", caja)) $("#buscar-s", caja).onclick = async () => { try { await api("POST", "/api/semillas", {}); } catch (err) { return aviso(err.message, true); } archivosSemillas(caja); };
    if (!l.length) return;
    const marcados = elegibles(caja, $("#compartir-s", caja), (m) => `Compartir ${m.length}`);
    $("#compartir-s", caja).onclick = async () => {
      const m = marcados();
      if (!(await confirmar(`¿Compartir ${m.length === 1 ? "este torrent" : `${m.length} torrents`}?`, "Antes se comprueba que tu archivo es idéntico. Desde entonces cuentan para el tiempo mínimo de tu tracker.", "Compartir"))) return;
      try { await api("POST", "/api/semillas/compartir", { ids: m.map((i) => l[i].id), forma: formaHabitual() }); } catch (err) { return aviso(err.message, true); }
      archivosSemillas(caja);
    };
  });
}

/* ---------- nombres ---------- */
async function vistaNombres() {
  const v = $("#vista");
  let a, info;
  try { [a, info] = await Promise.all([api("GET", "/api/ajustes"), api("GET", "/api/formatos")]); } catch { return; }
  if (estado.vista !== "nombres") return;
  const tipos = [["pelicula", "Películas"], ["serie", "Series"], ["anime", "Anime"], ["musica", "Música"], ["libro", "Libros"], ["audiolibro", "Audiolibros"], ["comic", "Cómics"]].filter(([id]) => ["pelicula", "serie"].includes(id) || extras().includes({ libro: "libros", audiolibro: "audiolibros", comic: "comics" }[id] || id));
  v.innerHTML = `<button class="volver" data-volver>${icono("flecha")}Ajustes</button><div class="cabecera"><div><h1>Nombres</h1><p class="suave">Elige cómo se llaman las carpetas y los archivos. Lo ya ordenado no cambia.</p></div></div>
    <form id="form-nombres" class="pila">
      ${tipos.map(([id, nombre]) => `<div class="tarjeta relleno pila" data-tipo="${id}"><h2>${nombre}</h2>
        <label class="campo">Plantilla<select data-plantilla>${info.plantillas[id].map((p) => `<option value="${esc(p.formato)}">${esc(p.nombre)}</option>`).join("")}<option value="">Personalizado</option></select></label>
        <label class="campo">Formato<input type="text" class="formato" name="formato_${id}" value="${esc(a["formato_" + id])}" spellcheck="false" autocomplete="off"></label>
        <div class="ejemplos" aria-live="polite"></div>
        <details><summary>Variables que puedes usar</summary><div class="variables">${info.variables.filter((x) => x.tipos.includes(id)).map((x) =>
          `<button type="button" data-variable="${x.nombre}"><code>{${x.nombre}}</code><span>${esc(x.ayuda)}</span></button>`).join("")}</div></details></div>`).join("")}
      <div class="tarjeta relleno pila"><h2>Cómo se escribe un formato</h2>
        <ul class="suave guia"><li><code>/</code> separa carpetas. La extensión se añade sola.</li>
          <li><code>{' - '+vf}</code> escribe « - 1080p», y no escribe nada si no se conoce la resolución.</li>
          <li><code>{d ?: s00e00}</code> usa la fecha y, si no la hay, S01E01.</li>
          <li><code>{s.pad(2)}</code> completa con ceros. También: ${info.funciones.filter((f) => f !== "pad").map((f) => `<code>${f}</code>`).join(", ")}.</li>
          <li>Valen los nombres habituales de FileBot (<code>{n}</code>, <code>{y}</code>, <code>{t}</code>, <code>{s00e00}</code>, <code>{vf}</code>…), pero no su código Groovy.</li></ul>
        <label class="campo">Nombre de las carpetas de temporada<input type="text" name="carpeta_temporada" value="${esc(a.carpeta_temporada)}"><span class="ayuda">Es lo que escribe <code>{carpeta_temporada}</code>: «Temporada 01». Plex también entiende «Season».</span></label></div>
      <div class="fila"><button class="boton primario" type="submit">Guardar nombres</button></div>
    </form>`;
  $("[data-volver]", v).onclick = () => irA("ajustes");
  const form = $("#form-nombres");
  $$("[data-tipo]", form).forEach((caja) => {
    const campo = $(".formato", caja), plantilla = $("[data-plantilla]", caja), salida = $(".ejemplos", caja);
    let espera, turno = 0;
    const probar = async () => {
      plantilla.value = [...plantilla.options].some((o) => o.value === campo.value.trim()) ? campo.value.trim() : "";
      const mio = ++turno;
      try {
        const r = await api("POST", "/api/formatos/probar", { tipo: caja.dataset.tipo, formato: campo.value });
        if (mio !== turno) return;
        campo.setAttribute("aria-invalid", r.error ? "true" : "false");
        salida.innerHTML = r.error ? `<p class="motivo">${esc(r.error)}</p>`
          : r.ejemplos.map((e) => `<div>${esc(e).replaceAll("/", '<i>/</i>')}</div>`).join("");
      } catch { /* sesión caducada: ya se muestra el acceso */ }
    };
    campo.oninput = () => { clearTimeout(espera); espera = setTimeout(probar, 250); };
    plantilla.onchange = () => { if (plantilla.value) { campo.value = plantilla.value; probar(); } else campo.focus(); };
    $$("[data-variable]", caja).forEach((b) => (b.onclick = () => {
      campo.setRangeText(`{${b.dataset.variable}}`, campo.selectionStart, campo.selectionEnd, "end");
      campo.focus(); probar();
    }));
    probar();
  });
  form.onsubmit = async (e) => {
    e.preventDefault();
    const datos = Object.fromEntries(new FormData(form));
    datos.carpeta_temporada = datos.carpeta_temporada.trim() || "Temporada";
    try { await api("PUT", "/api/ajustes", datos); aviso("Nombres guardados."); }
    catch (err) { aviso(err.message, true); }
  };
}

/* ---------- ajustes ---------- */
const resumenAvisos = (a) => { const n = (m) => a.tipos_aviso.filter((t) => t.modo === m).length; return `${n("ya")} al momento · ${n("manana")} por la mañana · ${n("no")} nunca`; };
const EXTRAS = [["4k", "cuatrok", "Películas 4K aparte", "Su propia carpeta"], ["iso", "disco", "Discos ISO", "Ordena también los .iso, en su propia carpeta"], ["libros", "libro", "Libros", "Ordena epub, mobi y azw3 como «Autor/Título»"],
  ["audiolibros", "musica", "Audiolibros", "Un .m4b o una carpeta de .mp3, para Audiobookshelf"], ["comics", "libro", "Cómics y manga", "Ordena .cbz y .cbr por serie y número, para Komga o Kavita"],
  ["anime", "anime", "Anime aparte", "Su propia carpeta y numeración"],
  ["musica", "musica", "Música", "Reconoce canciones y álbumes"], ["subtitulos", "subtitulos", "Subtítulos", "Descarga los que falten"]];

const MODULOS = [["ordenar", "usar_ordenar", "reloj", "Ordenar descargas", "Renombra y coloca lo que termina de bajar. Es lo principal"],
  ["torrents", "usar_torrents", "torrents", "Torrents", "Vigila Download Station y arregla los que dejan de compartir"],
  ["ficheros", "usar_archivos", "archivos", "Archivos", "El menú para vincular, limpiar Descargas y la papelera"],
  ["archivos", "archivos_avanzado", "biblioteca", "Biblioteca", "El menú de series, sagas e idioma, y en Archivos: repetidas, versiones y nombres"],
  ["discos", "usar_discos", "disco", "Discos", "Su menú: el espacio de cada disco y cuándo se llena. Avisa si falta sitio, pausa lo que no cabe y reparte"],
  ["trackers", "usar_trackers", "fuentes", "Trackers", "Busca, descarga y vuelve a compartir. Solo UNIT3D"],
  ["registro", "usar_registro", "registro", "Registro", "Su menú: qué ha hecho la app y los errores"]];
const NORMAS = "Cada tracker pone las suyas, y saltárselas puede costarte la cuenta. Comprueba:\n\n· Si permite usar su API y programas como este.\n· Cuánto tiempo hay que compartir cada torrent.\n· Si puedes volver a compartir archivos que ya tenías.\n· Si te obliga a usar siempre la misma IP. Las consultas salen desde tu NAS.";

// Ajustes: categorías con su resumen, y un buscador que mira en todas.
async function vistaAjustes() {
  const v = $("#vista");
  let a;
  try { a = await api("GET", "/api/ajustes"); } catch { return; }
  if (estado.vista !== "ajustes") return;
  const lite = a.modo_lite, x = (id) => a.extras.includes(id);
  const con = (ok, si = "Conectado", no = "Conectar") => `<span class="chip ${ok ? "verde" : "gris"}">${ok ? si : no}</span>`;
  const fila = (id, ico, titulo, detalle, chip = "", mas = "") => ({ busca: `${titulo} ${detalle} ${mas}`, html: `<button class="ajuste" data-abrir="${id}"><span class="icono-modo">${icono(ico)}</span>
    <span class="cuerpo-ajuste"><b>${titulo}</b><small>${esc(detalle)}</small></span>${chip}<span class="ir">${icono("flecha")}</span></button>` });
  const llave = (atributo, ico, titulo, detalle, puesto, extra = "") => ({ busca: `${titulo} ${detalle}`, html: `<div class="ajuste"><span class="icono-modo">${icono(ico)}</span><span class="cuerpo-ajuste"><b>${titulo}</b><small>${detalle}</small></span>${extra}
    <label class="interruptor" aria-label="${titulo}"><input type="checkbox" ${atributo} ${puesto ? "checked" : ""}></label></div>` });
  const gestor = a.gestores.find((g) => g.id === a.gestor), lector = a.lector_correo && a.smtp_servidor || a.kavita_url || a.komga_url || a.abs_url || a.cwa_carpeta;
  const conexiones = [
    ["gestor", "descargas", "Gestor de torrents", gestor ? gestor.nombre : "qBittorrent, Transmission, Download Station…", a.gestor && (a.gestor !== "ds" || a.ds_contrasena_puesta), "h&r días mínimos ratio"],
    ["plex", "plex", "Plex", "Actualiza la biblioteca", a.plex_url && a.plex_token_puesta],
    ["telegram", "telegram", "Telegram", "El bot de novedades", a.telegram_chat && a.telegram_token_puesta],
    ["bot", "descargas", "Bot de descargas", a.bot_nombre || "Pide por Telegram y te dice si ya lo tienes", a.bot_nombre],
    ...(a.usar_trackers && !lite ? [["tracker", "fuentes", "Trackers (UNIT3D)", a.trackers.map((t) => t.nombre).join(", ") || "Aún no hay ninguno", a.trackers.length, "h&r"]] : []),
    ...((x("libros") || x("comics") || x("audiolibros")) && !lite ? [["lector", "libro", "Libros, cómics y audiolibros", "Correo del lector, Kavita, Komga, Audiobookshelf…", lector, "kindle kobo calibre"]] : []),
    ["portainer", "subir", "Portainer", "Para actualizar la app con un botón", a.actualizador.configurado, "actualizar versión"],
  ];
  const todas = [
    { id: "usar", ico: "ajustes", titulo: "Qué quieres usar", resumen: lite ? "Modo lite" : `${MODULOS.filter(([, c]) => a[c]).length} de ${MODULOS.length} activadas`, filas: [
      llave('data-modulo="modo_lite"', "hoja", "Modo lite", "Solo ordenar y renombrar. Lo demás se apaga de verdad", lite),
      ...MODULOS.filter(([id]) => !lite || id === "ordenar").map(([, clave, ico, titulo, detalle]) => llave(`data-modulo="${clave}"`, ico, titulo, detalle, a[clave]))] },
    { id: "conexiones", ico: "enlace", titulo: "Conexiones", resumen: `${conexiones.filter((c) => c[4]).length} de ${conexiones.length} conectadas`, filas: [
      ...conexiones.map(([id, ico, t, d, ok, mas]) => fila(id, ico, t, d, con(ok), mas)),
      ...(a.gestor && !lite ? [fila("mudanza", "mover", "Cambiar de gestor de torrents", "Pasa todos a otro programa sin dejar de compartir", (estado.resumen || {}).mudanza ? '<span class="chip ambar">A medias</span>' : "", "migrar mudanza qbittorrent")] : [])] },
    { id: "avisos", ico: "campana", titulo: "Avisos", resumen: resumenAvisos(a), abre: "avisos", filas: [fila("avisos", "campana", "Avisos", resumenAvisos(a), "", "telegram notificaciones bot preguntar")] },
    { id: "nombres", ico: "nombres", titulo: "Nombres y fuentes", resumen: a.tmdb_clave_puesta ? "Formato y dónde se buscan los títulos" : "Falta la clave de TMDB", mal: !a.tmdb_clave_puesta, filas: [
      fila("nombres", "nombres", "Cómo se llaman", "El formato de carpetas y archivos de cada tipo", "", "plantilla renombrar"),
      fila("fuentes", "fuentes", "Dónde se buscan los títulos", "TMDB, TheTVDB, AniDB, AcoustID, Open Library…", con(a.tmdb_clave_puesta, "Listo", "Falta TMDB"), "claves api isbndb omdb musicbrainz")] },
    { id: "tipos", ico: "peli", titulo: "Tipos de archivo", resumen: ["Películas y series", ...EXTRAS.filter(([id]) => x(id)).map((e) => e[2])].join(", "), filas:
      EXTRAS.map(([id, ico, titulo, detalle]) => llave(`data-extra="${id}"`, ico, titulo, detalle, x(id), x(id) && PANELES["extra_" + id] ? `<button class="boton pequeno" data-abrir="extra_${id}">Configurar</button>` : "")) },
    ...(lite ? [] : [{ id: "funciona", ico: "hoja", titulo: "Reglas y torrents", resumen: [a.papelera_dias ? `Papelera de ${a.papelera_dias} días` : "Sin papelera", a.ds_dias_minimos ? `H&R ${a.ds_dias_minimos} días` : ""].filter(Boolean).join(" · "), mal: !!a.compartiendo_error, filas: [
      fila("reglas", "historial", "Reglas y papelera", [a.regla_4k ? "4K a su carpeta" : "", a.regla_analizar ? "análisis nocturno" : "", a.papelera_dias ? `papelera de ${a.papelera_dias} días` : "sin papelera"].filter(Boolean).join(" · ")),
      ...(a.usar_torrents && a.gestor_da_torrent ? [fila("enlaces", "enlace", "Dónde quedan los enlaces", a.enlaces_en === "compartiendo" ? "En Descargas/Compartiendo" : "En Descargas, como siempre", a.compartiendo_error ? '<span class="chip ambar">Parado</span>' : "", "acceso directo symlink")] : []),
      ...(a.gestor === "ds" ? [fila("ritmo", "reloj", "Velocidad de subida", a.ritmo_activo ? (a.ritmo_error || `Según la hora${a.ritmo_ahora == null ? "" : `. Ahora, ${a.ritmo_ahora ? `${a.ritmo_ahora / 1000} MB/s` : "sin límite"}${a.ritmo_motivo ? `: ${a.ritmo_motivo}` : ""}`}`) : "Siempre la misma", "", "límite horario")] : []),
      fila("familia", "peli", "Modo familia", a.familia ? "Activado" : "Una página solo para mirar lo nuevo")] }]),
    { id: "seguridad", ico: "escudo", titulo: "Seguridad", resumen: [a.dos_pasos_secreto_puesta ? "Doble verificación" : "Solo contraseña", a.https_activo ? "HTTPS" : ""].filter(Boolean).join(" · "), filas: [
      fila("clave", "candado", "Contraseña", "Cambiar la de esta web"),
      fila("dospasos", "escudo", "Doble verificación", "Además de la contraseña, un código del móvil. Opcional", con(a.dos_pasos_secreto_puesta, "Activada", "Apagada"), "2fa totp authenticator"),
      fila("https", "candado", "HTTPS", "Cifra la conexión con esta web. Opcional", con(a.https_activo, a.https_obligatorio ? "Obligatorio" : "Encendido", "Apagado"), "certificado ssl"),
      fila("copias", "historial", "Copias de seguridad", lite ? "Ajustes, tareas e historial" : "Ajustes, historial y tus .torrent")] },
    { id: "sistema", ico: "movil", titulo: "Esta app", resumen: `Versión ${estado.version || ""}`, filas: [
      { busca: "Aspecto tema oscuro claro", html: `<label class="ajuste"><span class="icono-modo">${icono("cuatrok")}</span><span class="cuerpo-ajuste"><b>Aspecto</b></span><select id="tema" style="width:auto" aria-label="Aspecto">${[["", "Como el sistema"], ["hora", "Oscuro de 21:00 a 8:00"], ["claro", "Claro"], ["oscuro", "Oscuro"]].map(([k, n]) => `<option value="${k}" ${k === tema() ? "selected" : ""}>${n}</option>`).join("")}</select></label>` },
      fila("movil", "movil", "Ponerla en el móvil", "Con su icono, como una app más", "", "instalar pwa pantalla de inicio atajo"),
      fila("pausar", "pausa", "Pausar todo", "Nada automático durante unas horas"),
      fila("informe", "grafica", "Informe del mes", "Lo añadido, lo borrado, el espacio y el ratio"),
      ...(usa("registro") ? [] : [fila("registro", "registro", "Registro", "Qué ha hecho la app y los errores")])] },
  ];
  const cuerpo = (c) => `<section><div class="tarjeta ajustes">${c.filas.map((f) => f.html).join("")}</div></section>`;
  const llano = (t) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const pintar = () => {
    const buscado = llano(estado.buscaAjuste || "").trim(), c = !buscado && todas.find((g) => g.id === estado.ajuste);
    const caja = $("#ajustes-caja", v);
    $("#cab-ajustes", v).hidden = !!c;
    if (c) {
      caja.innerHTML = `<div><button class="volver" id="volver-a">${icono("flecha")}Ajustes</button><h1>${c.titulo}</h1></div>${cuerpo(c)}`;
      $("#volver-a", v).onclick = () => { estado.ajuste = ""; pintar(); };
    } else if (buscado) {
      const hay = todas.map((g) => ({ ...g, filas: g.filas.filter((f) => buscado.split(/\s+/).every((p) => llano(`${g.titulo} ${f.busca}`).includes(p))) })).filter((g) => g.filas.length);
      caja.innerHTML = hay.map((g) => `<div><h3 class="grupo">${g.titulo}</h3>${cuerpo(g)}</div>`).join("") || sinNada("Ningún ajuste se llama así.");
    } else caja.innerHTML = `<div class="categorias">${todas.map((g) => `<button class="categoria" data-cat="${g.id}"><span class="icono-modo">${icono(g.ico)}</span><b>${g.titulo}</b><small class="${g.mal ? "ojo" : ""}">${esc(g.resumen)}</small></button>`).join("")}</div>`;
    $$("[data-cat]", caja).forEach((b) => (b.onclick = () => { const g = todas.find((y) => y.id === b.dataset.cat); if (g.abre) return abrirPanel(g.abre, a); estado.ajuste = g.id; pintar(); scrollTo(0, 0); }));
    activar(caja);
  };
  const ABREN = { nombres: () => irA("nombres"), registro: () => irA("registro"), copias: verCopias, bot: verBot, gestor: () => verGestor(), tracker: verTrackers, fuentes: () => verFuentes(a), mudanza: verMudanza,
    dospasos: () => verDosPasos(a.dos_pasos_secreto_puesta), https: verHttps, movil: verMovil, pausar: pausarTodo, informe: () => verInforme() };
  const activar = (caja) => {
    if ($("#tema", caja)) $("#tema", caja).onchange = (e) => { try { localStorage.setItem("tema", e.target.value); } catch { /* solo esta vez */ } ponerTema(e.target.value); };
    $$("[data-abrir]", caja).forEach((b) => (b.onclick = () => (ABREN[b.dataset.abrir] || (() => abrirPanel(b.dataset.abrir, a)))()));
    $$("[data-modulo]", caja).forEach((c) => (c.onchange = async () => {
      const trackers = c.dataset.modulo === "usar_trackers" && c.checked;
      if (trackers && !(await confirmar("Antes, lee las normas de tu tracker", NORMAS, "Las he leído, activar"))) { c.checked = false; return; }
      try { await api("PUT", "/api/ajustes", { [c.dataset.modulo]: c.checked }); await cargarResumen(); } catch (e) { aviso(e.message, true); }
      await vistaAjustes();
      if (trackers && !a.trackers.length) editarTracker();
    }));
    $$("[data-extra]", caja).forEach((c) => (c.onchange = async () => {
      try {
        await api("PUT", "/api/ajustes", { extras: EXTRAS.map((e) => e[0]).concat("fuentes").filter((id) => (id === c.dataset.extra ? c.checked : x(id))) });
        await cargarResumen(); vistaAjustes();
        if (c.checked && !((estado.resumen || {}).tareas || []).some((t) => t["destino_" + ({ "4k": "peliculas_4k" }[c.dataset.extra] || c.dataset.extra)]) && c.dataset.extra !== "subtitulos") aviso("Activado. Elige su carpeta en la tarea: Inicio → lápiz.");
      } catch (e) { aviso(e.message, true); }
    }));
  };
  if (!$("#ajustes-caja", v)) v.innerHTML = `<div class="ancho-ajustes pila"><div id="cab-ajustes" class="pila"><div class="cabecera junta"><h1>Ajustes</h1>${selectorVista()}</div>
    <input type="search" class="busqueda" id="buscar-a" placeholder="Buscar un ajuste: Plex, papelera, HTTPS…" aria-label="Buscar un ajuste" value="${esc(estado.buscaAjuste || "")}"></div><div id="ajustes-caja" class="pila"></div></div>`;
  $("#buscar-a", v).oninput = (e) => { estado.buscaAjuste = e.target.value; pintar(); };
  activarVista(v, vistaAjustes);
  pintar();
}

function verFuentes(a) {
  const m = abrirModal(`<header><h2>Dónde se buscan los títulos</h2><button class="boton fantasma" data-cerrar aria-label="Cerrar">✕</button></header><div class="cuerpo">${formularioFuentes(a)}</div>`, "medio");
  activarFuentes($("#form-fuentes", m));
}

/* ---------- seguridad ---------- */
function verDosPasos(puesta) {
  const cab = '<header><h2>Doble verificación</h2><button class="boton fantasma" data-cerrar aria-label="Cerrar">✕</button></header>';
  const m = abrirModal(cab + (puesta ? `<form class="cuerpo pila" id="form-2"><p class="suave">Está activada. Para quitarla, escribe un código de tu app o uno de repuesto.</p><label class="campo">Código<input type="text" name="codigo" inputmode="numeric" autocomplete="one-time-code" required></label></form>
    <footer><button class="boton" data-cerrar>Cerrar</button><button class="boton peligro" form="form-2">Quitarla</button></footer>`
    : `<form class="cuerpo pila" id="form-2"><p class="suave">Al entrar, además de la contraseña, te pedirá un código que cambia cada 30 segundos. Necesitas una app como Google Authenticator, Microsoft Authenticator, Authy o la de contraseñas de tu móvil.</p><label class="campo">Tu contraseña de esta web<input type="password" name="contrasena" autocomplete="current-password" required></label></form>
    <footer><button class="boton" data-cerrar>Cancelar</button><button class="boton primario" form="form-2">Seguir</button></footer>`), "estrecho");
  $("#form-2", m).onsubmit = async (e) => {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(e.target));
    try {
      if (puesta) { await api("POST", "/api/dos-pasos/quitar", d); cerrarModal(); aviso("Doble verificación quitada."); return vistaAjustes(); }
      const r = await api("POST", "/api/dos-pasos/empezar", d);
      const n = abrirModal(`${cab}<form class="cuerpo pila" id="form-3"><div class="qr">${r.qr}</div>
        <p class="suave">Escanéalo con tu app. ¿Estás en el móvil? <a href="${esc(r.url)}">Ábrelo en tu app</a> o copia la clave:</p><code class="clave">${esc(r.secreto.match(/.{1,4}/g).join(" "))}</code>
        <label class="campo">Código que sale en la app<input type="text" name="codigo" inputmode="numeric" autocomplete="one-time-code" maxlength="7" required></label></form>
        <footer><button class="boton" data-cerrar>Cancelar</button><button class="boton primario" form="form-3">Activar</button></footer>`, "estrecho");
      $("#form-3", n).onsubmit = async (e2) => {
        e2.preventDefault();
        try {
          const { repuesto } = await api("POST", "/api/dos-pasos/activar", Object.fromEntries(new FormData(e2.target)));
          abrirModal(`${cab}<div class="cuerpo pila"><p><b>Activada.</b> Guarda estos códigos fuera del móvil: cada uno sirve una vez para entrar si lo pierdes. No se vuelven a enseñar.</p><div class="repuesto">${repuesto.map((c) => `<code>${esc(c)}</code>`).join("")}</div></div>
            <footer><button class="boton primario" data-cerrar>Los he guardado</button></footer>`, "estrecho");
          vistaAjustes();
        } catch (err) { aviso(err.message, true); }
      };
    } catch (err) { aviso(err.message, true); }
  };
}

async function verHttps() {
  let d;
  try { d = await api("GET", "/api/https"); } catch (e) { return aviso(e.message, true); }
  const url = `https://${location.host}/`, b = (orden, texto, clase = "") => `<button class="boton ${clase}" data-https="${orden}">${texto}</button>`;
  const m = abrirModal(`<header><h2>HTTPS</h2><button class="boton fantasma" data-cerrar aria-label="Cerrar">✕</button></header><div class="cuerpo pila">
    ${!d.activo ? `<p class="suave">Cifra lo que va entre tu navegador y el NAS. Funciona en el mismo puerto, así que no hay que tocar nada en Portainer, y http sigue abierto hasta que tú lo cierres.</p><div>${b("encender", "Encender HTTPS", "primario")}</div>`
      : `<div class="franja">${icono("candado")}<div><b>${d.cifrada ? "Estás entrando por HTTPS" : "Encendido"}</b><small>${d.obligatorio ? "Es obligatorio: http te lleva a https" : "http también funciona"}</small></div></div>
        ${d.cifrada ? "" : `<p class="suave">Ábrelo y comprueba que entras. Con el certificado de la app, el navegador avisa la primera vez de que no lo conoce: es normal; elige «Avanzado» y continúa.</p><div><a class="boton primario" href="${esc(url)}">Abrir por HTTPS</a></div>`}
        <div class="fila">${d.obligatorio ? b("soltar", "Permitir también http") : d.cifrada ? b("obligar", "Usar solo HTTPS", "primario") : ""}${b("apagar", "Apagar", "fantasma")}</div>`}
    ${P.mas("Usar mi certificado, sin avisos del navegador", `<p class="suave">Si tienes un dominio con certificado (el de Synology o Let's Encrypt), pega aquí los dos textos. La clave se queda en el NAS. Si ya usas el proxy inverso de Synology con HTTPS, no necesitas nada de esto.</p>
      <label class="campo">Certificado<textarea name="certificado" rows="3" spellcheck="false" placeholder="-----BEGIN CERTIFICATE-----"></textarea></label><label class="campo">Clave privada<textarea name="clave" rows="3" spellcheck="false" placeholder="-----BEGIN PRIVATE KEY-----"></textarea></label><div class="fila">${b("certificado", "Usar este certificado")}${d.certificado ? b("renovar", "Volver al de la app", "fantasma") : ""}</div>`)}</div>`, "medio");
  $$("[data-https]", m).forEach((x) => (x.onclick = async () => {
    x.disabled = true;
    try {
      const orden = x.dataset.https;
      await api("POST", `/api/https/${orden}`, orden === "certificado" ? { certificado: $("[name=certificado]", m).value, clave: $("[name=clave]", m).value } : {});
      if (orden === "apagar" && location.protocol === "https:") return location.replace(`http://${location.host}/`);
      aviso("Hecho."); verHttps(); vistaAjustes();
    } catch (e) { aviso(e.message, true); x.disabled = false; }
  }));
}

function verMovil() {
  const iphone = /iPhone|iPad/.test(navigator.userAgent), pasos = (t, l) => `<section><h3 class="grupo">${t}</h3><ol class="pasos">${l.map((p) => `<li>${p}</li>`).join("")}</ol></section>`;
  const ios = pasos("iPhone o iPad, con Safari", ["Abre esta web en Safari.", "Toca <b>Compartir</b> (el cuadrado con la flecha).", "<b>Añadir a pantalla de inicio</b>."]);
  const android = pasos("Android, con Chrome", ["Abre esta web en Chrome.", "Toca los tres puntos de arriba.", "<b>Añadir a pantalla de inicio</b> o <b>Instalar aplicación</b>.", "Si mantienes pulsado el icono, salen los accesos a Torrents, Archivos y Biblioteca."]);
  abrirModal(`<header><h2>Ponerla en el móvil</h2><button class="boton fantasma" data-cerrar aria-label="Cerrar">✕</button></header><div class="cuerpo pila">${iphone ? ios + android : android + ios}
    ${estado.instalar ? `<div><button class="boton primario" id="instalar">${icono("movil")}Instalar ahora</button></div>` : '<p class="suave">En Android, para que se instale como app completa y tenga los accesos hace falta HTTPS con un certificado de confianza. Sin él queda un icono que abre la web, que también sirve.</p>'}</div>`, "medio");
  if ($("#instalar")) $("#instalar").onclick = () => { estado.instalar.prompt(); estado.instalar = null; cerrarModal(); };
}
addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); estado.instalar = e; });

/* ---------- cambiar de gestor ---------- */
async function verMudanza() {
  let d;
  try { d = await api("GET", "/api/mudanza"); } catch (e) { return aviso(e.message, true); }
  const m = abrirModal(`<header><div><h2>Cambiar de gestor de torrents</h2>${d.fase ? `<p class="suave">${esc(d.viejo)} → ${esc(d.nuevo)}</p>` : ""}</div><button class="boton fantasma" data-cerrar aria-label="Cerrar">✕</button></header><div class="cuerpo pila" id="mudanza">${cargando}</div>`, "medio"), caja = $("#mudanza", m);
  await seguirLimpieza(caja, (e) => {
    const res = resumenLimpieza(e.resultado, "mudando"), ir = async (orden, datos = {}) => { try { await api("POST", `/api/mudanza/${orden}`, datos); cargarResumen().catch(() => {}); verMudanza(); } catch (x) { aviso(x.message, true); } };
    api("GET", "/api/mudanza").then((d2) => { if (!caja.isConnected) return; d = d2; pintar(res, ir); }).catch((x) => (caja.innerHTML = `<p>${esc(x.message)}</p>`));
  });
  function pintar(res, ir) {
    const n = (k, uno, varios) => `${k} ${k === 1 ? uno : varios}`, no = Object.entries(d.no_pueden || {}), fallos = Object.entries(d.fallos || {});
    const fuera = `${no.length ? `<div class="tarjeta">${no.map(([t, k]) => `<div class="torrent fino"><div><b>${n(k, "se queda", "se quedan")} donde ${k === 1 ? "está" : "están"}</b><small>${esc(t)}</small></div></div>`).join("")}</div>` : ""}`;
    if (!d.fase) {
      caja.innerHTML = `${res}<ul class="ventajas"><li>De uno en uno: se pausa en ${esc(d.viejo)}, se añade en el nuevo y solo sigue cuando ya comparte</li><li>Tus archivos no se mueven ni se borran</li><li>Si uno no va, vuelve a compartir en ${esc(d.viejo)}</li><li>El tiempo y lo subido para el tracker se recuerdan</li><li>Se puede deshacer entero</li></ul>
        <div class="aviso ambar">${icono("info")}<p>Antes, mira que tu tracker admita el programa nuevo y que salga a internet con la misma IP. Y que tenga montadas las mismas carpetas que esta app.</p></div>
        <form class="pila" id="form-m"><label class="campo">Pasar a<select name="gestor">${d.gestores.map((g) => `<option value="${g.id}">${esc(g.nombre)}</option>`).join("")}</select></label>
        <label class="campo">Dirección<input type="text" name="url" required autocomplete="off"><span class="ayuda" id="ayuda-m"></span></label><div class="dos-col"><label class="campo" id="usuario-m">Usuario<input type="text" name="usuario" autocomplete="off"></label><label class="campo">Contraseña<input type="password" name="contrasena" autocomplete="off"></label></div>
        ${P.mas("Más opciones", `<label class="campo">Carpetas con otro nombre<textarea name="rutas" rows="2" spellcheck="false" placeholder="/downloads = /volume2/Descargas"></textarea><span class="ayuda">La suya = la de aquí, una por línea. Vacío si las llama igual.</span></label>${P.casilla({}, "sin_verificar", "Aceptar un certificado propio")}`)}
        <button class="boton primario">Conectar y comprobar</button></form>`;
      const f = $("#form-m", caja), poner = () => { const g = d.gestores.find((x) => x.id === f.gestor.value); f.url.placeholder = g.ejemplo; $("#ayuda-m", caja).textContent = g.ayuda; $("#usuario-m", caja).hidden = !g.usuario; };
      f.gestor.onchange = poner; poner();
      f.onsubmit = async (ev) => { ev.preventDefault(); const b = $("button.primario", f); b.disabled = true; b.textContent = "Conectando…"; try { await api("POST", "/api/mudanza/preparar", { ...Object.fromEntries(new FormData(f)), sin_verificar: f.sin_verificar.checked }); verMudanza(); } catch (x) { aviso(x.message, true); b.disabled = false; b.textContent = "Conectar y comprobar"; } };
      return;
    }
    if (d.fase === "hecha") {
      caja.innerHTML = `${res}<div class="franja">${icono("hoja")}<div><b>${esc(d.nuevo)} ya es tu gestor</b><small>${n(d.hechos, "torrent comparte", "torrents comparten")} allí</small></div></div><p class="suave">En ${esc(d.viejo)} siguen en pausa por si quieres volver. Cuando lleves unos días bien, quítalos de allí: los archivos no se tocan.</p>
        <div class="fila"><button class="boton primario" data-o="limpiar">Quitarlos de ${esc(d.viejo)}</button><button class="boton" data-o="deshacer">Volver a ${esc(d.viejo)}</button></div>`;
    } else {
      const medias = d.fase === "moviendo";
      caja.innerHTML = `${res}<div class="cifras"><div class="cifra"><b>${d.pueden}</b><small>por pasar · ${tamano(d.tamano)}</small></div><div class="cifra"><b class="${d.hechos ? "bien" : ""}">${d.hechos}</b><small>ya en ${esc(d.nuevo)}</small></div></div>${fuera}
        ${fallos.length ? P.mas(`No han podido pasar · ${fallos.length}`, `<div class="tarjeta">${fallos.map(([t, x]) => `<div class="torrent fino"><div><b>${esc(t)}</b><small class="ojo">${esc(x)}</small></div></div>`).join("")}</div>`) : ""}
        ${d.puede_rapido && d.pueden ? P.casilla({ rapido: true }, "rapido", "Rápido", `Esta app ya comprueba sus huellas antes, así que ${esc(d.nuevo)} no los vuelve a leer enteros. Sin esto puede tardar horas.`) : ""}
        <p class="suave">Empieza por el más pequeño: si algo no va, se para ahí. Mientras dura, no se ordena ni se vigila nada.</p>
        <div class="fila">${d.pueden || d.a_medias ? `<button class="boton primario" data-o="empezar">${medias ? "Seguir" : "Empezar"}</button>` : ""}${medias && d.hechos && !d.a_medias ? `<button class="boton ${d.pueden ? "" : "primario"}" data-o="cambiar">Usar ya ${esc(d.nuevo)}</button>` : ""}${medias ? '<button class="boton fantasma" data-o="deshacer">Deshacer</button>' : '<button class="boton fantasma" data-o="olvidar">Cancelar</button>'}</div>`;
    }
    const SEGURO = { cambiar: ["¿Usar ya el nuevo?", `Los que no han pasado siguen compartiendo en ${d.viejo}, pero esta app dejará de vigilarlos.`, "Usar el nuevo"], limpiar: [`¿Quitarlos de ${d.viejo}?`, "Solo se quitan de su lista. Se comprueba uno a uno que sus archivos siguen ahí. Después ya no se podrá deshacer.", "Quitarlos"], deshacer: ["¿Volver atrás?", `Se quitan de ${d.nuevo} y vuelven a compartir en ${d.viejo}.`, "Volver atrás"] };
    $$("[data-o]", caja).forEach((b) => (b.onclick = async () => {
      const o = b.dataset.o, rapido = $("[name=rapido]", caja) ? $("[name=rapido]", caja).checked : false;
      if (SEGURO[o] && !(await confirmar(...SEGURO[o]))) return verMudanza();
      ir(o, { rapido });
    }));
  }
}

function formularioFuentes(a) {
  const secreto = (id, titulo, ayuda) => `<label class="campo">${titulo}
      <span class="con-boton"><input type="password" name="${id}" autocomplete="off" placeholder="${a[id + "_puesta"] ? "Guardado ✓ (escribe para cambiarlo)" : "Sin configurar"}">
      ${a[id + "_puesta"] ? `<button type="button" class="boton pequeno" data-quitar="${id}">Quitar</button>` : ""}</span>
      ${ayuda ? `<span class="ayuda">${ayuda}</span>` : ""}</label>`;
  const texto = (id, titulo, ayuda, pista = "") => `<label class="campo">${titulo}<input type="text" name="${id}" value="${esc(a[id])}" placeholder="${esc(pista)}" autocomplete="off">
      ${ayuda ? `<span class="ayuda">${ayuda}</span>` : ""}</label>`;
  const elegir = (id, titulo, opciones, ayuda) => `<label class="campo">${titulo}<select name="${id}">${opciones.map(([val, txt]) => `<option value="${val}" ${a[id] === val ? "selected" : ""}>${esc(txt)}</option>`).join("")}</select>
      ${ayuda ? `<span class="ayuda">${ayuda}</span>` : ""}</label>`;
  const casilla = (id, titulo, ayuda) => `<label class="interruptor"><input type="checkbox" name="${id}" ${a[id] ? "checked" : ""}><span>${titulo}<span class="ayuda">${ayuda}</span></span></label>`;
  const fuentes = (...ids) => ids.map((id) => [id, FUENTES[id]]);
  const probar = (id, txt = "Probar") => `<div class="fila"><button type="button" class="boton" data-probar="${id}">${txt}</button></div>`;
  const enlace = (url, txt) => `<a href="${url}" target="_blank" rel="noopener">${txt}</a>`;
  const servicio = (titulo, puesto, cuerpo) => `<details class="servicio" ${puesto ? "open" : ""}><summary><b>${titulo}</b>${puesto ? '<span class="chip verde">Configurado</span>' : '<span class="chip gris">Opcional</span>'}</summary><div class="pila">${cuerpo}</div></details>`;
  return `<form id="form-fuentes" class="pila">
      <div class="tarjeta relleno pila"><h2>Dónde se buscan los títulos</h2>
        <div class="dos-col">${elegir("fuente_peliculas", "Películas", fuentes("tmdb", "omdb", "tvdb"))}
          ${elegir("fuente_series", "Series", fuentes("tmdb", "tvdb", "tvmaze", "omdb"))}
          ${elegir("fuente_anime", "Anime", fuentes("tmdb", "tvdb", "anidb", "tvmaze"))}
          ${elegir("fuente_musica", "Música", fuentes("acoustid", "musicbrainz", "etiquetas"))}</div>
        ${casilla("probar_otras_fuentes", "Si no aparece, probar en las demás fuentes", "Usa las que tengas configuradas. TVmaze y OMDb dan los títulos en inglés.")}
        ${casilla("leer_mediainfo", "Leer la resolución y los códecs del propio archivo", a.mediainfo ? "Con MediaInfo. Si lo quitas, solo se usa lo que diga el nombre." : "MediaInfo no está instalado aquí: solo se usa lo que diga el nombre.")}
        <label class="campo">Seguridad mínima para ordenar solo: <span id="conf-valor">${a.confianza_minima} %</span>
          <input type="range" name="confianza_minima" min="50" max="100" step="5" value="${a.confianza_minima}"><span class="ayuda">Por debajo, el archivo espera a que lo revises.</span></label></div>
      <div class="tarjeta relleno pila"><h2>Claves de las fuentes</h2>
        ${servicio("TMDB · películas, series y anime", true, `<p class="suave">Es gratis: crea una cuenta en ${enlace("https://www.themoviedb.org/settings/api", "themoviedb.org → Ajustes → API")} y copia la «Clave de API» o el «Token de lectura».</p>
          ${secreto("tmdb_clave", "Clave de TMDB")}${probar("tmdb")}`).replace("Configurado", a.tmdb_clave_puesta ? "Configurado" : "Recomendado")}
        ${servicio("TheTVDB · series y anime, con orden de emisión, DVD o absoluto", a.tvdb_clave_puesta, `<p class="suave">Pide la clave en ${enlace("https://thetvdb.com/api-information", "thetvdb.com → API")}. Algunas claves necesitan además el PIN de suscriptor.</p>
          <div class="dos-col">${secreto("tvdb_clave", "Clave de TheTVDB")}${secreto("tvdb_pin", "PIN (si te lo pide)")}</div>
          ${elegir("orden_tvdb", "Orden de los episodios", [["official", "Emisión"], ["dvd", "DVD"], ["absolute", "Absoluto"]], "Se supone que tus archivos vienen numerados por emisión, y se renumeran al orden que elijas.")}${probar("tvdb")}`)}
        ${servicio("AniDB · solo anime, numeración absoluta", !!a.anidb_cliente, `<p class="suave">Sin datos ya reconoce los animes por su título. Para tener los títulos de los episodios, registra un cliente HTTP en ${enlace("https://wiki.anidb.net/API", "AniDB (explicación en inglés)")}. AniDB bloquea a quien consulta mucho, así que todo se guarda varios días.</p>
          <div class="dos-col">${texto("anidb_cliente", "Nombre del cliente")}${texto("anidb_version", "Versión del cliente")}</div>${probar("anidb")}`)}
        ${servicio("OMDb · películas y series, con datos de IMDb", a.omdb_clave_puesta, `<p class="suave">Clave gratuita en ${enlace("https://www.omdbapi.com/apikey.aspx", "omdbapi.com")}. Los títulos salen en inglés.</p>
          ${secreto("omdb_clave", "Clave de OMDb")}${probar("omdb")}`)}
        ${servicio("TVmaze · series", false, `<p class="suave">No necesita clave. Los títulos salen en inglés.</p>${probar("tvmaze")}`).replace("Opcional", "Sin clave")}
        ${servicio("AcoustID y MusicBrainz · música", a.acoustid_clave_puesta, `<p class="suave">AcoustID reconoce la canción por cómo suena. Crea una aplicación en ${enlace("https://acoustid.org/new-application", "acoustid.org")}. Sin clave se busca en MusicBrainz por artista y título.</p>
          <div class="dos-col">${secreto("acoustid_clave", "Clave de aplicación")}${secreto("acoustid_usuario", "Clave de usuario", `Obligatoria desde 2027. Está en ${enlace("https://acoustid.org/api-key", "tu cuenta")}.`)}</div>
          <div class="fila"><button type="button" class="boton" data-probar="acoustid">Probar AcoustID</button><button type="button" class="boton" data-probar="musicbrainz">Probar MusicBrainz</button></div>`)}
        ${extras().includes("libros") ? servicio("Libros · Open Library, Google Books e ISBNdb", a.isbndb_clave_puesta, `<p class="suave">Open Library y Google Books no necesitan clave: completan el autor, el año, la editorial y las tildes de lo que no dice el epub. ISBNdb es de pago y opcional: pon tu clave de ${enlace("https://isbndb.com/isbn-database", "isbndb.com")}. Goodreads, The StoryGraph, LibraryThing y WorldCat no dan acceso a particulares.</p>
          <label class="interruptor"><input type="checkbox" name="libros_internet" ${a.libros_internet ? "checked" : ""}><span>Buscar en internet lo que falte</span></label>
          ${secreto("isbndb_clave", "Clave de ISBNdb")}${probar("libros")}
          <p class="suave">El correo del lector, Kavita, Komga y Calibre-Web están en Ajustes → Conexiones → Libros, cómics y audiolibros.</p>`) : ""}</div>
      <div class="fila"><button class="boton primario" type="submit">Guardar fuentes</button></div></form>`;
}

function activarFuentes(form) {
  const borrados = new Set();
  form.confianza_minima.oninput = () => ($("#conf-valor").textContent = form.confianza_minima.value + " %");
  $$("[data-quitar]", form).forEach((b) => (b.onclick = () => {
    borrados.add(b.dataset.quitar);
    form[b.dataset.quitar].placeholder = "Se quitará al guardar";
    b.remove();
  }));
  const valores = () => {
    const datos = Object.fromEntries(new FormData(form));
    $$("input[type=checkbox]", form).forEach((c) => (datos[c.name] = c.checked));
    datos.confianza_minima = +datos.confianza_minima;
    return datos;
  };
  form.onsubmit = async (e) => {
    e.preventDefault();
    const datos = valores();
    borrados.forEach((id) => { if (!datos[id]) datos[id] = null; });
    try { await api("PUT", "/api/ajustes", datos); aviso("Fuentes guardadas."); vistaAjustes(); }
    catch (err) { aviso(err.message, true); }
  };
  $$("[data-probar]", form).forEach((b) => (b.onclick = async () => {
    b.disabled = true;
    try { aviso((await api("POST", `/api/probar/${b.dataset.probar}`, valores())).mensaje); }
    catch (e) { aviso(e.message, true); }
    b.disabled = false;
  }));
}

// Piezas de los formularios. Cada panel muestra solo lo suyo y guarda solo lo suyo.
const P = {
  secreto: (a, id, titulo, ayuda = "") => `<label class="campo">${titulo}<input type="password" name="${id}" autocomplete="off" placeholder="${a[id + "_puesta"] ? "Guardado ✓" : ""}">${ayuda ? `<span class="ayuda">${ayuda}</span>` : ""}</label>`,
  texto: (a, id, titulo, pista = "", ayuda = "") => `<label class="campo">${titulo}<input type="text" name="${id}" value="${esc(a[id])}" placeholder="${esc(pista)}" autocomplete="off">${ayuda ? `<span class="ayuda">${ayuda}</span>` : ""}</label>`,
  elegir: (a, id, titulo, opciones) => `<label class="campo">${titulo}<select name="${id}">${opciones.map(([x, n]) => `<option value="${x}" ${a[id] === x ? "selected" : ""}>${esc(n)}</option>`).join("")}</select></label>`,
  numero: (a, id, titulo, ayuda, maximo) => `<label class="campo">${titulo}<input type="number" name="${id}" value="${esc(a[id])}" min="0" max="${maximo}" inputmode="numeric"><span class="ayuda">${ayuda}</span></label>`,
  casilla: (a, id, titulo, ayuda = "") => `<label class="interruptor"><input type="checkbox" name="${id}" ${a[id] ? "checked" : ""}><span>${titulo}${ayuda ? `<span class="ayuda">${ayuda}</span>` : ""}</span></label>`,
  enlace: (url, txt) => `<a href="${url}" target="_blank" rel="noopener">${txt}</a>`,
  mas: (titulo, cuerpo) => `<details class="mas"><summary>${titulo}</summary><div class="pila">${cuerpo}</div></details>`,
  fuente: (titulo, puesto, cuerpo) => `<details class="servicio" ${puesto ? "open" : ""}><summary><b>${titulo}</b></summary><div class="pila">${cuerpo}</div></details>`,
  probar: (id, txt = "Probar") => `<div><button type="button" class="boton pequeno" data-probar="${id}">${txt}</button></div>`,
};
const varias = (...ids) => ids.map((id) => [id, FUENTES[id]]);

const PANELES = {
  plex: { titulo: "Plex", probar: "plex", cuerpo: (a) => `<div class="conectar"><button type="button" class="boton primario" id="conectar-plex">${icono("plex")}${a.plex_token_puesta ? "Volver a conectar" : "Conectar con Plex"}</button>
      <p class="suave">Se abre la web de Plex, aceptas y listo. No hay que copiar ningún token.</p></div>
      ${P.mas("Usar dirección y token", P.texto(a, "plex_url", "Dirección", "Ejemplo: http://192.168.1.50:32400") + P.secreto(a, "plex_token", "Token"))}` },
  telegram: { titulo: "Telegram", probar: "telegram", cuerpo: (a) => `<p class="suave">Solo para avisos puedes usar el mismo bot que otro programa.</p>${P.secreto(a, "telegram_token", "Token del bot")}${P.texto(a, "telegram_chat", "Tu chat", "Ejemplo: 123456789", "Te lo dice @userinfobot.")}` },
  avisos: { titulo: "Avisos", guardar: (d) => {
    const avisos = {}, avisos_bot = {};
    Object.keys(d).filter((k) => k.startsWith("av_")).forEach((k) => { avisos[k.slice(3)] = d[k]; delete d[k]; });
    Object.keys(d).filter((k) => k.startsWith("bt_")).forEach((k) => { avisos_bot[k.slice(3)] = d[k]; delete d[k]; });
    return api("PUT", "/api/ajustes", { ...d, avisos, ...(Object.keys(avisos_bot).length ? { avisos_bot } : {}) });
  }, cuerpo: (a) => {
    const oculto = { torrents: !usa("torrents"), arreglos: !usa("torrents"), subida: !usa("torrents"), borrados: !usa("torrents"), espacio: !usa("discos"), limpieza: !usa("archivos"), deseos: !usa("trackers"), semanal: usa("lite") };
    const NOMBRES = { ya: "Al momento", manana: "Por la mañana", preguntar: "Preguntarme", no: "Nunca" };
    const sel = (nombre, etiqueta, actual, lista) => `<select name="${nombre}" aria-label="${esc(etiqueta)}">${lista.map(([x, n]) => `<option value="${x}" ${actual === x ? "selected" : ""}>${n}</option>`).join("")}</select>`;
    return `${a.bot_conectado ? '<p class="suave">Todo llega por el bot de novedades. Por el de descargas, solo lo que elijas aquí, también lo que pediste desde él.</p>' : ""}
      <div class="tarjeta ajustes lista-avisos">${a.tipos_aviso.filter((t) => !oculto[t.id]).map((t) => `<div class="ajuste fino aviso-tipo"><span class="cuerpo-ajuste"><b>${esc(t.nombre)}</b><small>${esc(t.detalle)}${t.pregunta ? ` · ❓ ${esc(t.pregunta)}` : ""}</small></span>
        <span class="selects">${sel(`av_${t.id}`, t.nombre, t.modo, t.modos.map((m) => [m, NOMBRES[m]]))}${a.bot_conectado ? sel(`bt_${t.id}`, `${t.nombre}: por qué bot`, t.bot, [["novedades", "Bot novedades"], ["descargas", "Bot descargas"]]) : ""}</span></div>`).join("")}</div>
      <label class="campo">«Por la mañana» es a las<input type="time" name="avisos_hora" value="${esc(a.avisos_hora)}"><span class="ayuda">Todo en un solo mensaje.</span></label>
      ${P.casilla(a, "avisos_silencio", "De noche, nada", "Lo que pase se junta con lo de la mañana.")}
      <label class="campo">La noche empieza a las<input type="time" name="avisos_callar" value="${esc(a.avisos_callar)}"></label>
      ${P.mas("Más opciones", `<label class="campo">Quién avisa de lo nuevo<select name="quien_avisa">${[["organizador", "El organizador, al ordenarlo"], ["plex", "Plex, cuando ya se puede ver"], ["nadie", "Nadie"]].map(([x, n]) => `<option value="${x}" ${a.quien_avisa === x ? "selected" : ""}>${n}</option>`).join("")}</select></label>
      ${P.casilla(a, "aviso_ficha", "Con carátula y ficha", "Sinopsis, nota, calidad, audio y tamaño.")}
      ${!a.usar_discos || a.modo_lite ? "" : `${P.numero(a, "espacio_minimo", "Poco espacio es menos del … %", "0 = sin avisos.", 50)}${P.casilla(a, "pausar_sin_sitio", "Pausar descargas que no caben", "Pausa las últimas añadidas y las reanuda cuando hay sitio.")}`}
      ${P.casilla(a, "telegram_botones", "Cambiar los avisos con /avisos", "Desde el chat del bot de novedades. Para esto y para «Preguntarme» por ese bot, tiene que ser un bot solo para el organizador.")}
      ${P.casilla(a, "avisar_version", "Decirme en Inicio si hay versión nueva")}`)}`;
  } },
  enlaces: { titulo: "Dónde quedan los enlaces", cuerpo: (a) => `${a.compartiendo_error ? `<div class="aviso ambar">${icono("info")}<p style="flex:1">Parado: ${esc(a.compartiendo_error)}</p><button type="button" class="boton pequeno" id="reintentar-c">Reintentar</button></div>` : a.compartiendo_en_curso ? `<div class="aviso">${icono("info")}<p>Pasando «${esc(a.compartiendo_en_curso)}».</p></div>` : ""}
      <div class="opciones">${[["descargas", "En Descargas", "Como siempre: cada enlace se queda donde lo bajó Download Station."], ["compartiendo", "En Descargas/Compartiendo", "Lo ya ordenado (enlaces y copias) pasa a esa carpeta y en Descargas solo queda lo que baja."]]
        .map(([x, n, d]) => `<label class="opcion ${a.enlaces_en === x ? "elegida" : ""}"><input type="radio" name="enlaces_en" value="${x}" ${a.enlaces_en === x ? "checked" : ""}><div><b>${n}</b><span>${d}</span></div></label>`).join("")}</div>
      <p class="suave">Download Station no puede cambiar de carpeta un torrent terminado: se quita y se vuelve a añadir, y lo verifica entero. También pasan los que ya tienes, de uno en uno. Si alguno no vuelve a compartir, se para y te avisa.</p>
      <div class="fila"><button type="button" class="boton pequeno" id="simular-c">Ver qué torrents pasarían</button></div><div id="simulado-c"></div>` },
  reglas: { titulo: "Reglas y papelera", cuerpo: (a) => `${P.numero(a, "papelera_dias", "Días en la papelera", "Lo que quites se puede recuperar durante ese tiempo. 0 = se borra en el momento.", 60)}${P.casilla(a, "ocultar_carpetas", "Ocultar en Descargas las carpetas que parecen vacías", "Las de series ya movidas, que solo tienen accesos directos. Se siguen compartiendo.")}
      ${P.casilla(a, "regla_analizar", "Analizar las películas nuevas cada noche", "A las 4 de la madrugada.")}${P.casilla(a, "regla_4k", "Las 4K, siempre a su carpeta", "Cada noche, si la carpeta 4K está en el mismo disco.")}
      ${P.casilla(a, "regla_versiones", "Quedarme solo con la mejor versión", "Cada noche, con tu criterio de Archivos → Versiones. Si un torrent usa la otra, vuelve a Descargas y se sigue compartiendo. Lo dudoso no se toca.")}` },
  ritmo: { titulo: "Velocidad de subida", cuerpo: (a) => `${a.ritmo_error ? `<div class="aviso ambar">${icono("info")}<p>${esc(a.ritmo_error)}</p></div>` : ""}${P.casilla(a, "ritmo_activo", "Cambiarla según la hora", "Manda sobre lo que pongas en Download Station.")}
      <p class="suave">En MB/s. 0 = sin límite.</p><div class="dos-col">${P.texto(a, "ritmo_dia", "De día")}${P.texto(a, "ritmo_noche", "De noche")}
      <label class="campo">La noche empieza<input type="time" name="ritmo_desde" value="${esc(a.ritmo_desde)}"></label><label class="campo">Y acaba<input type="time" name="ritmo_hasta" value="${esc(a.ritmo_hasta)}"></label></div>
      ${P.texto(a, "ritmo_plex", "Mientras alguien ve Plex", "", "Al acabar, vuelve a la de antes. Aquí 0 = no cambiarla.")}` },
  familia: { titulo: "Modo familia", cuerpo: (a) => `<p class="suave">Una página con los títulos que han ido llegando. Sin contraseña, sin botones y sin rutas: solo para mirar. Su dirección no se puede adivinar.</p>${P.casilla(a, "familia", "Activar la página")}
      ${a.familia && a.familia_clave ? `<p><a href="/familia/${esc(a.familia_clave)}" target="_blank" rel="noopener">${esc(location.origin)}/familia/${esc(a.familia_clave)}</a></p>` : ""}` },
  extra_subtitulos: { titulo: "Subtítulos", probar: "opensubtitles", cuerpo: (a) => `<p class="suave">De ${P.enlace("https://www.opensubtitles.com/es/consumers", "opensubtitles.com")}. Después actívalos en cada tarea.</p>${P.secreto(a, "opensubtitles_clave", "Clave de API")}
      <div class="dos-col">${P.texto(a, "opensubtitles_usuario", "Usuario (opcional)")}${P.secreto(a, "opensubtitles_contrasena", "Contraseña (opcional)")}</div>
      ${P.texto(a, "subtitulos_idiomas", "Idiomas", "es,en")}${P.casilla(a, "subtitulos_solo_exactos", "Solo los hechos para ese mismo archivo", "Así van sincronizados.")}` },
  portainer: { titulo: "Actualizar desde aquí", cuerpo: (a) => `<p class="suave">Con Portainer se baja la imagen nueva y se reinicia el contenedor, como «Update the stack» con «Re-pull image». Tus ajustes no se tocan.</p>
      ${P.texto(a, "portainer_url", "Dirección de Portainer", "http://IP:9000")}
      ${P.secreto(a, "portainer_clave", "Token de acceso", "En Portainer: tu usuario (arriba a la derecha) → Access tokens → Add access token.")}
      <div class="dos-col">${P.texto(a, "portainer_stack", "Stack del organizador", "organizador-medios")}${P.texto(a, "portainer_bot", "Stack del bot de descargas", "Vacío = no", "Si lo pones, se actualiza a la vez.")}</div>
      ${P.probar("portainer", "Probar")}` },
  lector: { titulo: "Libros, cómics y audiolibros", cuerpo: (a) => `<h3 class="grupo">Mandar por correo</h3>
      <p class="suave">Kindle: autoriza el remitente en Amazon (Documentos personales). Kobo: necesita Kobo Stack y tu correo de Kobo como remitente.</p>
      ${P.texto(a, "lector_correo", "Correo del lector", "tu_nombre@kindle.com")}
      <div class="dos-col">${P.texto(a, "smtp_servidor", "Servidor de correo", "smtp.gmail.com")}${P.texto(a, "smtp_puerto", "Puerto", "587", "587, o 465")}</div>
      <div class="dos-col">${P.texto(a, "smtp_usuario", "Usuario", "tu@gmail.com")}${P.secreto(a, "smtp_contrasena", "Contraseña", "En Gmail, una contraseña de aplicación: Cuenta de Google → Seguridad.")}</div>
      ${P.texto(a, "smtp_remitente", "Remitente", "tu@gmail.com", "Normalmente, el mismo que el usuario.")}
      ${P.probar("correo", "Probar el correo")}
      ${P.mas("Kavita, Komga, Audiobookshelf y Calibre-Web", `<p class="suave">Al ordenar algo suyo se les avisa para que lo vean al momento.</p>
        <div class="dos-col">${P.texto(a, "kavita_url", "Kavita", "http://IP:5000")}${P.secreto(a, "kavita_clave", "Clave de Kavita (Auth Key)")}</div>
        <div class="dos-col">${P.texto(a, "komga_url", "Komga", "http://IP:25600")}${P.secreto(a, "komga_clave", "Clave de Komga (API Key)")}</div>
        <div class="fila">${P.probar("kavita", "Probar Kavita")}${P.probar("komga", "Probar Komga")}</div>
        <div class="dos-col">${P.texto(a, "abs_url", "Audiobookshelf", "http://IP:13378")}${P.secreto(a, "abs_clave", "Clave de Audiobookshelf", "En su web: Ajustes → API Keys.")}</div>${P.probar("abs", "Probar Audiobookshelf")}
        ${P.texto(a, "cwa_carpeta", "Carpeta de importación de Calibre-Web Automated", "/volume1/…/cwa-book-ingest", "Se deja ahí una copia de cada libro nuevo.")}`)}` },
  clave: { titulo: "Contraseña", guardar: (d) => api("POST", "/api/ajustes/contrasena", d), cuerpo: () => `<label class="campo">Actual<input type="password" name="actual" autocomplete="current-password" required></label><label class="campo">Nueva<input type="password" name="nueva" autocomplete="new-password" required minlength="8"></label>` },
};

function abrirPanel(id, a) {
  const p = PANELES[id];
  const m = abrirModal(`<header><h2>${p.titulo}</h2><button class="boton fantasma" data-cerrar aria-label="Cerrar">✕</button></header>
    <form class="cuerpo pila" id="panel">${p.cuerpo(a)}</form>
    <footer>${p.probar ? `<button type="button" class="boton izquierda" data-probar="${p.probar}">Probar</button>` : ""}
      <button type="button" class="boton" data-cerrar>Cancelar</button><button class="boton primario" form="panel">${p.boton || "Guardar"}</button></footer>`, "medio");
  const form = $("#panel", m);
  const valores = () => {
    const d = Object.fromEntries(new FormData(form));
    $$("input[type=checkbox]", form).forEach((c) => (d[c.name] = c.checked));
    if (d.confianza_minima) d.confianza_minima = +d.confianza_minima;
    return d;
  };
  form.onchange = () => $$(".opcion", form).forEach((o) => o.classList.toggle("elegida", $("input", o).checked));
  if (form.confianza_minima) form.confianza_minima.oninput = () => ($("#conf-valor", m).textContent = form.confianza_minima.value + " %");
  form.onsubmit = async (e) => {
    e.preventDefault();
    const boton = $("footer .primario", m);
    boton.disabled = true;
    if (p.boton) boton.textContent = "Conectando…";
    try { const r = await (p.guardar ? p.guardar(valores()) : api("PUT", "/api/ajustes", valores())); cerrarModal(); aviso((r && r.mensaje) || "Guardado."); cargarResumen().catch(() => {}); vistaAjustes(); }
    catch (err) {
      aviso(err.message, true);
      if (form.ds_codigo && /verificaci/.test(err.message)) { form.ds_codigo.closest("details").open = true; form.ds_codigo.focus(); }
    }
    boton.disabled = false; boton.textContent = p.boton || "Guardar";
  };
  $$("[data-probar]", m).forEach((b) => (b.onclick = async () => {
    b.disabled = true;
    try { aviso((await api("POST", `/api/probar/${b.dataset.probar}`, valores())).mensaje); }
    catch (e) { aviso(e.message, true); }
    b.disabled = false;
  }));
  if ($("#simular-c", m)) $("#simular-c", m).onclick = async () => {
    const caja = $("#simulado-c", m); caja.innerHTML = cargando;
    try { const { lineas } = await api("POST", "/api/simular/compartiendo", {}); caja.innerHTML = lineas.length ? `<p class="suave">${lineas.length} en total. Nada se ha tocado.</p>${lineasPrueba(lineas)}` : '<p class="suave">Ahora mismo no pasaría ninguno.</p>'; }
    catch (e) { caja.innerHTML = `<p class="suave">${esc(e.message)}</p>`; }
  };
  if ($("#reintentar-c", m)) $("#reintentar-c", m).onclick = async () => { try { await api("POST", "/api/compartiendo/reintentar", {}); cerrarModal(); aviso("Se volverá a intentar."); vistaAjustes(); } catch (e) { aviso(e.message, true); } };
  if ($("#conectar-plex", m)) $("#conectar-plex", m).onclick = () => conectarPlex(m, form);
}

// Conectar el bot: se abre la puerta diez minutos, él pide permiso y aquí se compara el código.
async function verBot() {
  const m = abrirModal(`<header><h2>Bot de descargas</h2><button class="boton fantasma" data-cerrar aria-label="Cerrar">✕</button></header><div class="cuerpo pila" id="bot">${cargando}</div>`, "medio");
  const caja = $("#bot", m);
  const orden = async (cual, d = {}) => { try { return await api("POST", `/api/puente/${cual}`, d); } catch (e) { aviso(e.message, true); return null; } };
  let antes = "";
  const pintar = (d) => {
    const ahora = JSON.stringify([d.conectado, d.abierto, d.pide]);
    if (ahora === antes) return;
    antes = ahora;
    caja.innerHTML = d.conectado ? `<p>✅ <b>${esc(d.nombre)}</b> conectado.</p><p class="suave">Te dirá si ya lo tienes, si cabe y cuándo está listo. Solo puede hacer eso: no ve tus ajustes ni tus claves.</p><div><button class="boton" id="olvidar-b">Desconectar</button></div>`
      : d.pide ? `<p><b>${esc(d.pide.nombre)}</b> quiere conectarse. El bot tiene que enseñarte este mismo código:</p><p class="codigo-bot">${esc(d.pide.codigo)}</p><div class="fila"><button class="boton primario" id="permitir-b">Es el mismo, permitir</button><button class="boton" data-cerrar>No</button></div>`
        : d.abierto ? `<p>Escríbele esto a tu bot:</p><p><code>/conectar ${esc(location.origin)}</code></p><p class="suave">Esperando a que pida permiso… La puerta se cierra sola a los diez minutos.</p>`
          : `<p class="suave">El bot sigue en su propio contenedor. Se conectan sin copiar ninguna clave: pulsa, escríbele una línea y acepta aquí.</p><div><button class="boton primario" id="abrir-b">Conectar</button></div>`;
    $$("[data-cerrar]", caja).forEach((b) => (b.onclick = cerrarModal));
    if ($("#abrir-b", caja)) $("#abrir-b", caja).onclick = async () => { const r = await orden("abrir"); if (r) pintar(r); };
    if ($("#permitir-b", caja)) $("#permitir-b", caja).onclick = async () => { const r = await orden("permitir", { codigo: d.pide.codigo }); if (r) { pintar(r); vistaAjustes(); } };
    if ($("#olvidar-b", caja)) $("#olvidar-b", caja).onclick = async () => { const r = await orden("olvidar"); if (r) { pintar(r); vistaAjustes(); } };
  };
  while (caja.isConnected) {
    try { const d = await api("GET", "/api/puente"); if (caja.isConnected) pintar(d); } catch { /* se reintenta */ }
    await espera(2000);
  }
}

async function verGestor(elegido) {
  let a;
  try { a = await api("GET", "/api/ajustes"); } catch (e) { return aviso(e.message, true); }
  const cual = elegido === undefined ? a.gestor : elegido, g = a.gestores.find((x) => x.id === cual), es = cual === a.gestor;
  const dias = `<div class="dos-col">${P.numero(a, "ds_dias_minimos", "Protección H&R: días mínimos", "Hasta cumplirlo no te deja quitar un torrent y te avisa si se para o se quita. 0 = sin protección.", 365)}
    <label class="campo">O hasta ratio<input type="number" name="ds_ratio_minimo" min="0" max="20" step="0.1" inputmode="decimal" value="${a.ds_ratio_minimo || ""}"><span class="ayuda">Si llega a este ratio, ya puede irse aunque no haya cumplido los días. Vacío = solo los días.</span></label></div>`;
  const datos = es ? { url: a.gestor_url, usuario: a.gestor_usuario } : { url: "", usuario: "" };
  const ds = `${P.texto({ ds_url: a.ds_url || `http://${location.hostname}:5000` }, "ds_url", "Dirección del NAS", "", "Si el contenedor no llega por ahí, se busca otro camino solo.")}
      <div class="dos-col">${P.texto(a, "ds_usuario", "Usuario de DSM", "", "El mismo con el que añades los torrents.")}${P.secreto(a, "ds_contrasena", "Contraseña")}</div>${dias}
      ${P.mas("Verificación en dos pasos y más", `<label class="campo">Código de 6 cifras<input type="text" name="ds_codigo" inputmode="numeric" autocomplete="one-time-code"><span class="ayuda">Solo la primera vez.</span></label>${P.casilla(a, "ds_recargar_solo", "Volver a enlazar solo los torrents parados", "Los atascados o finalizados con su archivo bien. Te avisa.")}${P.casilla(a, "ds_sin_verificar", "Aceptar el certificado propio del NAS", "Solo dentro de tu red.")}`)}`;
  const otro = () => `${P.texto(datos, "url", "Dirección", g.ejemplo, esc(g.ayuda))}<div class="dos-col">${g.usuario ? P.texto(datos, "usuario", "Usuario") : ""}${P.secreto({ contrasena_puesta: es && a.gestor_contrasena_puesta }, "contrasena", "Contraseña")}</div>${dias}
      ${P.mas("Más opciones", `<label class="campo">Carpetas con otro nombre<textarea name="rutas" rows="3" spellcheck="false" placeholder="/downloads = /volume2/Descargas">${esc((es ? a.gestor_rutas : []).map((r) => r.join(" = ")).join("\n"))}</textarea><span class="ayuda">La suya = la de aquí, una por línea. Vacío: se averigua solo.</span></label>${P.casilla({ sin_verificar: es && a.gestor_sin_verificar }, "sin_verificar", "Aceptar un certificado propio", "Solo dentro de tu red.")}`)}`;
  const m = abrirModal(`<header><h2>Gestor de torrents</h2><button class="boton fantasma" data-cerrar aria-label="Cerrar">✕</button></header>
    <form class="cuerpo pila" id="form-g"><label class="campo">¿Con qué descargas?<select name="gestor"><option value="">Ninguno</option>${a.gestores.map((x) => `<option value="${x.id}" ${x.id === cual ? "selected" : ""}>${esc(x.nombre)}</option>`).join("")}</select></label>
      ${!cual ? '<p class="suave">Sin gestor solo se ordenan archivos: no se puede saber si un torrent los usa.</p>' : cual === "ds" ? ds : otro()}</form>
    <footer><button type="button" class="boton" data-cerrar>Cancelar</button><button class="boton primario" form="form-g">${cual ? "Conectar" : "Guardar"}</button></footer>`, "medio");
  const form = $("#form-g", m);
  form.gestor.onchange = () => verGestor(form.gestor.value);
  form.onsubmit = async (e) => {
    e.preventDefault();
    const b = $("footer .primario", m), d = Object.fromEntries(new FormData(form));
    $$("input[type=checkbox]", form).forEach((c) => (d[c.name] = c.checked));
    b.disabled = true; b.textContent = "Conectando…";
    try {
      const r = await api("POST", "/api/gestor", d);
      if (!es) { sessionStorage.setItem("aviso", r.mensaje); return location.reload(); }      // los textos llevan el nombre del gestor
      cerrarModal(); aviso(r.mensaje, !!(r.sin_ver || []).length); cargarResumen().catch(() => {}); vistaAjustes();
    } catch (err) {
      aviso(err.message, true); b.disabled = false; b.textContent = cual ? "Conectar" : "Guardar";
      if (form.ds_codigo && /verificaci/.test(err.message)) { form.ds_codigo.closest("details").open = true; form.ds_codigo.focus(); }
    }
  };
}

async function verTrackers() {
  let a;
  try { a = await api("GET", "/api/ajustes"); } catch (e) { return aviso(e.message, true); }
  const l = a.trackers;
  if (!l.length) return editarTracker();
  const m = abrirModal(`<header><h2>Trackers</h2><button class="boton fantasma" data-cerrar aria-label="Cerrar">✕</button></header>
    <div class="cuerpo pila"><div class="tarjeta">${l.map((t, i) => `<div class="torrent"><div><b>${esc(t.nombre)}</b><small>${esc(t.url.replace("https://", ""))}${t.dias == null ? "" : ` · mínimo ${t.dias} días`}</small></div><button class="boton pequeno" data-tracker-e="${i}">Editar</button></div>`).join("")}</div></div>
    <footer><button class="boton" data-cerrar>Cerrar</button><button class="boton primario" id="nuevo-t">Añadir otro</button></footer>`, "medio");
  $$("[data-tracker-e]", m).forEach((b) => (b.onclick = () => editarTracker(l[+b.dataset.trackerE])));
  $("#nuevo-t", m).onclick = () => editarTracker();
}

function editarTracker(t) {
  const a = t || { nombre: "", url: "", dias: "" };
  const m = abrirModal(`<header><h2>${t ? esc(t.nombre) : "Añadir tracker"}</h2><button class="boton fantasma" data-cerrar aria-label="Cerrar">✕</button></header>
    <form class="cuerpo pila" id="form-t">${P.texto(a, "url", "Dirección", "https://mi-tracker.org")}${P.secreto({ token_puesta: !!t }, "token", "Clave de API", "Está en tu perfil del tracker, en Ajustes.")}
      ${P.mas("Más opciones", `${P.texto(a, "nombre", "Nombre", "El de su dirección")}<div class="dos-col"><label class="campo">H&R: días mínimos<input type="number" name="dias" min="0" max="365" inputmode="numeric" value="${a.dias ?? ""}"><span class="ayuda">Vacío: el general.</span></label><label class="campo">O hasta ratio<input type="number" name="ratio" min="0" max="20" step="0.1" inputmode="decimal" value="${a.ratio ?? ""}"><span class="ayuda">Vacío: el general.</span></label></div>`)}
      <p class="ayuda">Solo para trackers UNIT3D. Lee antes sus normas sobre la API.</p></form>
    <footer>${t ? '<button type="button" class="boton izquierda" id="quitar-tr">Quitar</button>' : ""}<button type="button" class="boton" data-cerrar>Cancelar</button><button class="boton primario" form="form-t">Guardar</button></footer>`, "medio");
  const acabar = async (texto) => { await cargarResumen().catch(() => {}); aviso(texto); vistaAjustes(); verTrackers(); };
  $("#form-t", m).onsubmit = async (e) => {
    e.preventDefault();
    const b = $("footer .primario", m); b.disabled = true; b.textContent = "Comprobando…";
    try { await acabar((await api("POST", "/api/trackers", { ...Object.fromEntries(new FormData(e.target)), id: t && t.id })).mensaje); }
    catch (err) { aviso(err.message, true); b.disabled = false; b.textContent = "Guardar"; }
  };
  if (t) $("#quitar-tr", m).onclick = async () => {
    if (!(await confirmar(`¿Quitar ${t.nombre}?`, "Se borra su clave de aquí. Tus torrents no se tocan.", "Quitar", true))) return;
    try { await api("DELETE", `/api/trackers/${t.id}`, {}); await cargarResumen(); aviso("Quitado."); vistaAjustes(); } catch (err) { aviso(err.message, true); }
  };
}

async function verCopias() {
  let copias;
  try { copias = (await api("GET", "/api/copias")).copias; } catch (e) { return aviso(e.message, true); }
  const cuando = (c) => new Date(c.fecha * 1000).toLocaleString("es-ES", { dateStyle: "medium", timeStyle: "short" });
  const m = abrirModal(`<header><h2>Copias de seguridad</h2><button class="boton fantasma" data-cerrar aria-label="Cerrar">✕</button></header>
    <div class="cuerpo pila">${usa("torrents") ? `<h3 class="grupo">Tus .torrent</h3><div id="copia-torrents">${cargando}</div>` : ""}
      <h3 class="grupo">Ajustes, tareas e historial</h3><p class="suave">Se guarda una por semana y se conservan las 8 últimas. No incluyen tus películas.</p>
      <div class="tarjeta">${copias.map((c) => `<div class="torrent"><div><b>${esc(cuando(c))}</b><small>${tamano(c.tamano)}</small></div><a class="boton fantasma pequeno" href="/api/copias/${esc(c.nombre)}" download>Descargar</a><button class="boton pequeno" data-restaurar="${esc(c.nombre)}">Restaurar</button></div>`).join("") || '<div class="vacio"><p>Aún no hay ninguna.</p></div>'}</div>
      ${P.mas("Restaurar desde un archivo", '<input type="file" id="archivo-copia" accept=".zip">')}
      <p class="suave">Contienen tus claves de Plex, Telegram y Download Station: guárdalas en un sitio seguro.</p></div>
    <footer><button class="boton" data-cerrar>Cerrar</button><button class="boton primario" id="copiar">Hacer una ahora</button></footer>`, "medio");
  if ($("#copia-torrents", m)) pintarRespaldo($("#copia-torrents", m));
  const restaurar = async (datos, que) => {
    if (!(await confirmar("¿Restaurar esta copia?", `${que}\nTus ajustes, tareas e historial pasan a ser los de la copia. Los de ahora se guardan antes en otra copia.\nLa contraseña de esta web no cambia y no se toca ninguna película.`, "Restaurar", true))) return;
    try { await api("POST", "/api/copias/restaurar", datos); aviso("Copia restaurada."); await cargarResumen(); vistaAjustes(); } catch (e) { aviso(e.message, true); }
  };
  $("#copiar", m).onclick = async () => { try { await api("POST", "/api/copias", {}); aviso("Copia guardada."); cerrarModal(); verCopias(); } catch (e) { aviso(e.message, true); } };
  $$("[data-restaurar]", m).forEach((b) => (b.onclick = () => restaurar({ nombre: b.dataset.restaurar }, `La del ${cuando(copias.find((c) => c.nombre === b.dataset.restaurar))}.`)));
  $("#archivo-copia", m).onchange = (e) => {
    const f = e.target.files[0], l = new FileReader();
    if (!f) return;
    if (f.size > 3500000) return aviso("Ese archivo es demasiado grande.", true);
    l.onload = () => restaurar({ archivo: l.result.split(",")[1] || "" }, f.name);
    l.readAsDataURL(f);
  };
}

async function pintarRespaldo(caja) {
  let d;
  try { d = await api("GET", "/api/torrents/copia"); } catch (e) { caja.innerHTML = `<p class="suave">${esc(e.message)}</p>`; return; }
  if (!caja.isConnected) return;
  if (!d.configurado) { caja.innerHTML = '<p class="suave">Conecta Download Station para guardarlos.</p>'; return; }
  if (!d.puede && !d.faltan.length) { caja.innerHTML = '<p class="suave">Download Station no deja copiarlos. Guarda tú los .torrent.</p>'; return; }
  caja.innerHTML = `<p class="suave">${d.guardados} de ${d.total} guardados${d.guardados < d.total ? ". Se van copiando poco a poco" : ""}. Si Download Station perdiera la lista, se vuelven a añadir y siguen compartiendo con los archivos que ya tienes.</p>
    ${d.faltan.length ? `<div class="tarjeta lista-corta"><div class="torrent"><label class="marcar"><input type="checkbox" data-todos="t">Ya no están en Download Station · ${d.faltan.length}</label></div>${d.faltan.map((f, i) => `<div class="torrent"><label class="marcar"><input type="checkbox" data-i="${i}" data-grupo="t"><span><b>${esc(f.titulo)}</b><small>${tamano(f.tamano)} · visto ${new Date(f.visto * 1000).toLocaleDateString("es-ES")}</small></span></label></div>`).join("")}</div>` : ""}
    <div class="fila">${d.faltan.length ? '<button class="boton primario pequeno" id="recuperar-t" disabled></button>' : ""}${d.guardados || d.faltan.length ? '<a class="boton pequeno" href="/api/torrents/copia.zip" download>Descargar todos</a>' : ""}</div><p class="ayuda">Llevan tu clave del tracker: no los compartas.</p>`;
  if (!d.faltan.length) return;
  const marcados = elegibles(caja, $("#recuperar-t", caja), (l) => (l.length ? `Volver a añadir ${l.length}` : "Volver a añadir"));
  $("#recuperar-t", caja).onclick = async () => {
    const claves = marcados().map((i) => d.faltan[i].clave);
    try { const r = await api("POST", "/api/torrents/copia/recuperar", { claves }); cerrarModal(); aviso(`${r.cuantos} en marcha. Míralo en Archivos → Sin vincular.`); } catch (e) { aviso(e.message, true); }
  };
}

async function conectarPlex(m, form) {
  const caja = $(".conectar", m);
  const ventana = window.open("", "_blank");   // antes de esperar, o el navegador la bloquea
  try {
    const c = await api("POST", "/api/plex/conectar", { plex_url: form.plex_url.value });
    if (ventana) { ventana.opener = null; ventana.location = c.url; }
    caja.innerHTML = `<p><b>Esperando a que aceptes en Plex…</b></p><p class="suave">Si no se ha abierto, ${P.enlace(esc(c.url), "pulsa aquí")}.</p><div class="progreso indeterminado"><div></div></div>`;
    for (let i = 0; i < 100 && caja.isConnected; i++) {
      await new Promise((r) => setTimeout(r, 3000));
      const e = await api("POST", "/api/plex/comprobar", { pin: c.pin, codigo: c.codigo });
      if (e.conectado) { cerrarModal(); aviso(`Conectado con ${e.servidor}.`); return vistaAjustes(); }
    }
    if (caja.isConnected) caja.innerHTML = "<p>No ha llegado la respuesta. Cierra y vuelve a intentarlo.</p>";
  } catch (e) { if (ventana) ventana.close(); aviso(e.message, true); }
}

/* ---------- discos ---------- */
async function vistaDiscos(fresco = false) {
  const v = $("#vista");
  if (!fresco) v.innerHTML = `<div class="cabecera"><h1>Discos</h1></div>${cargando}`;
  let d;
  try { d = await api("GET", `/api/discos${fresco ? "?fresco=1" : ""}`); } catch (e) { v.innerHTML = sinNada(esc(e.message)); return; }
  if (estado.vista !== "discos") return;
  v.innerHTML = `<div class="cabecera"><h1>Discos</h1><button class="boton" id="refrescar-d">${icono("reloj")}Actualizar</button></div>
    ${d.problemas.map((p) => `<div class="aviso ambar">${icono("info")}<p>${esc(p.texto)}</p></div>`).join("")}
    <div class="pila">${barrasDisco(d.discos)}
    <section><h3 class="grupo">Hacer sitio</h3><div class="teselas">${["limpiar", "papelera", ...(usa("discos") ? ["repartir"] : [])].map((id) => `<button class="tesela" data-sec="${id}"><b>${SECCIONES[id][0]}</b></button>`).join("")}</div></section></div>`;
  $("#refrescar-d", v).onclick = () => vistaDiscos(true);
  $$("[data-sec]", v).forEach((b) => (b.onclick = () => abrirSeccion(b.dataset.sec)));
}

/* ---------- registro ---------- */
async function vistaRegistro() {
  const v = $("#vista");
  let d;
  try { d = await api("GET", "/api/registro"); } catch { return; }
  if (estado.vista !== "registro") return;
  v.innerHTML = `<div class="cabecera"><div><h1>Registro</h1><p class="suave">Lo último que ha pasado por dentro, por si algo falla.</p></div>
      <button class="boton" id="recargar">Actualizar</button></div>
    <div class="tarjeta registro">${d.lineas.length ? d.lineas.slice().reverse().map((l) => `<div class="${esc(l.nivel)}">${esc(new Date(l.fecha * 1000).toLocaleString("es-ES"))} · ${esc(l.texto)}${l.veces > 1 ? ` <b>×${l.veces}</b>` : ""}</div>`).join("") : '<p class="tenue">Vacío.</p>'}</div>`;
  $("#recargar").onclick = vistaRegistro;
}

/* ---------- arranque ---------- */
async function iniciar() {
  let e;
  try { e = await api("GET", "/api/estado"); } catch (err) { $("#app").innerHTML = `<p class="cargando-pagina">${esc(err.message)}</p>`; return; }
  estado.version = e.version;
  if (!e.sesion) return pintarAcceso(e.configurada);
  pintarMarco();
  const pedida = new URLSearchParams(location.search).get("ir");              // desde los accesos del icono del móvil
  if (pedida) history.replaceState(null, "", "/");
  irA(["torrents", "archivos", "biblioteca", "historial"].includes(pedida) ? pedida : "inicio");
  try { const t = sessionStorage.getItem("aviso"); if (t) { sessionStorage.removeItem("aviso"); aviso(t); } } catch { /* sin almacenamiento */ }
  await cargarResumen().catch(() => {});
  if (estado.resumen && estado.resumen.en_curso) vigilar();
}
iniciar();
