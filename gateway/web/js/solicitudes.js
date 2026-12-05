// Sección Solicitudes -> servicio de solicitudes (/solicitudes)
//   POST  /solicitudes                  registrar (se evalúa al instante)
//   GET   /solicitudes?filtros          listar
//   GET   /solicitudes/{id}             ver detalle (unidades asignadas)
//   POST  /solicitudes/{id}/reevaluar   volver a evaluar una Pendiente
//   PATCH /solicitudes/{id}/cancelar    cancelar una Pendiente (RN-12)

const MSG_SOLICITUDES = "msg-solicitudes";
const ESTADOS_SOLICITUD = ["Pendiente", "Aprobada", "Rechazada", "Cancelada"];

// Estado elegido en las pestañas ("" = todas) y solicitud abierta a la derecha
let estadoSolicitudes = "";
let solicitudActual = null;


// Texto corto con el resultado de una solicitud
function resumenSolicitud(s) {
  let texto = "Solicitud " + s.id_solicitud + ": " + s.estado + ".";
  if (s.motivo_rechazo) {
    texto += " Motivo: " + s.motivo_rechazo;
  }
  if (s.detalles && s.detalles.length > 0) {
    texto += " Asignado: " + s.detalles
      .map(d => d.cantidad_asignada + " de " + d.tipo_sanguineo_asignado).join(", ") + ".";
  }
  return texto;
}


// Panel derecho: formulario nuevo, detalle o nada seleccionado
function abrirNuevaSolicitud() {
  solicitudActual = null;
  mostrar("panel-nueva-solicitud", true);
  mostrar("panel-solicitud", false);
  mostrar("panel-solicitud-vacio", false);
  marcarFilaSolicitud();
  irAlPanel("panel-nueva-solicitud");
}

function cerrarNuevaSolicitud() {
  mostrar("panel-nueva-solicitud", false);
  mostrar("panel-solicitud-vacio", solicitudActual === null);
  mostrar("panel-solicitud", solicitudActual !== null);
}


// Registrar solicitud
async function registrarSolicitud(evento) {
  evento.preventDefault();
  const datos = leerFormulario(evento.target);
  datos.cantidad_unidades = Number(datos.cantidad_unidades);
  try {
    const solicitud = await llamarApi("POST", "/solicitudes", datos);
    const tipo = solicitud.estado === "Rechazada" ? "error" : "exito";
    mostrarMensaje(MSG_SOLICITUDES, resumenSolicitud(solicitud), tipo);
    evento.target.reset();
    await buscarSolicitudes();
    mostrarSolicitud(solicitud);
  } catch (error) {
    mostrarMensaje(MSG_SOLICITUDES, error.message, "error");
  }
}


// Pestañas por estado
function elegirEstadoSolicitudes(estado) {
  estadoSolicitudes = estado;
  document.querySelectorAll("#pestanas-solicitudes button").forEach(boton => {
    boton.classList.toggle("activo", boton.dataset.estado === estado);
  });
  buscarSolicitudes();
}


// Cuántas solicitudes hay en cada estado (tarjetas de arriba)
async function cargarResumenSolicitudes() {
  const caja = document.getElementById("resumen-solicitudes");
  const todas = await intentarApi("GET", "/solicitudes?limit=1000");
  if (todas === null) {
    caja.innerHTML = "";
    return;
  }
  caja.innerHTML = ESTADOS_SOLICITUD.map(estado => `
    <div class="indicador">
      <span class="indicador-titulo">${pildora(estado)}</span>
      <span class="indicador-valor">${todas.filter(s => s.estado === estado).length}</span>
    </div>`).join("");
}


// Listar solicitudes
// Si se cambia de pestaña rápido, salen dos búsquedas a la vez. Cada
// búsqueda lleva un número y solo se muestra la respuesta de la última.
let ultimaBusquedaSolicitudes = 0;

async function buscarSolicitudes(evento) {
  if (evento) {
    evento.preventDefault();
  }
  const numero = ++ultimaBusquedaSolicitudes;
  cargarResumenSolicitudes();
  const filtros = leerFormulario(document.getElementById("form-buscar-solicitudes"));
  filtros.estado = estadoSolicitudes;
  filtros.limit = 1000;
  const cuerpo = document.getElementById("tabla-solicitudes");
  try {
    const solicitudes = await llamarApi("GET", "/solicitudes" + armarConsulta(filtros));
    if (numero !== ultimaBusquedaSolicitudes) {
      return;                              // llegó tarde: ya hay una búsqueda más nueva
    }
    if (solicitudes.length === 0) {
      cuerpo.innerHTML = '<tr><td colspan="5" class="vacio">No hay solicitudes con esos filtros.</td></tr>';
      return;
    }
    cuerpo.innerHTML = solicitudes.map(s => `
      <tr class="clic" data-id="${s.id_solicitud}" tabindex="0"
          onclick="verSolicitud(${s.id_solicitud})"
          onkeydown="if (event.key === 'Enter') verSolicitud(${s.id_solicitud})">
        <td>
          <b>${escapar(s.nombre_receptor)}</b>
          <div class="pequeno-gris">#${s.id_solicitud} · ${escapar(s.solicitante)} · ${fechaCorta(s.fecha_solicitud)}</div>
        </td>
        <td><span class="tipo-chip">${escapar(s.tipo_sanguineo_receptor)}</span></td>
        <td><b>${s.cantidad_unidades}</b></td>
        <td>${s.prioridad === "Urgente" ? pildora("Urgente", "critico") : '<span class="debil">Normal</span>'}</td>
        <td>${pildora(s.estado)}</td>
      </tr>`).join("");
    marcarFilaSolicitud();
  } catch (error) {
    if (servicioCaido(error)) {
      cuerpo.innerHTML = `<tr><td colspan="5">${bloqueServicioCaido("solicitudes", "buscarSolicitudes()")}</td></tr>`;
    } else {
      mostrarMensaje(MSG_SOLICITUDES, error.message, "error");
    }
  }
}

