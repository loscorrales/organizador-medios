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
  deshacer: '<path d="M9 14L4 9l5-5"/><path d="M4 9h10a6 6 0 0 1 0 12h-3"/>',
};
const icono = (n) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${ICONOS[n] || ""}</svg>`;

const MODOS = {
  mover: { nombre: "Mover", icono: "mover", texto: "Quita los archivos de Descargas y los coloca en la biblioteca. Los torrents dejan de compartirse." },
  mover_y_enlazar: { nombre: "Mover y dejar acceso directo", icono: "mover", texto: "Como FileBot: el archivo va a la biblioteca y en Descargas queda un acceso directo. Es más delicado: si luego mueves o renombras la película, el torrent deja de compartirse." },
  enlace_duro: { nombre: "Enlace duro", icono: "enlace", texto: "El mismo archivo aparece en los dos sitios sin ocupar el doble. Download Station ve un archivo normal y sigue compartiendo. Solo funciona dentro del mismo disco.", chip: "recomendado si compartes" },
  copiar: { nombre: "Copiar", icono: "copiar", texto: "Deja el original y hace una copia en la biblioteca. Ocupa el doble de espacio." },
  enlace_simbolico: { nombre: "Acceso directo en la biblioteca", icono: "enlace", texto: "La biblioteca apunta a Descargas. Si borras la descarga, desaparece de Plex." },
};
const ESTADOS = {
  listo: ["verde", "Listo"], revisar: ["ambar", "Revisar"], existe: ["gris", "Ya existe"],
  error: ["rojo", "Error"], sin_destino: ["gris", "Sin destino"], hecho: ["verde", "Hecho"], reparado: ["azul", "Reparado"], deshecho: ["gris", "Deshecho"],
};
const DIAS = ["L", "M", "X", "J", "V", "S", "D"];

const FUENTES = { tmdb: "TMDB", tvdb: "TheTVDB", tvmaze: "TVmaze", omdb: "OMDb (IMDb)", anidb: "AniDB", acoustid: "AcoustID (huella de audio)", musicbrainz: "MusicBrainz", etiquetas: "Etiquetas del archivo" };
const DESTINOS = [["destino_peliculas", "Películas"], ["destino_peliculas_4k", "Películas 4K"], ["destino_series", "Series"], ["destino_anime", "Anime"], ["destino_musica", "Música"]];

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
  return cuerpo;
}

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

/* ---------- acceso ---------- */
function pintarAcceso(configurada) {
  clearInterval(estado.sondeo);
  $("#app").innerHTML = `<div class="acceso"><form class="tarjeta" id="form-acceso">
      <img src="/estaticos/icono.svg" alt="">
      <div><h1>${configurada ? "Hola de nuevo" : "Bienvenido"}</h1>
      <p class="suave" style="margin-top:6px">${configurada ? "Escribe la contraseña para entrar." : "Es la primera vez. Elige una contraseña para proteger la web (mínimo 6 caracteres)."}</p></div>
      <label class="campo">Contraseña<input type="password" name="contrasena" autocomplete="${configurada ? "current-password" : "new-password"}" required autofocus></label>
      ${configurada ? "" : '<label class="campo">Repítela<input type="password" name="repetir" autocomplete="new-password" required></label>'}
      <button class="boton primario" type="submit">${configurada ? "Entrar" : "Crear contraseña y entrar"}</button>
    </form></div>`;
  $("#form-acceso").onsubmit = async (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    if (!configurada && f.get("contrasena") !== f.get("repetir")) return aviso("Las contraseñas no coinciden.", true);
    try {
      await api("POST", configurada ? "/api/entrar" : "/api/primera-vez", { contrasena: f.get("contrasena") });
      iniciar();
    } catch (err) { aviso(err.message, true); }
  };
}

/* ---------- marco ---------- */
function pintarMarco() {
  const navs = [["inicio", "Inicio"], ["historial", "Historial"], ["nombres", "Nombres"], ["ajustes", "Ajustes"], ["registro", "Registro"]];
  $("#app").innerHTML = `<div class="marco">
    <aside class="lateral">
      <div class="marca"><img src="/estaticos/icono.svg" alt=""><div>Organizador<small>de medios</small></div></div>
      ${navs.map(([id, t]) => `<button class="nav" data-vista="${id}">${icono(id)}${t}</button>`).join("")}
      <div class="pie"><button class="nav" id="salir">${icono("salir")}Cerrar sesión</button></div>
    </aside>
    <main class="contenido" id="vista"></main></div>`;
  $$("[data-vista]").forEach((b) => (b.onclick = () => irA(b.dataset.vista)));
  $("#salir").onclick = async () => { await api("POST", "/api/salir", {}); pintarAcceso(true); };
}

function irA(vista) {
  estado.vista = vista;
  $$("[data-vista]").forEach((b) => b.classList.toggle("activa", b.dataset.vista === vista));
  ({ inicio: vistaInicio, historial: vistaHistorial, nombres: vistaNombres, ajustes: vistaAjustes, registro: vistaRegistro }[vista])();
}

/* ---------- inicio ---------- */
async function cargarResumen() {
  estado.resumen = await api("GET", "/api/resumen");
  return estado.resumen;
}

async function vistaInicio() {
  const v = $("#vista");
  if (!estado.resumen) v.innerHTML = '<p class="suave">Cargando…</p>';
  try { await cargarResumen(); } catch (e) { return; }
  if (estado.vista !== "inicio") return;
  const r = estado.resumen;
  v.innerHTML = `
    <div class="cabecera"><div><h1>Tus tareas</h1><p class="suave">Cada tarea vigila una carpeta de descargas y ordena lo que encuentra.</p></div>
      <button class="boton primario" id="nueva">${icono("mas")}Nueva tarea</button></div>
    <div class="pila">
      ${r.avisos.map((a) => `<div class="aviso ambar">${icono("info")}<p>${esc(a)}</p></div>`).join("")}
      <div id="en-curso"></div>
      ${r.tareas.length ? `<div class="rejilla dos">${r.tareas.map(tarjetaTarea).join("")}</div>` : ""}
      <div class="tarjeta"><div class="fila entre" style="padding:16px 18px 6px"><h2>Últimos movimientos</h2>
        <button class="boton fantasma pequeno" id="ver-historial">Ver todo</button></div>
        ${r.recientes.length ? `<div class="lista">${r.recientes.map(filaOperacion).join("")}</div>`
          : `<div class="vacio">${icono("peli")}<p>Todavía no se ha ordenado nada.</p></div>`}
      </div>
    </div>`;
  pintarEnCurso();
  $("#nueva").onclick = () => editarTarea();
  $("#ver-historial").onclick = () => irA("historial");
  $$("[data-editar]").forEach((b) => (b.onclick = () => editarTarea(r.tareas.find((t) => t.id === b.dataset.editar))));
  $$("[data-previa]").forEach((b) => (b.onclick = () => vistaPrevia(r.tareas.find((t) => t.id === b.dataset.previa))));
  $$("[data-ejecutar]").forEach((b) => (b.onclick = () => ejecutar(r.tareas.find((t) => t.id === b.dataset.ejecutar))));
  activarDeshacer(v, vistaInicio);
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
    nombre: "Descargas", activa: true, origen: "", destino_peliculas: "", destino_peliculas_4k: "", destino_series: "", destino_anime: "", destino_musica: "", solo_anime: false, descargar_subtitulos: false,
    modo: "enlace_duro", si_no_enlace: "mover_y_enlazar", programacion: { tipo: "intervalo", hora: "03:00", cada: 15, unidad: "minutos", dias: [] },
    espera_minutos: 10, tamano_minimo_mb: 50, solo_seguros: true, si_existe: "saltar", limpiar_restos: true, notificar: true, actualizar_plex: true,
  });
  const p = t.programacion;
  const campoCarpeta = (id, titulo, ayuda, opcional) => `<label class="campo">${titulo}${opcional ? ' <span class="ayuda">(opcional)</span>' : ""}
      <div class="con-boton"><input type="text" name="${id}" value="${esc(t[id])}" placeholder="/volume5/Disco5/…">
      <button type="button" class="boton" data-elegir="${id}">${icono("carpeta")}Elegir</button></div>
      ${ayuda ? `<span class="ayuda">${ayuda}</span>` : ""}</label>`;
  const interruptor = (id, titulo, ayuda) => `<label class="interruptor"><input type="checkbox" name="${id}" ${t[id] ? "checked" : ""}>
      <span>${titulo}${ayuda ? `<span class="ayuda">${ayuda}</span>` : ""}</span></label>`;

  const m = abrirModal(`<header><div><h2>${nueva ? "Nueva tarea" : "Editar tarea"}</h2>
      <p class="suave">Di de dónde coger los archivos, a dónde llevarlos y cuándo.</p></div>
      <button class="boton fantasma" data-cerrar aria-label="Cerrar">✕</button></header>
    <form class="cuerpo" id="form-tarea">
      <div class="seccion-form"><label class="campo">Nombre de la tarea<input type="text" name="nombre" value="${esc(t.nombre)}" required></label>
        ${interruptor("activa", "Tarea activa", "Si la pausas, no se ejecuta sola.")}</div>
      <div class="seccion-form"><h3><span class="paso">1</span>¿Dónde están las descargas?</h3>
        ${campoCarpeta("origen", "Carpeta de origen", "Se revisan también sus subcarpetas.")}
        ${interruptor("solo_anime", "En esta carpeta solo hay anime", "Entiende «Título - 12» como el episodio 12. Sin marcarlo, el anime se reconoce por «[Grupo] Título - 12».")}</div>
      <div class="seccion-form"><h3><span class="paso">2</span>¿A dónde van?</h3>
        ${campoCarpeta("destino_peliculas", "Películas", "", true)}
        ${campoCarpeta("destino_peliculas_4k", "Películas 4K", "Si lo dejas vacío, las 4K van con las demás películas.", true)}
        ${campoCarpeta("destino_series", "Series", "", true)}
        ${campoCarpeta("destino_anime", "Anime", "Si lo dejas vacío, el anime va con las series.", true)}
        ${campoCarpeta("destino_musica", "Música", "Si lo dejas vacío, se ignoran los archivos de audio.", true)}</div>
      <div class="seccion-form"><h3><span class="paso">3</span>¿Qué hacer con los archivos?</h3>
        <div class="opciones">${Object.entries(MODOS).map(([id, mo]) => `<label class="opcion ${t.modo === id ? "elegida" : ""}">
          <input type="radio" name="modo" value="${id}" ${t.modo === id ? "checked" : ""}>
          <div><b>${esc(mo.nombre)}${mo.chip ? `<span class="chip azul">${esc(mo.chip)}</span>` : ""}</b><span>${esc(mo.texto)}</span></div></label>`).join("")}</div>
        <div id="extra-enlace"><label class="campo">Si el enlace duro no es posible<select name="si_no_enlace">
          ${[["mover_y_enlazar", "Mover y dejar acceso directo"], ["copiar", "Copiar (ocupa el doble)"], ["error", "No hacer nada y avisar"]].map(([v, n]) => `<option value="${v}" ${t.si_no_enlace === v ? "selected" : ""}>${n}</option>`).join("")}</select>
          <span class="ayuda">Pasa cuando Descargas y la biblioteca están en discos o carpetas compartidas distintas.</span></label></div>
        <div id="extra-mover">${interruptor("limpiar_restos", "Borrar los restos de la descarga", "Archivos .nfo, .txt, imágenes y muestras que quedan en la carpeta, y la carpeta si queda vacía.")}</div>
      </div>
      <div class="seccion-form"><h3><span class="paso">4</span>¿Cuándo?</h3>
        <div class="opciones">
          <label class="opcion ${p.tipo === "manual" ? "elegida" : ""}"><input type="radio" name="tipo" value="manual" ${p.tipo === "manual" ? "checked" : ""}>
            <div><b>Solo cuando yo lo pida</b><span>Con el botón «Ejecutar ahora».</span></div></label>
          <label class="opcion ${p.tipo === "intervalo" ? "elegida" : ""}"><input type="radio" name="tipo" value="intervalo" ${p.tipo === "intervalo" ? "checked" : ""}>
            <div><b>Vigilar la carpeta</b><span>Revisa cada cierto tiempo y ordena lo que haya terminado de descargarse.</span>
            <div class="fila" style="margin-top:8px">Cada <input type="number" name="cada" min="1" value="${esc(p.cada)}">
              <select name="unidad" style="width:auto"><option value="minutos" ${p.unidad !== "horas" ? "selected" : ""}>minutos</option><option value="horas" ${p.unidad === "horas" ? "selected" : ""}>horas</option></select></div></div></label>
          <label class="opcion ${p.tipo === "diaria" ? "elegida" : ""}"><input type="radio" name="tipo" value="diaria" ${p.tipo === "diaria" ? "checked" : ""}>
            <div><b>A una hora fija</b><span>Por ejemplo, de madrugada. Sin días marcados, todos los días.</span>
            <div class="fila" style="margin-top:8px">A las <input type="time" name="hora" value="${esc(p.hora)}" style="width:auto">
              <div class="dias">${DIAS.map((d, i) => `<button type="button" data-dia="${i}" class="${(p.dias || []).includes(i) ? "si" : ""}">${d}</button>`).join("")}</div></div></div></label>
        </div></div>
      <div class="seccion-form"><h3><span class="paso">5</span>Detalles</h3>
        ${interruptor("solo_seguros", "Ordenar solo lo identificado con seguridad", "Lo dudoso se queda en Descargas para que lo revises con «Ver qué haría».")}
        <div class="dos-col">
          <label class="campo">Esperar tras la descarga<span class="fila"><input type="number" name="espera_minutos" min="0" value="${esc(t.espera_minutos)}"> minutos</span>
            <span class="ayuda">Evita tocar archivos que aún se están escribiendo.</span></label>
          <label class="campo">Ignorar archivos menores de<span class="fila"><input type="number" name="tamano_minimo_mb" min="0" value="${esc(t.tamano_minimo_mb)}"> MB</span>
            <span class="ayuda">Para saltarse muestras y anuncios.</span></label>
        </div>
        <label class="campo">Si ya existe en la biblioteca<select name="si_existe">
          <option value="saltar" ${t.si_existe !== "renombrar" ? "selected" : ""}>Dejarlo en Descargas y avisar</option>
          <option value="renombrar" ${t.si_existe === "renombrar" ? "selected" : ""}>Guardar las dos versiones, «(2)»</option></select></label>
        ${interruptor("descargar_subtitulos", "Descargar los subtítulos que falten", "De OpenSubtitles, en los idiomas de Ajustes.")}
        ${interruptor("notificar", "Avisarme por Telegram", "Cuando se ordene algo o haya algo que revisar.")}
        ${interruptor("actualizar_plex", "Actualizar Plex al terminar")}
      </div>
    </form>
    <footer>${nueva ? "" : '<button class="boton peligro izquierda" id="borrar">Borrar tarea</button>'}
      <button class="boton" data-cerrar>Cancelar</button><button class="boton primario" id="guardar">Guardar</button></footer>`, "");
  $$("[data-cerrar]", m).forEach((b) => (b.onclick = cerrarModal));
  const form = $("#form-tarea", m);
  const refrescar = () => {
    $$(".opcion", form).forEach((o) => o.classList.toggle("elegida", $("input[type=radio]", o).checked));
    const modo = form.modo.value;
    $("#extra-enlace", form).style.display = modo === "enlace_duro" ? "" : "none";
    $("#extra-mover", form).style.display = modo === "mover" ? "" : "none";
  };
  form.addEventListener("change", refrescar);
  refrescar();
  $$("[data-dia]", form).forEach((b) => (b.onclick = () => { b.classList.toggle("si"); form.querySelector("[value=diaria]").checked = true; refrescar(); }));
  $$("[data-elegir]", form).forEach((b) => (b.onclick = () => elegirCarpeta(form[b.dataset.elegir].value, (ruta) => { form[b.dataset.elegir].value = ruta; })));
  $("#guardar", m).onclick = async () => {
    const datos = {
      ...t, nombre: form.nombre.value.trim(), activa: form.activa.checked, origen: form.origen.value.trim(),
      destino_peliculas: form.destino_peliculas.value.trim(), destino_peliculas_4k: form.destino_peliculas_4k.value.trim(),
      destino_series: form.destino_series.value.trim(), destino_anime: form.destino_anime.value.trim(),
      destino_musica: form.destino_musica.value.trim(), solo_anime: form.solo_anime.checked,
      descargar_subtitulos: form.descargar_subtitulos.checked, modo: form.modo.value, si_no_enlace: form.si_no_enlace.value,
      limpiar_restos: form.limpiar_restos.checked, solo_seguros: form.solo_seguros.checked, si_existe: form.si_existe.value,
      notificar: form.notificar.checked, actualizar_plex: form.actualizar_plex.checked,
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

function elegirCarpeta(inicial, alElegir) {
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
    try { datos = await api("GET", "/api/carpetas?ruta=" + encodeURIComponent(ruta || "")); }
    catch (e) { if (ruta) return pintar(""); return aviso(e.message, true); }
    contenedor.innerHTML = `<div class="modal estrecho"><header><div><h2>Elegir carpeta</h2><p class="tenue"><code>${esc(datos.ruta || "Discos")}</code></p></div>
      <button class="boton fantasma" data-x>✕</button></header>
      <div class="cuerpo pila"><div class="carpetas">
        ${datos.ruta ? `<button data-ir="${esc(datos.padre)}">⬑ Subir</button>` : ""}
        ${datos.carpetas.map((c) => `<button data-ir="${esc(c.ruta)}">${icono("carpeta")}${esc(c.nombre)}</button>`).join("") || '<p class="tenue" style="padding:12px 14px">Sin subcarpetas</p>'}
      </div>
      ${datos.ruta ? `<div class="con-boton"><input type="text" placeholder="Nueva carpeta aquí" data-nueva><button class="boton" data-crear>Crear</button></div>` : ""}</div>
      <footer><button class="boton" data-x>Cancelar</button><button class="boton primario" data-usar ${datos.ruta ? "" : "disabled"}>Usar esta carpeta</button></footer></div>`;
    $$("[data-x]", contenedor).forEach((b) => (b.onclick = cerrar));
    $$("[data-ir]", contenedor).forEach((b) => (b.onclick = () => pintar(b.dataset.ir)));
    $("[data-usar]", contenedor).onclick = () => { alElegir(datos.ruta); cerrar(); };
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
  const poster = c.poster ? `<img class="poster" src="${esc(c.poster)}" alt="" loading="lazy">` : `<div class="poster">${icono(a.tipo === "musica" ? "musica" : "peli")}</div>`;
  const clase = a.tipo === "musica" ? "Canción" : a.tipo === "serie" ? (a.anime ? "Anime" : "Serie") : "Película";
  const destino = i.destino ? esc(relativa(i.destino, bases)) : "—";
  const conf = c.confianza != null && i.estado !== "existe" ? `<span class="tenue">${c.confianza} % seguro</span>` : "";
  return `<div class="item ${i.destino && i.estado !== "existe" ? "" : "apagado"}">
    <input type="checkbox" data-marcar="${i.id}" ${i.marcado ? "checked" : ""} ${i.destino && i.estado !== "existe" ? "" : "disabled"} aria-label="Incluir">
    ${poster}
    <div><div class="antes">${esc(i.carpeta ? i.carpeta + "/" : "")}${esc(i.nombre)} · ${tamano(i.tamano)}</div>
      <div class="despues">${destino}</div>
      <div class="tenue">${clase}${a.resolucion ? " · " + esc(a.resolucion) : ""}${c.fuente ? " · " + esc(FUENTES[c.fuente] || c.fuente) : ""}</div>
      ${i.motivo ? `<div class="motivo">${esc(i.motivo)}</div>` : ""}</div>
    <div class="lado">${chipEstado(i.estado)}${conf}<button class="boton pequeno" data-corregir="${i.id}">Corregir</button></div>
  </div>`;
}

function corregirMusica(t, item, alTerminar) {
  const c = item.coincidencia || {};
  const capa = document.createElement("div");
  capa.className = "fondo-modal"; capa.style.zIndex = 30;
  document.body.append(capa);
  const cerrar = () => capa.remove();
  const campo = (id, titulo, valor, tipo = "text") => `<label class="campo">${titulo}<input type="${tipo}" name="${id}" value="${esc(valor)}"></label>`;
  capa.innerHTML = `<form class="modal"><header><div><h2>Corregir canción</h2><p class="tenue">${esc(item.nombre)}</p></div><button type="button" class="boton fantasma" data-x>✕</button></header>
    <div class="cuerpo pila">${campo("titulo", "Canción", c.cancion)}${campo("artista", "Artista", c.artista)}${campo("album", "Álbum", c.album)}
      <div class="fila">${campo("pista", "Pista", c.pista, "number")}${campo("anio", "Año", c.anio, "number")}</div></div>
    <footer><button type="button" class="boton" data-x>Cancelar</button><button class="boton primario">Usar estos datos</button></footer></form>`;
  $$("[data-x]", capa).forEach((b) => (b.onclick = cerrar));
  $("form", capa).onsubmit = async (e) => {
    e.preventDefault();
    try {
      const nuevo = await api("POST", `/api/tareas/${t.id}/recalcular`, { origen: item.origen, forzar: Object.fromEntries(new FormData(e.target)) });
      cerrar(); alTerminar(nuevo);
    } catch (err) { aviso(err.message, true); }
  };
}

function corregir(t, item, alTerminar) {
  const a = item.analisis;
  if (a.tipo === "musica") return corregirMusica(t, item, alTerminar);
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
          const nuevo = await api("POST", `/api/tareas/${t.id}/recalcular`, { origen: item.origen,
            forzar: { tipo: tipo(), id: b.dataset.id, fuente: $("#fuente", capa).value, temporada: +$("#temp", capa).value, episodio: +$("#epi", capa).value } });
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
      <div class="ruta">${esc(o.destino || o.origen)}</div>
      <div class="tenue">${esc(fecha(o.fecha))} · ${esc(m.nombre)}${o.tarea ? " · " + esc(o.tarea) : ""}${o.mensaje ? " · " + esc(o.mensaje) : ""}</div></div>
    <div class="fila">${chipEstado(o.estado)}${o.estado === "hecho" && o.tipo !== "musica" ? `<button class="boton pequeno" data-subtitulos="${o.id}" title="Buscar en OpenSubtitles">${icono("subtitulos")}Subtítulos</button>` : ""}${o.estado === "hecho" ? `<button class="boton pequeno" data-deshacer="${o.id}" title="Deshacer">${icono("deshacer")}Deshacer</button>` : ""}</div></div>`;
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

