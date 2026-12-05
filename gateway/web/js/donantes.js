// Sección Donantes -> servicio de donantes (/donantes)
//   POST /donantes                    registrar donante
//   GET  /donantes?filtros            listar / buscar (y descargar CSV)
//   GET  /donantes/{id}               ver un donante
//   PUT  /donantes/{id}               actualizar datos
//   POST /donantes/{id}/donaciones    registrar donación
//   GET  /donantes/{id}/donaciones    historial de donaciones

const MSG_DONANTES = "msg-donantes";

// Donante que se está viendo en el panel de la derecha
let donanteActual = null;

// Columnas del archivo CSV que se descarga (mismo nombre que en la API)
const COLUMNAS_CSV = [
  "id_donante", "cedula", "nombre", "apellido", "fecha_nacimiento", "sexo",
  "tipo_sanguineo", "telefono", "correo", "direccion", "estado",
  "fecha_registro", "fecha_actualizacion"
];


// Panel derecho: formulario nuevo, detalle o nada seleccionado
function abrirNuevoDonante() {
  donanteActual = null;
  mostrar("panel-nuevo-donante", true);
  mostrar("panel-donante", false);
  mostrar("panel-donante-vacio", false);
  marcarFilaDonante();
  irAlPanel("panel-nuevo-donante");
}

function cerrarNuevoDonante() {
  mostrar("panel-nuevo-donante", false);
  mostrar("panel-donante-vacio", donanteActual === null);
  mostrar("panel-donante", donanteActual !== null);
}


// Registrar donante
async function registrarDonante(evento) {
  evento.preventDefault();                 // que el formulario no recargue la página
  const formulario = evento.target;
  try {
    const donante = await llamarApi("POST", "/donantes", leerFormulario(formulario));
    mostrarMensaje(MSG_DONANTES, "Donante registrado con ID " + donante.id_donante + ".", "exito");
    formulario.reset();
    mostrar("panel-nuevo-donante", false);
    await buscarDonantes();
    verDonante(donante.id_donante);
  } catch (error) {
    mostrarMensaje(MSG_DONANTES, error.message, "error");
  }
}


// Buscar / listar donantes
function filtrosDonantes() {
  const formulario = document.getElementById("form-buscar-donantes");
  const filtros = leerFormulario(formulario);
  filtros.limit = 1000;                    // máximo que permite la API
  return filtros;
}

async function buscarDonantes(evento) {
  if (evento) {
    evento.preventDefault();
  }
  const cuerpo = document.getElementById("tabla-donantes");
  const resumen = document.getElementById("donantes-resumen");
  try {
    const donantes = await llamarApi("GET", "/donantes" + armarConsulta(filtrosDonantes()));
    const activos = donantes.filter(d => d.estado === "Activo").length;
    resumen.textContent = donantes.length + " donantes en la lista · " + activos + " activos";

    if (donantes.length === 0) {
      cuerpo.innerHTML = '<tr><td colspan="5" class="vacio">No se encontraron donantes con esos filtros.</td></tr>';
      return;
    }
    cuerpo.innerHTML = donantes.map(d => `
      <tr class="clic" data-id="${d.id_donante}" tabindex="0"
          onclick="verDonante(${d.id_donante})"
          onkeydown="if (event.key === 'Enter') verDonante(${d.id_donante})">
        <td>
          <b>${escapar(d.nombre)} ${escapar(d.apellido)}</b>
          <div class="pequeno-gris">${escapar(d.correo)}</div>
        </td>
        <td class="mono">${escapar(d.cedula)}</td>
        <td><span class="tipo-chip">${escapar(d.tipo_sanguineo)}</span></td>
        <td>${escapar(d.telefono)}</td>
        <td>${pildora(d.estado)}</td>
      </tr>`).join("");
    marcarFilaDonante();
  } catch (error) {
    if (servicioCaido(error)) {
      resumen.textContent = "Registro y consulta de donantes";
      cuerpo.innerHTML = `<tr><td colspan="5">${bloqueServicioCaido("donantes", "buscarDonantes()")}</td></tr>`;
    } else {
      mostrarMensaje(MSG_DONANTES, error.message, "error");
    }
  }
}

