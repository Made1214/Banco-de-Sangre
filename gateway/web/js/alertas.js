// Sección Alertas -> servicio de alertas (/alertas)
//   GET   /alertas?filtros          listar (abiertas o historial)
//   PATCH /alertas/{id}/atender     marcar una alerta como atendida
//   POST  /alertas/evaluar          evaluar existencias (normalmente lo
//                                   llama el inventario; aquí, a mano)
//
// Estados: Activa (nadie la atendió), Atendida (ya se tomó una acción,
// pero sigue abierta) y Resuelta (las existencias volvieron al mínimo
// y la alerta se cerró sola, RN-17).

const MSG_ALERTAS = "msg-alertas";

// "abiertas" = Activa y Atendida; "historial" = todas, también las Resueltas
let vistaAlertas = "abiertas";


function elegirVistaAlertas(vista) {
  vistaAlertas = vista;
  document.getElementById("pestana-abiertas").classList.toggle("activo", vista === "abiertas");
  document.getElementById("pestana-historial").classList.toggle("activo", vista === "historial");
  buscarAlertas();
}


// Listar alertas
// Igual que en solicitudes: solo se muestra la respuesta de la última búsqueda
let ultimaBusquedaAlertas = 0;

async function buscarAlertas() {
  const numero = ++ultimaBusquedaAlertas;
  const filtros = {
    solo_abiertas: vistaAlertas === "abiertas",
    tipo_sanguineo: document.getElementById("filtro-tipo-alertas").value,
    limit: 1000
  };
  const caja = document.getElementById("lista-alertas");
  try {
    const alertas = await llamarApi("GET", "/alertas" + armarConsulta(filtros));
    if (numero !== ultimaBusquedaAlertas) {
      return;
    }
    if (alertas.length === 0) {
      caja.innerHTML = bloqueSinDatos(
        vistaAlertas === "abiertas" ? "No hay alertas abiertas" : "No hay alertas registradas",
        "Todas las existencias están sobre su nivel mínimo."
      );
      return;
    }
    // La API las ordena por fecha; aquí van primero las que nadie ha atendido
    const orden = { Activa: 0, Atendida: 1, Resuelta: 2 };
    alertas.sort((a, b) => orden[a.estado] - orden[b.estado]);
    caja.innerHTML = alertas.map(tarjetaAlerta).join("");
  } catch (error) {
    if (servicioCaido(error)) {
      caja.innerHTML = bloqueServicioCaido("alertas", "buscarAlertas()");
    } else {
      mostrarMensaje(MSG_ALERTAS, error.message, "error");
    }
  }
}

function tarjetaAlerta(a) {
  const cantidad = a.cantidad_detectada;
  const minimo = a.nivel_minimo;
  const resuelta = a.estado === "Resuelta";

  let titulo = cantidad === 0 ? "Sin unidades" : "Bajo el mínimo";
  if (resuelta) {
    titulo = "Existencias repuestas";
  }
  const faltan = minimo - cantidad;

  // Lo de abajo cambia según el estado
  let pie = "";
  if (a.estado === "Activa") {
    pie = `
      <label>Observación
        <textarea id="obs-${a.id_alerta}" rows="2" maxlength="200"
                  placeholder="Ej.: se pidió reposición al proveedor"></textarea>
      </label>
      <div class="botones"><button onclick="atenderAlerta(${a.id_alerta})">Marcar como atendida</button></div>`;
  } else if (a.estado === "Atendida") {
    pie = `
      <div class="recuadro aviso"><b>Observación:</b> ${escapar(a.observacion)}<br>
        Sigue abierta hasta que las existencias alcancen el mínimo.</div>`;
  } else if (resuelta) {
    pie = `
      <div class="recuadro ok">Se cerró sola el ${formatearFechaHora(a.fecha_cierre)}.
        ${a.observacion ? "<br><b>Observación:</b> " + escapar(a.observacion) : ""}</div>`;
  }

  return `
    <article class="alerta ${a.estado.toLowerCase()}">
      <div class="alerta-cabeza">
        <span class="tipo-cuadro grande ${resuelta ? "apagado" : ""}">${escapar(a.tipo_sanguineo)}</span>
        <div class="texto">
          <div class="alerta-titulo"><span>${titulo}</span>${pildora(a.estado)}</div>
          <span class="pequeno-gris">Alerta #${a.id_alerta} · generada ${fechaCorta(a.fecha_generacion)}</span>
        </div>
      </div>
      <div>
        <div class="alerta-nivel">
          <b>${cantidad} de ${minimo} unidades</b>
          <span class="debil">${faltan > 0 ? "faltan " + faltan : "alcanzó el mínimo"}</span>
        </div>
        ${barraNivel(cantidad, minimo)}
      </div>
      ${pie}
    </article>`;
}


// Contador de la barra lateral: alertas que nadie ha atendido
async function contarAlertasActivas() {
  const alertas = await intentarApi("GET", "/alertas?limit=1000");
  const contador = document.getElementById("contador-alertas");
  const activas = alertas ? alertas.filter(a => a.estado === "Activa").length : 0;
  contador.textContent = activas > 0 ? activas : "";
}


// Atender alerta
async function atenderAlerta(id) {
  const observacion = document.getElementById("obs-" + id).value;
  try {
    await llamarApi("PATCH", "/alertas/" + id + "/atender", { observacion: observacion });
    mostrarMensaje(MSG_ALERTAS, "Alerta " + id + " marcada como atendida.", "exito");
    buscarAlertas();
    contarAlertasActivas();
  } catch (error) {
    mostrarMensaje(MSG_ALERTAS, error.message, "error");
  }
}


// Evaluación manual
async function evaluarExistencias(evento) {
  evento.preventDefault();
  const datos = leerFormulario(evento.target);
  datos.cantidad_disponible = Number(datos.cantidad_disponible);
  datos.nivel_minimo = Number(datos.nivel_minimo);
  try {
    const resultado = await llamarApi("POST", "/alertas/evaluar", datos);
    let texto = "Resultado: " + resultado.accion + ".";
    if (resultado.alerta) {
      texto += " Alerta " + resultado.alerta.id_alerta + " (" + resultado.alerta.estado + ").";
    }
    mostrarMensaje(MSG_ALERTAS, texto, "exito");
    buscarAlertas();
    contarAlertasActivas();
  } catch (error) {
    mostrarMensaje(MSG_ALERTAS, error.message, "error");
  }
}