async function vistaHistorial(texto = "") {
  const v = $("#vista");
  let datos;
  try { datos = await api("GET", "/api/historial?texto=" + encodeURIComponent(texto)); } catch { return; }
  if (estado.vista !== "historial") return;
  v.innerHTML = `<div class="cabecera"><div><h1>Historial</h1><p class="suave">Todo lo que se ha ordenado. Puedes deshacer cualquier movimiento.</p></div>
      <div class="fila"><button class="boton" id="revisar-enlaces">${icono("enlace")}Revisar torrents</button>
      <input type="search" class="busqueda" id="buscar-h" placeholder="Buscar título o ruta…" value="${esc(texto)}"></div></div>
    <div class="tarjeta">${datos.operaciones.length ? `<div class="lista">${datos.operaciones.map(filaOperacion).join("")}</div>`
      : `<div class="vacio">${icono("historial")}<p>${texto ? "Nada coincide con la búsqueda." : "Aún no hay movimientos."}</p></div>`}</div>`;
  let espera;
  const caja = $("#buscar-h");
  caja.oninput = () => { clearTimeout(espera); espera = setTimeout(() => vistaHistorial(caja.value).then(() => { const n = $("#buscar-h"); n.focus(); n.setSelectionRange(n.value.length, n.value.length); }), 350); };
  activarDeshacer(v, () => vistaHistorial(texto));
  $("#revisar-enlaces").onclick = revisarEnlaces;
}