function marcarFilaSolicitud() {
  document.querySelectorAll("#tabla-solicitudes tr").forEach(fila => {
    const elegida = solicitudActual !== null && Number(fila.dataset.id) === solicitudActual.id_solicitud;
    fila.classList.toggle("elegida", elegida);
  });
}


// Detalle de una solicitud en el panel derecho
async function verSolicitud(id) {
  try {
    mostrarSolicitud(await llamarApi("GET", "/solicitudes/" + id));
  } catch (error) {
    mostrarMensaje(MSG_SOLICITUDES, error.message, "error");
  }
}

function mostrarSolicitud(s) {
  solicitudActual = s;

  // Explicación según el estado, con los datos que devuelve la API
  let recuadro = "";
  if (s.estado === "Aprobada") {
    const asignado = s.detalles.map(d => d.cantidad_asignada + " de " + d.tipo_sanguineo_asignado).join(", ");
    recuadro = `<div class="recuadro ok"><b>Unidades asignadas:</b> ${escapar(asignado)}</div>`;
  } else if (s.estado === "Rechazada") {
    recuadro = `<div class="recuadro critico"><b>Motivo:</b> ${escapar(s.motivo_rechazo)}</div>`;
  } else if (s.estado === "Pendiente") {
    recuadro = `<div class="recuadro aviso">El inventario no respondió al evaluarla. Puede reevaluarla cuando el servicio vuelva o cancelarla.</div>`;
  } else if (s.estado === "Cancelada") {
    recuadro = `<div class="recuadro neutro">La solicitud fue cancelada.</div>`;
  }

  // RN-12: solo las pendientes se pueden reevaluar o cancelar
  let botones = "";
  if (s.estado === "Pendiente") {
    botones = `
      <div class="botones">
        <button class="secundario" onclick="cancelarSolicitud(${s.id_solicitud})">Cancelar solicitud</button>
        <button onclick="reevaluarSolicitud(${s.id_solicitud})">Reevaluar</button>
      </div>`;
  }

  document.getElementById("panel-solicitud").innerHTML = `
    <div class="encabezado-detalle">
      <span class="tipo-cuadro grande">${escapar(s.tipo_sanguineo_receptor)}</span>
      <div class="texto">
        <span class="pequeno-gris">Solicitud #${s.id_solicitud}</span>
        <span class="titulo-detalle">${escapar(s.nombre_receptor)}</span>
      </div>
      ${pildora(s.estado)}
    </div>
    <dl class="datos">
      <div><dt>Unidades</dt><dd>${s.cantidad_unidades}</dd></div>
      <div><dt>Prioridad</dt><dd>${escapar(s.prioridad)}</dd></div>
      <div class="campo-ancho"><dt>Solicitante</dt><dd>${escapar(s.solicitante)}</dd></div>
      <div><dt>Registrada</dt><dd>${formatearFechaHora(s.fecha_solicitud)}</dd></div>
      <div><dt>Resuelta</dt><dd>${formatearFechaHora(s.fecha_resolucion) || "Todavía no"}</dd></div>
    </dl>
    ${recuadro}
    ${botones}`;

  mostrar("panel-nueva-solicitud", false);
  mostrar("panel-solicitud-vacio", false);
  mostrar("panel-solicitud", true);
  marcarFilaSolicitud();
  irAlPanel("panel-solicitud");
}


// Reevaluar / cancelar
async function reevaluarSolicitud(id) {
  try {
    const s = await llamarApi("POST", "/solicitudes/" + id + "/reevaluar");
    mostrarMensaje(MSG_SOLICITUDES, resumenSolicitud(s), s.estado === "Rechazada" ? "error" : "exito");
    mostrarSolicitud(s);
    buscarSolicitudes();
  } catch (error) {
    mostrarMensaje(MSG_SOLICITUDES, error.message, "error");
  }
}

async function cancelarSolicitud(id) {
  try {
    const s = await llamarApi("PATCH", "/solicitudes/" + id + "/cancelar");
    mostrarMensaje(MSG_SOLICITUDES, resumenSolicitud(s), "exito");
    mostrarSolicitud(s);
    buscarSolicitudes();
  } catch (error) {
    mostrarMensaje(MSG_SOLICITUDES, error.message, "error");
  }
}
