// Sección Inventario -> servicio de inventario (/inventario)
//   GET  /inventario                         existencias por tipo
//   PUT  /inventario/{tipo}/nivel-minimo     cambiar nivel mínimo
//   POST /inventario/entradas                entrada de 1 unidad
//   POST /inventario/salidas                 salida (solicitud o descarte)
//   GET  /inventario/movimientos?filtros     historial de movimientos

const MSG_INVENTARIO = "msg-inventario";


// Existencias
async function cargarExistencias() {
  const caja = document.getElementById("existencias");
  const resumen = document.getElementById("existencias-resumen");
  caja.innerHTML = textoCargando("Cargando existencias...");
  try {
    const existencias = await llamarApi("GET", "/inventario");
    const total = existencias.reduce((suma, e) => suma + e.cantidad_disponible, 0);
    const bajos = existencias.filter(e => e.cantidad_disponible < e.nivel_minimo).length;
    resumen.textContent = total + " unidades en total · " + bajos + " de " + existencias.length + " tipos bajo el mínimo";

    caja.innerHTML = `
      <div class="tabla-caja">
        <table>
          <thead>
            <tr><th>Tipo</th><th>Disponible</th><th class="col-nivel">Nivel</th><th>Situación</th><th>Actualizado</th><th data-roles="admin">Nivel mínimo</th></tr>
          </thead>
          <tbody>
            ${existencias.map((e, i) => {
              const situacion = situacionExistencia(e.cantidad_disponible, e.nivel_minimo);
              return `
                <tr>
                  <td><span class="mono"><b>${escapar(e.tipo_sanguineo)}</b></span></td>
                  <td><b>${e.cantidad_disponible}</b> unid.</td>
                  <td>${barraNivel(e.cantidad_disponible, e.nivel_minimo)}</td>
                  <td>${pildora(situacion.texto, situacion.clase)}</td>
                  <td class="debil">${fechaCorta(e.fecha_actualizacion)}</td>
                  <td data-roles="admin">
                    <input type="number" min="0" class="input-corto" id="minimo-${i}" value="${e.nivel_minimo}"
                           aria-label="Nivel mínimo de ${escapar(e.tipo_sanguineo)}">
                    <button class="secundario pequeno" onclick="cambiarNivelMinimo('${e.tipo_sanguineo}', ${i})">Guardar</button>
                  </td>
                </tr>`;
            }).join("")}
          </tbody>
        </table>
      </div>
      <p class="nota pie-tabla">La rayita sobre cada barra marca el nivel mínimo del tipo.</p>`;
  } catch (error) {
    resumen.textContent = "";
    if (servicioCaido(error)) {
      caja.innerHTML = `<div class="relleno">${bloqueServicioCaido("inventario", "cargarExistencias(); buscarMovimientos();")}</div>`;
    } else {
      caja.innerHTML = "";
      mostrarMensaje(MSG_INVENTARIO, error.message, "error");
    }
  }
}

async function cambiarNivelMinimo(tipo, fila) {
  const valor = document.getElementById("minimo-" + fila).value;
  try {
    // El "+" de "O+" debe ir codificado en la URL (%2B)
    await llamarApi("PUT", "/inventario/" + encodeURIComponent(tipo) + "/nivel-minimo",
                    { nivel_minimo: Number(valor) });
    mostrarMensaje(MSG_INVENTARIO, "Nivel mínimo de " + tipo + " cambiado a " + valor + ".", "exito");
    cargarExistencias();
  } catch (error) {
    mostrarMensaje(MSG_INVENTARIO, error.message, "error");
  }
}


// Pestañas Salida / Entrada del formulario de movimientos
function elegirMovimiento(tipo) {
  mostrar("form-salida", tipo === "salida");
  mostrar("form-entrada", tipo === "entrada");
  document.getElementById("pestana-salida").classList.toggle("activo", tipo === "salida");
  document.getElementById("pestana-entrada").classList.toggle("activo", tipo === "entrada");
}


// Entrada (1 unidad, RN-07)
async function registrarEntrada(evento) {
  evento.preventDefault();
  const datos = leerFormulario(evento.target);
  if (datos.referencia_origen) {
    datos.referencia_origen = Number(datos.referencia_origen);
  }
  try {
    await llamarApi("POST", "/inventario/entradas", datos);
    mostrarMensaje(MSG_INVENTARIO, "Entrada registrada: +1 unidad de " + datos.tipo_sanguineo + ".", "exito");
    evento.target.reset();
    cargarExistencias();
    buscarMovimientos();
  } catch (error) {
    mostrarMensaje(MSG_INVENTARIO, error.message, "error");
  }
}


// Salida
// La API recibe una lista "detalles"; esta web envía un tipo por salida.
async function registrarSalida(evento) {
  evento.preventDefault();
  const datos = leerFormulario(evento.target);
  const cuerpo = {
    motivo: datos.motivo,
    detalles: [{ tipo_sanguineo: datos.tipo_sanguineo, cantidad: Number(datos.cantidad) }]
  };
  if (datos.referencia_origen) {
    cuerpo.referencia_origen = Number(datos.referencia_origen);
  }
  try {
    await llamarApi("POST", "/inventario/salidas", cuerpo);
    mostrarMensaje(MSG_INVENTARIO,
      "Salida registrada: -" + datos.cantidad + " de " + datos.tipo_sanguineo + " (" + datos.motivo + ").", "exito");
    evento.target.reset();
    cargarExistencias();
    buscarMovimientos();
  } catch (error) {
    mostrarMensaje(MSG_INVENTARIO, error.message, "error");
  }
}


// Movimientos
async function buscarMovimientos(evento) {
  if (evento) {
    evento.preventDefault();
  }
  const filtros = leerFormulario(document.getElementById("form-movimientos"));
  filtros.limit = 1000;
  const cuerpo = document.getElementById("tabla-movimientos");
  cuerpo.innerHTML = '<tr><td colspan="6" class="vacio">Cargando movimientos...</td></tr>';
  try {
    const movimientos = await llamarApi("GET", "/inventario/movimientos" + armarConsulta(filtros));
    if (movimientos.length === 0) {
      cuerpo.innerHTML = '<tr><td colspan="6" class="vacio">No hay movimientos con esos filtros.</td></tr>';
      return;
    }
    cuerpo.innerHTML = movimientos.map(m => {
      const entrada = m.tipo_movimiento === "Entrada";
      return `
        <tr>
          <td class="debil">${formatearFechaHora(m.fecha_movimiento)}</td>
          <td><span class="tipo-chip">${escapar(m.tipo_sanguineo)}</span></td>
          <td><span class="signo ${entrada ? "entrada" : "salida"}" aria-hidden="true">${entrada ? "+" : "-"}</span>
              ${escapar(m.tipo_movimiento)} · ${escapar(m.motivo)}</td>
          <td><b>${m.cantidad}</b></td>
          <td>${m.cantidad_resultante}</td>
          <td class="debil">${m.referencia_origen ? "#" + m.referencia_origen : ""}</td>
        </tr>`;
    }).join("");
  } catch (error) {
    if (servicioCaido(error)) {
      cuerpo.innerHTML = '<tr><td colspan="6" class="vacio">El servicio de inventario no responde.</td></tr>';
    } else {
      mostrarMensaje(MSG_INVENTARIO, error.message, "error");
    }
  }
}