async function revisarEnlaces() {
  const m = abrirModal(`<header><div><h2>Revisar torrents</h2><p class="suave">Comprueba que cada archivo sigue en Descargas, para que Download Station pueda compartirlo.</p></div>
    <button class="boton fantasma" data-cerrar aria-label="Cerrar">✕</button></header><div class="cuerpo pila" id="enlaces"><p class="suave">Revisando…</p></div>
    <footer><button class="boton" data-cerrar>Cerrar</button><button class="boton primario" id="reparar" disabled>Reparar</button></footer>`, "");
  $$("[data-cerrar]", m).forEach((b) => (b.onclick = cerrarModal));
  const caja = $("#enlaces", m), boton = $("#reparar", m);
  const NOMBRES = { roto: ["rojo", "Enlace roto"], falta: ["ambar", "No está en Descargas"], acceso_directo: ["gris", "Acceso directo"] };
  const ACCIONES = { enlace_duro: "Se pondrá un enlace duro a", acceso_directo: "Se pondrá un acceso directo a" };
  let problemas;
  try { problemas = (await api("GET", "/api/enlaces")).problemas; }
  catch (e) { caja.innerHTML = `<p class="motivo">${esc(e.message)}</p>`; return; }
  if (!problemas.length) { caja.innerHTML = `<p>Todo en orden: no hay enlaces rotos ni accesos directos que convenga cambiar.</p>`; return; }
  const cuenta = (e) => problemas.filter((p) => p.estado === e).length;
  caja.innerHTML = `<p class="suave">${cuenta("roto")} rotos · ${cuenta("falta")} que no están · ${cuenta("acceso_directo")} accesos directos que pueden pasar a enlace duro.
      No se mueve ni se borra ningún vídeo. Los que no están salen sin marcar por si los quitaste tú.</p>
    <div class="lista">${problemas.map((p, i) => `<label class="elemento enlace-fila"><input type="checkbox" data-i="${i}" ${p.accion && p.estado !== "falta" ? "checked" : ""} ${p.accion ? "" : "disabled"}>
      <div><b>${esc(p.origen)}</b><div class="suave">${p.accion ? `${ACCIONES[p.accion]} ${esc(p.destino)}` : esc(p.motivo)}</div></div>
      <span class="chip ${NOMBRES[p.estado][0]}">${NOMBRES[p.estado][1]}</span></label>`).join("")}</div>`;
  const marcados = () => $$("[data-i]:checked", caja).map((c) => problemas[+c.dataset.i].origen);
  const contar = () => { const n = marcados().length; boton.disabled = !n; boton.textContent = n ? `Reparar ${n}` : "Reparar"; };
  caja.onchange = contar; contar();
  boton.onclick = async () => {
    const origenes = marcados();
    boton.disabled = true; boton.textContent = "Reparando…";
    try {
      const r = await api("POST", "/api/enlaces/reparar", { origenes });
      caja.innerHTML = `<p><b>${r.hechos} reparado${r.hechos === 1 ? "" : "s"}.</b></p>${r.errores.map((e) => `<p class="motivo">${esc(e)}</p>`).join("")}
        <p class="suave">Ahora, en Download Station, selecciona los torrents parados o con error y pulsa «Reanudar». Comprobará los archivos y volverá a compartir.</p>`;
      boton.remove(); vistaHistorial();
    } catch (e) { aviso(e.message, true); contar(); }
  };
}