// Resalta en la tabla la fila del donante que se está viendo
function marcarFilaDonante() {
  document.querySelectorAll("#tabla-donantes tr").forEach(fila => {
    const elegida = donanteActual !== null && Number(fila.dataset.id) === donanteActual.id_donante;
    fila.classList.toggle("elegida", elegida);
  });
}


// Descargar donantes como archivo CSV
// Se piden los donantes a la API (con los filtros de la búsqueda) y el
// navegador arma el archivo .csv; se abre en Excel o en cualquier editor.
async function descargarDonantesCsv() {
  try {
    const donantes = await llamarApi("GET", "/donantes" + armarConsulta(filtrosDonantes()));

    const lineas = [COLUMNAS_CSV.join(",")];
    donantes.forEach(d => {
      lineas.push(COLUMNAS_CSV.map(columna => campoCsv(d[columna])).join(","));
    });

    // "﻿" al inicio: le indica a Excel que el archivo es UTF-8 (tildes y ñ)
    const archivo = new Blob(["﻿" + lineas.join("\r\n")], { type: "text/csv;charset=utf-8" });
    const enlace = document.createElement("a");
    enlace.href = URL.createObjectURL(archivo);
    enlace.download = "donantes_" + fechaDeHoy() + ".csv";
    enlace.click();
    URL.revokeObjectURL(enlace.href);

    mostrarMensaje(MSG_DONANTES, "Archivo descargado con " + donantes.length + " donantes.", "exito");
  } catch (error) {
    mostrarMensaje(MSG_DONANTES, error.message, "error");
  }
}