/* ---------- nombres ---------- */
async function vistaNombres() {
  const v = $("#vista");
  let a, info;
  try { [a, info] = await Promise.all([api("GET", "/api/ajustes"), api("GET", "/api/formatos")]); } catch { return; }
  if (estado.vista !== "nombres") return;
  const tipos = [["pelicula", "Películas"], ["serie", "Series"], ["anime", "Anime"], ["musica", "Música"]];
  v.innerHTML = `<div class="cabecera"><div><h1>Nombres</h1><p class="suave">Elige cómo se llaman las carpetas y los archivos. Lo ya ordenado no cambia.</p></div></div>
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
async function vistaAjustes() {
  const v = $("#vista");
  let a;
  try { a = await api("GET", "/api/ajustes"); } catch { return; }
  if (estado.vista !== "ajustes") return;
  const borrados = new Set();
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
  v.innerHTML = `<div class="cabecera"><div><h1>Ajustes</h1><p class="suave">Fuentes de datos, subtítulos y avisos. Solo TMDB es recomendable; lo demás es opcional.</p></div></div>
    <form id="form-ajustes" class="pila">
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
          <div class="fila"><button type="button" class="boton" data-probar="acoustid">Probar AcoustID</button><button type="button" class="boton" data-probar="musicbrainz">Probar MusicBrainz</button></div>`)}</div>
      <div class="tarjeta relleno pila"><h2>Subtítulos (OpenSubtitles)</h2>
        <p class="suave">Crea una clave en ${enlace("https://www.opensubtitles.com/es/consumers", "opensubtitles.com → API consumers")}. Con tu usuario tendrás más descargas al día. Se activan en cada tarea, y también puedes pedirlos desde el historial.</p>
        ${secreto("opensubtitles_clave", "Clave de API")}
        <div class="dos-col">${texto("opensubtitles_usuario", "Usuario (opcional)")}${secreto("opensubtitles_contrasena", "Contraseña (opcional)")}</div>
        ${texto("subtitulos_idiomas", "Idiomas", "Códigos separados por comas: «es,en».", "es")}
        ${casilla("subtitulos_solo_exactos", "Solo subtítulos hechos para ese mismo archivo", "Se comprueba con el hash del vídeo, así van sincronizados. Si lo quitas, se aceptan otros del mismo título que pueden ir desfasados.")}
        ${probar("opensubtitles")}</div>
      <div class="tarjeta relleno pila"><h2>Telegram (avisos)</h2>
        <p class="suave">Puedes usar el mismo bot que el de descargas. El chat es tu número de usuario (te lo da @userinfobot).</p>
        <div class="dos-col">${secreto("telegram_token", "Token del bot")}${texto("telegram_chat", "Chat", "", "123456789")}</div>
        ${probar("telegram", "Enviar mensaje de prueba")}</div>
      <div class="tarjeta relleno pila"><h2>Plex</h2>
        <p class="suave">Para que la biblioteca se actualice sola. El token aparece en Plex → cualquier título → «⋯» → Obtener información → Ver XML (al final de la dirección, <code>X-Plex-Token=…</code>).</p>
        <div class="dos-col">${texto("plex_url", "Dirección", "", "http://192.168.1.99:32400")}${secreto("plex_token", "Token de Plex")}</div>
        ${probar("plex")}</div>
      <div class="fila"><button class="boton primario" type="submit">Guardar ajustes</button></div>
    </form>
    <form id="form-clave" class="tarjeta relleno pila" style="margin-top:16px"><h2>Contraseña de la web</h2>
      <div class="dos-col"><label class="campo">Actual<input type="password" name="actual" autocomplete="current-password" required></label>
        <label class="campo">Nueva<input type="password" name="nueva" autocomplete="new-password" required minlength="6"></label></div>
      <div class="fila"><button class="boton" type="submit">Cambiar contraseña</button></div></form>`;
  const form = $("#form-ajustes");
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
    try { await api("PUT", "/api/ajustes", datos); aviso("Ajustes guardados."); vistaAjustes(); }
    catch (err) { aviso(err.message, true); }
  };
  $$("[data-probar]", form).forEach((b) => (b.onclick = async () => {
    b.disabled = true;
    try { const r = await api("POST", `/api/probar/${b.dataset.probar}`, valores()); aviso(r.mensaje); }
    catch (e) { aviso(e.message, true); }
    b.disabled = false;
  }));
  $("#form-clave").onsubmit = async (e) => {
    e.preventDefault();
    const f = e.target;
    try { await api("POST", "/api/ajustes/contrasena", { actual: f.actual.value, nueva: f.nueva.value }); f.reset(); aviso("Contraseña cambiada."); }
    catch (err) { aviso(err.message, true); }
  };
}