// Cada valor va entre comillas; una comilla interna se escribe doble ("")
function campoCsv(valor) {
  const texto = valor === null || valor === undefined ? "" : String(valor);
  return '"' + texto.replace(/"/g, '""') + '"';
}


// Ver un donante y su historial
async function verDonante(id) {
  try {
    donanteActual = await llamarApi("GET", "/donantes/" + id);
    const d = donanteActual;

    document.getElementById("detalle-donante").innerHTML = `
      <div class="encabezado-detalle">
        <span class="tipo-cuadro grande">${escapar(d.tipo_sanguineo)}</span>
        <div class="texto">
          <span class="titulo-detalle">${escapar(d.nombre)} ${escapar(d.apellido)}</span>
          <span class="pequeno-gris">ID ${d.id_donante} · <span class="mono">${escapar(d.cedula)}</span></span>
        </div>
        ${pildora(d.estado)}
      </div>
      <dl class="datos">
        <div><dt>Teléfono</dt><dd>${escapar(d.telefono)}</dd></div>
        <div><dt>Nacimiento</dt><dd>${escapar(d.fecha_nacimiento)} · ${escapar(d.sexo)}</dd></div>
        <div class="campo-ancho"><dt>Correo</dt><dd>${escapar(d.correo)}</dd></div>
        <div class="campo-ancho"><dt>Dirección</dt><dd>${escapar(d.direccion)}</dd></div>
        <div><dt>Registrado</dt><dd>${formatearFechaHora(d.fecha_registro)}</dd></div>
        <div><dt>Actualizado</dt><dd>${formatearFechaHora(d.fecha_actualizacion)}</dd></div>
      </dl>`;

    // El formulario de actualización se llena con los datos actuales
    const formulario = document.getElementById("form-actualizar-donante");
    formulario.telefono.value = d.telefono;
    formulario.correo.value = d.correo;
    formulario.direccion.value = d.direccion;
    formulario.estado.value = d.estado;
    formulario.tipo_sanguineo.value = d.tipo_sanguineo;

    // RN-05: un donante inactivo no puede donar
    const formDonacion = document.getElementById("form-donacion");
    formDonacion.fecha_donacion.value = fechaDeHoy();
    const inactivo = d.estado !== "Activo";
    document.getElementById("boton-donacion").disabled = inactivo;
    document.getElementById("nota-donacion").textContent = inactivo
      ? "El donante está inactivo y no puede donar (RN-05). Cámbielo a Activo para registrar una donación."
      : "Cada donación suma 1 unidad al inventario de su tipo (RN-07). Deben pasar 90 días entre donaciones (RN-04).";

    mostrar("panel-nuevo-donante", false);
    mostrar("panel-donante-vacio", false);
    mostrar("panel-donante", true);
    marcarFilaDonante();
    irAlPanel("detalle-donante");

    await cargarHistorial();
  } catch (error) {
    mostrarMensaje(MSG_DONANTES, error.message, "error");
  }
}

async function cargarHistorial() {
  const caja = document.getElementById("historial-donaciones");
  const donaciones = await llamarApi("GET", "/donantes/" + donanteActual.id_donante + "/donaciones");

  // RN-06: el tipo sanguíneo solo se puede corregir si no tiene donaciones
  const selectTipo = document.getElementById("form-actualizar-donante").tipo_sanguineo;
  selectTipo.disabled = donaciones.length > 0;
  document.getElementById("nota-tipo").textContent = donaciones.length > 0
    ? "El tipo sanguíneo no se puede cambiar porque ya tiene donaciones (RN-06)."
    : "";

  if (donaciones.length === 0) {
    caja.innerHTML = bloqueSinDatos("Sin donaciones todavía", "Cada donación suma 1 unidad al inventario de su tipo.");
    return;
  }
  caja.innerHTML = donaciones.map(d => `
    <div class="lista-fila">
      <div class="texto">
        <b>${escapar(d.fecha_donacion)} · constancia ${escapar(d.numero_constancia)}</b>
        <span class="pequeno-gris">${escapar(d.observaciones) || "Sin observaciones"}</span>
      </div>
      <span class="pequeno-gris">#${d.id_donacion}</span>
    </div>`).join("");
}


// Actualizar donante
// Solo se envían los campos que cambiaron respecto a lo que devolvió la API
async function actualizarDonante(evento) {
  evento.preventDefault();
  const datos = leerFormulario(evento.target);
  const cambios = {};
  for (const campo in datos) {
    if (datos[campo] !== donanteActual[campo]) {
      cambios[campo] = datos[campo];
    }
  }
  if (Object.keys(cambios).length === 0) {
    mostrarMensaje(MSG_DONANTES, "No hay cambios para guardar.", "error");
    return;
  }
  try {
    await llamarApi("PUT", "/donantes/" + donanteActual.id_donante, cambios);
    mostrarMensaje(MSG_DONANTES, "Datos del donante actualizados.", "exito");
    await verDonante(donanteActual.id_donante);
    buscarDonantes();
  } catch (error) {
    mostrarMensaje(MSG_DONANTES, error.message, "error");
  }
}


// Registrar donación
// El servicio de donantes avisa al inventario, que suma 1 unidad (RN-07)
async function registrarDonacion(evento) {
  evento.preventDefault();
  try {
    const donacion = await llamarApi(
      "POST", "/donantes/" + donanteActual.id_donante + "/donaciones", leerFormulario(evento.target)
    );
    mostrarMensaje(MSG_DONANTES,
      "Donación " + donacion.numero_constancia + " registrada. Se sumó 1 unidad de "
      + donanteActual.tipo_sanguineo + " al inventario.", "exito");
    evento.target.reset();
    evento.target.fecha_donacion.value = fechaDeHoy();
    await cargarHistorial();
  } catch (error) {
    mostrarMensaje(MSG_DONANTES, error.message, "error");
  }
}