/* ---------- registro ---------- */
async function vistaRegistro() {
  const v = $("#vista");
  let d;
  try { d = await api("GET", "/api/registro"); } catch { return; }
  if (estado.vista !== "registro") return;
  v.innerHTML = `<div class="cabecera"><div><h1>Registro</h1><p class="suave">Lo último que ha pasado por dentro, por si algo falla.</p></div>
      <button class="boton" id="recargar">Actualizar</button></div>
    <div class="tarjeta registro">${d.lineas.length ? d.lineas.slice().reverse().map((l) => `<div class="${esc(l.nivel)}">${esc(new Date(l.fecha * 1000).toLocaleString("es-ES"))} · ${esc(l.texto)}</div>`).join("") : '<p class="tenue">Vacío.</p>'}</div>`;
  $("#recargar").onclick = vistaRegistro;
}

/* ---------- arranque ---------- */
async function iniciar() {
  let e;
  try { e = await api("GET", "/api/estado"); } catch (err) { $("#app").innerHTML = `<p class="cargando-pagina">${esc(err.message)}</p>`; return; }
  if (!e.sesion) return pintarAcceso(e.configurada);
  pintarMarco();
  irA("inicio");
  await cargarResumen().catch(() => {});
  if (estado.resumen && estado.resumen.en_curso) vigilar();
}
iniciar();
